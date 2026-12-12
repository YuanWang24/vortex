#!/usr/bin/env python3
"""Run matched SimX raycast policies in an existing configured Vortex build."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor


HARDWARE = {"default": (256, 800), "large-cache": (4096, 800),
            "slow-dram": (256, 400), "large-cache-slow-dram": (4096, 400)}
POLICIES = {"off": (0, None), "fixed1": (1, None), "gate1": (1, 1),
            "gate2": (1, 2), "fixed2": (2, None), "gate2-budget2": (2, 2)}
SCENES = ["cube", "cone", "cylinder", "sphere"]


def measure(case, app, assets, lib, logs, size, rate):
    profile, scene, stride, policy = case
    budget, threshold = POLICIES[policy]
    env = os.environ.copy()
    env.update(VORTEX_DRIVER="simx", VORTEX_PROFILING="15", VX_RTU_STATS="1",
               VORTEX_DRAM_MODEL="ramulator", VX_RTU_TTP=str(int(budget > 0)),
               VX_RTU_TTP_BUDGET=str(budget or 1))
    env.pop("VX_RTU_TTP_OCC_LIMIT", None)
    if threshold is not None:
        env["VX_RTU_TTP_OCC_LIMIT"] = str(threshold)
    env["LD_LIBRARY_PATH"] = str(lib) + ":" + env.get("LD_LIBRARY_PATH", "")
    tag = f"{profile}-{scene}-stride{stride}-{policy}"
    command = [str(app / "rt_raycast"), "-m", str(assets / (scene + ".obj")),
               "-w", "32", "-h", "24", "--row-stride", str(stride)]
    with tempfile.TemporaryDirectory(prefix="rtu-sweep-") as tmp:
        work = Path(tmp)
        (work / "kernel.vxbin").symlink_to(app / "kernel.vxbin")
        run = subprocess.run(command, cwd=work, env=env, text=True,
                             stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (logs / (tag + ".log")).write_text(run.stdout)
        if run.returncode or "PASSED!" not in run.stdout:
            raise RuntimeError(f"{tag} failed; inspect its log")
        image = hashlib.sha256((work / "output.ppm").read_bytes()).hexdigest()
    stats = dict(re.findall(r"\b(\w+)=(\d+)", run.stdout))
    cache = re.search(r"rtcache: reqs=(\d+).*?miss=(\d+)", run.stdout)
    if not cache:
        raise ValueError(f"{tag} missing RT cache performance counters")
    row = dict(hardware=profile, cache_bytes=size, dram_mtps=rate,
               scene=scene, row_stride=stride, policy=policy, budget=budget,
               occupancy_limit=threshold if threshold is not None else "",
               rays=int(stats["rays"]), instructions=int(stats["instrs"]),
               cycles=int(stats["cycles"]), rtu_busy=int(stats["busy_ticks"]),
               demand_wait_ctx_cycles=int(stats["ctx_bound_ticks"]) - int(stats["ctx_active_ticks"]),
               demand_reads=int(stats["mem_reads"]), pf_issued=int(stats.get("ttp_issued", 0)),
               pf_completed=int(stats.get("ttp_completed", 0)),
               pressure_deferral_ticks=int(stats.get("ttp_pressure_deferrals", 0)),
               peak_rtu_mshr=int(stats["peak_rtu_mshr"]), mshr_full=int(stats["mshr_full"]),
               rtcache_reads=int(cache[1]), rtcache_misses=int(cache[2]),
               rtcache_fill_replacements=int(stats["rtcache_fill_replacements"]),
               pf_demand_before_response=int(stats.get("pf_demand_before_response", 0)),
               pf_demand_after_response=int(stats.get("pf_demand_after_response", 0)),
               outstanding_entry_ticks=int(stats["outstanding_entry_ticks"]),
               queued_candidate_ticks=int(stats["queued_candidate_ticks"]),
               hits=int(stats["rays_hit"]), cpu_mismatched_pixels=int(stats["mismatched"]),
               cpu_max_rgb_difference=int(stats["maxdiff"]), image_sha256=image)
    if row["pf_issued"] != row["pf_completed"] or row["rays"] != 768:
        raise ValueError(f"{tag} incomplete simulation")
    if row["pf_demand_before_response"] + row["pf_demand_after_response"] > row["pf_issued"]:
        raise ValueError(f"{tag} inconsistent prefetch accounting")
    return row


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path, help="configured RV32 build directory")
    parser.add_argument("out", type=Path)
    parser.add_argument("--hardware", choices=HARDWARE, nargs="+", default=list(HARDWARE))
    parser.add_argument("--scenes", choices=SCENES, nargs="+", default=SCENES)
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    build = args.build.resolve()
    out = args.out.resolve()
    logs = out / "raw"
    logs.mkdir(parents=True, exist_ok=True)
    app = build / "tests/raytracing/rt_raycast"
    lib = build / "sw/runtime"
    make = ["make", "-s", "-j" + str(args.jobs)]
    subprocess.run(make + ["-C", str(lib / "stub")], check=True)
    subprocess.run(make + ["-C", str(build / "sw/kernel")], check=True)
    image_checks = {}
    for profile in args.hardware:
        size, rate = HARDWARE[profile]
        configs = (f"CONFIGS=-DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_RTU_BVH_WIDTH=4 "
                   f"-DVX_CFG_RTCACHE_SIZE={size} -DVX_CFG_PLATFORM_MEMORY_DATA_RATE={rate} "
                   "-DPERF_ENABLE")
        subprocess.run(make + ["-C", str(app), configs, "runtime-simx", "all"], check=True)
        cases = [(profile, scene, stride, policy) for scene in args.scenes
                 for stride in (0, 9) for policy in POLICIES]
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            rows = list(pool.map(lambda case: measure(case, app,
                             repo / "tests/regression/raycast/assets", lib, logs, size, rate), cases))
        for row in rows:
            old = image_checks.setdefault(row["scene"], row["image_sha256"])
            if row["image_sha256"] != old:
                raise ValueError(f"image changed across policies or sample orders: {row}")
        with (out / (profile + ".csv")).open("w", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"{profile}: {len(rows)} simulations passed", flush=True)


if __name__ == "__main__":
    main()
