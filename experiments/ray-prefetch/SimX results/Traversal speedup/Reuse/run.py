"""Run matched render, store a compressed copy of every log, check reference images."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile


# Tuple fields: prefetch enabled, occupancy threshold, resident entries, join, prefetch-only.
POLICIES = {
    "off": (0, 0, 0, False, False),
    "fixed": (1, 0, 0, False, False),
    "gate": (1, 1, 0, False, False),
    "join": (0, 0, 0, True, False),
    "buffer": (0, 0, 12, False, False),
    "reuse-off": (0, 0, 12, True, False),
    "reuse-fixed": (1, 0, 12, True, False),
    "reuse-gate": (1, 1, 12, True, False),
    "prefetch-only": (1, 0, 12, True, True),
}


def measure(case, args):
    scene, stride, policy = case
    enabled, threshold, capacity, join, pf_only = POLICIES[policy]
    env = dict(os.environ)
    for key in ("VX_RTU_TTP_OCC_LIMIT", "VX_RTU_REUSE_ENTRIES", "VX_RTU_REUSE_JOIN", "VX_RTU_REUSE_PF_ONLY"):
        env.pop(key, None)
    env.update(VORTEX_DRIVER="simx", VORTEX_PROFILING="15", VORTEX_DRAM_MODEL="ramulator",
               VX_RTU_STATS="1", VX_RTU_TTP=str(enabled), VX_RTU_TTP_BUDGET="1",
               LD_LIBRARY_PATH=str(args.build / "sw/runtime")+":"+env.get("LD_LIBRARY_PATH", ""))
    if threshold:
        env["VX_RTU_TTP_OCC_LIMIT"] = str(threshold)
    if capacity:
        env["VX_RTU_REUSE_ENTRIES"] = str(capacity)
    if join:
        env["VX_RTU_REUSE_JOIN"] = "1"
    if pf_only:
        env["VX_RTU_REUSE_PF_ONLY"] = "1"
    model = args.source / "tests/regression/raycast/assets" / (scene + ".obj")
    if not model.exists():
        model = args.mesh_dir / (scene + ".obj")
    app = args.build / "tests/raytracing/rt_raycast"
    with tempfile.TemporaryDirectory(prefix="rt-reuse-") as tmp:
        work = Path(tmp)
        (work / "kernel.vxbin").symlink_to(app / "kernel.vxbin")
        cp = subprocess.run([str(app/"rt_raycast"), "-m", str(model), "-w", "32", "-h", "24", "--row-stride", str(stride)],
                            capture_output=True, cwd=work, env=env, text=True)
        log = cp.stdout + cp.stderr
        if cp.returncode or "PASSED!" not in log:
            raise RuntimeError(f"{case}\n{log[-4000:]}")
        image = hashlib.sha256((work / "output.ppm").read_bytes()).hexdigest()
        reference = hashlib.sha256((work / "reference.ppm").read_bytes()).hexdigest()
    counts = {k: int(v) for k, v in re.findall(r"\b(\w+)=(\d+)", log)}
    assert counts["mismatched"] == counts["maxdiff"] == 0 and image == reference, case
    assert counts["rays"] == 768 and counts["entries"] == capacity, case
    assert counts.get("ttp_issued", 0) == counts.get("ttp_completed", 0), case
    row = dict(scene=scene, stride=stride, policy=policy, image=image,
               **{k: counts.get(k, 0) for k in ("cycles", "instrs", "rays_hit", "busy_ticks", "mem_reads", "ttp_issued",
                   "entries", "join_enabled", "reuse_hits", "joins", "speculative_joins", "mshr_full", "maxdiff")})
    return row, log


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    ap.add_argument("build", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--mesh-dir", type=Path, default=Path(__file__).resolve().parent.parent / "Scenes")
    ap.add_argument("--scenes", nargs="+", default=["cube", "cone", "cylinder", "sphere", "crossed_screen_144", "crossed_screen_160"])
    ap.add_argument("--policies", nargs="+", choices=POLICIES, default=list(POLICIES))
    ap.add_argument("--jobs", type=int, default=4)
    args = ap.parse_args()
    args.source, args.build, args.mesh_dir = args.source.resolve(), args.build.resolve(), args.mesh_dir.resolve()
    args.out.mkdir(exist_ok=True, parents=True)
    cases = [(s, order, policy) for s in args.scenes for order in (0, 9) for policy in args.policies]
    rows, hashes, instructions = [], {}, {}
    with ThreadPoolExecutor(args.jobs) as pool, ZipFile(args.out / "logs.zip", "w", ZIP_DEFLATED) as archive:
        for (scene, order, policy), (row, log) in zip(cases, pool.map(lambda c: measure(c, args), cases)):
            assert row["image"] == hashes.setdefault(scene, row["image"])
            assert row["instrs"] == instructions.setdefault((scene, order), row["instrs"])
            rows.append(row)
            archive.writestr(f"{scene}-{order}-{policy}.log", log)
            if len(rows) % 16 == 0:
                print(f"{len(rows)}/{len(cases)} passed", flush=True)
    with (args.out / "runs.csv").open("w", newline="") as out:
        writer = csv.DictWriter(out, rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"{len(rows)} verified", flush=True)


if __name__ == "__main__":
    main()
