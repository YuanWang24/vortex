"""Compare the same shader workload with fixed B=1 and gated B=1,T=1."""

import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED


def measure(args, case):
    scene, stride, reads, placement, policy = case
    app = args.build / "tests/raytracing/rt_raycast"
    env = dict(os.environ, VORTEX_DRIVER="simx", VORTEX_PROFILING="15",
               VORTEX_DRAM_MODEL="ramulator", VX_RTU_STATS="1",
               VX_RTU_TTP="1", VX_RTU_TTP_BUDGET="1")
    env["LD_LIBRARY_PATH"] = str(args.build / "sw/runtime") + ":" + env.get("LD_LIBRARY_PATH", "")
    env.pop("VX_RTU_TTP_OCC_LIMIT", None)
    if policy == "gate":
        env["VX_RTU_TTP_OCC_LIMIT"] = "1"
    name = f"{scene}-stride{stride}-{reads}-{placement}-{policy}"
    command = [str(app / "rt_raycast"), "-m", str(args.source / "tests/regression/raycast/assets" / (scene + ".obj")),
               "-w", "32", "-h", "24", "--row-stride", str(stride),
               "--shader-reads", str(reads), "--shader-placement", placement]
    with tempfile.TemporaryDirectory(prefix="shader-rt-") as tmp:
        work = Path(tmp)
        (work / "kernel.vxbin").symlink_to(app / "kernel.vxbin")
        run = subprocess.run(command, env=env, cwd=work, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, text=True)
        log = run.stdout
        if run.returncode or "PASSED!" not in log:
            raise RuntimeError(f"{name} failed:\n{log[-4000:]}")
        image = hashlib.sha256((work / "output.ppm").read_bytes()).hexdigest()
    stats = {k: int(v) for k, v in re.findall(r"\b(\w+)=(\d+)", log)}
    assert stats["rays"] == 768 and stats["maxdiff"] == stats["mismatched"] == 0, name
    assert stats["ttp_budget"] == 1 and stats["ttp_occ_limit"] == int(policy == "gate"), name
    assert stats["ttp_issued"] == stats["ttp_completed"], name
    assert stats["shader_reads_per_ray"] == reads and stats["shader_mismatches"] == 0, name
    assert stats["shader_pixels"] == (768 if reads else 0), name
    assert f"shader_placement={placement} " in log, name
    assert stats["overlap_unfinished"] == stats["overlap_duplicate_tags"] == 0, name
    assert stats["overlap_rt_reads"] > 0 and (stats["overlap_shader_reads"] > 0) == bool(reads), name
    assert stats["overlap_both_ticks"] <= min(stats["overlap_rt_ticks"], stats["overlap_shader_ticks"]), name
    assert stats["overlap_shader_request_ticks"] >= stats["overlap_shader_ticks"], name
    assert stats["overlap_rt_request_ticks"] >= stats["overlap_rt_ticks"], name
    counters = ["cycles", "instrs", "rays", "rays_hit", "mem_reads", "ttp_issued",
                "busy_ticks", "ttp_pressure_deferrals", "maxdiff", "mismatched"]
    row = dict(scene=scene, row_stride=stride, reads_per_pixel=reads, placement=placement,
               policy=policy, image_sha256=image, **{k: stats[k] for k in counters})
    row.update({k: v for k, v in stats.items() if k.startswith(("shader_", "overlap_"))})
    return row, name, log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Patched Vortex source tree")
    parser.add_argument("build", type=Path, help="Configured, built RV32 tree")
    parser.add_argument("out", type=Path, help="Directory for this hardware profile")
    parser.add_argument("--scenes", nargs="+", default=["cube", "cone", "cylinder", "sphere"])
    parser.add_argument("--reads", nargs="+", type=int, default=[0, 4, 16, 64])
    parser.add_argument("--strides", nargs="+", type=int, default=[0, 9])
    parser.add_argument("--jobs", type=int, default=6)
    args = parser.parse_args()
    args.source, args.build = args.source.resolve(), args.build.resolve()
    args.out.mkdir(parents=True, exist_ok=True)
    cases = [(s, stride, r, mode, policy) for s in args.scenes for stride in args.strides
             for r in args.reads for mode in (["overlap", "after-wait"] if r else ["overlap"])
             for policy in ["fixed", "gate"]]
    rows = []
    by_scene = {}
    with ThreadPoolExecutor(max_workers=args.jobs) as pool, ZipFile(args.out / "logs.zip", "w", ZIP_DEFLATED) as archive:
        for row, name, log in pool.map(lambda case: measure(args, case), cases):
            assert row["image_sha256"] == by_scene.setdefault(row["scene"], row["image_sha256"])
            archive.writestr(name + ".log", log)
            rows.append(row)
            if len(rows) % 16 == 0:
                print(f"{len(rows)}/{len(cases)} simulations passed", flush=True)
    for fixed, gate in zip(rows[::2], rows[1::2]):
        assert fixed["instrs"] == gate["instrs"] and fixed["rays_hit"] == gate["rays_hit"]
    with (args.out / "runs.csv").open("w", newline="") as f:
        writer = csv.DictWriter(f, list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    print(f"Verified {len(rows)} runs", flush=True)


if __name__ == "__main__":
    main()
