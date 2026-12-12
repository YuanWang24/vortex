"""Evaluate BVH layout, prefetch admission and stack bounds on one RV32 build."""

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


def run(repo, build, case):
    mesh, stride, layout, bounds, policy, width, height, fov = case
    app = build / "tests/raytracing/rt_raycast"
    env = dict(os.environ, VORTEX_DRIVER="simx", VORTEX_DRAM_MODEL="ramulator",
               VORTEX_PROFILING="15", VX_RTU_STATS="1", VX_RTU_TTP_BUDGET="1",
               VX_RTU_TTP=str(int(policy != "off")), VX_RTU_STACK_BOUNDS=bounds,
               VX_RAYCAST_NODE_LAYOUT=layout, VX_RAYCAST_FOV=str(fov))
    env["LD_LIBRARY_PATH"] = str(build / "sw/runtime") + ":" + env.get("LD_LIBRARY_PATH", "")
    env.pop("VX_RTU_TTP_OCC_LIMIT", None)
    if policy == "gate":
        env["VX_RTU_TTP_OCC_LIMIT"] = "1"
    name = f"{mesh.stem}-{stride}-{layout}-{bounds}-{policy}"
    with tempfile.TemporaryDirectory(prefix="ray-bound-") as tmp:
        work = Path(tmp)
        (work / "kernel.vxbin").symlink_to(app / "kernel.vxbin")
        cmd = [str(app/"rt_raycast"), "-m", str(mesh), "-w", str(width), "-h", str(height), "--row-stride", str(stride)]
        sim = subprocess.run(cmd, cwd=work, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        if sim.returncode or "PASSED!" not in sim.stdout:
            raise RuntimeError(f"{name}: {sim.stdout[-1500:]}")
        rgb = (work/"output.ppm").read_bytes()
        if rgb != (work/"reference.ppm").read_bytes():
            raise ValueError(f"{name} CPU image differs")
    log = sim.stdout
    counters = {k: int(v) for k, v in re.findall(r"\b(\w+)=(\d+)", log)}
    n, size = re.search(r"CW-BVH4: (\d+) nodes, (\d+) bytes", log).groups()
    row = dict(scene=mesh.stem, width=width, height=height, fov=fov, row_stride=stride,
               layout=layout, bounds=bounds, policy=policy, node_records=int(n),
               scene_bytes=int(size), rgb_sha256=hashlib.sha256(rgb).hexdigest())
    for k in ("rays", "rays_hit", "cycles", "instrs", "pop_checks", "pop_skips", "hint_checks",
              "bvh_nodes", "bvh_leaves", "box_tests", "tri_tests", "mem_reads", "busy_ticks", "maxdiff"):
        row[k] = counters[k]
    row["prefetches"] = counters.get("ttp_issued", 0)
    assert row["prefetches"] == counters.get("ttp_completed", 0) and row["rays"] == width*height
    return row, name, log


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--build", type=Path)
    parser.add_argument("--width", type=int, default=32)
    parser.add_argument("--height", type=int, default=24)
    parser.add_argument("--fov", type=int, choices=(25, 50), default=50)
    parser.add_argument("--meshes", type=Path, nargs="+")
    parser.add_argument("--jobs", type=int, default=5)
    args = parser.parse_args()
    repo = args.repo.resolve()
    build = (args.build or repo / "build").resolve()
    meshes = [p.resolve() for p in args.meshes] if args.meshes else [
        repo / "tests/regression/raycast/assets" / (n + ".obj") for n in ("cube", "cone", "sphere", "cylinder")]
    args.out.mkdir(parents=True, exist_ok=True)
    variants = [("off", "off"), ("off", "fixed"), ("off", "gate"), ("filter", "fixed"),
                ("prune", "off"), ("prune", "fixed"), ("prune", "gate")]
    cases = [(mesh, stride, layout, bounds, policy, args.width, args.height, args.fov) for mesh in meshes
             for stride in [0, 9] for layout in ["packed", "aligned"]
             for bounds, policy in variants]
    rows, checks = [], {}
    with ThreadPoolExecutor(args.jobs) as pool, ZipFile(args.out / "logs.zip", "w", ZIP_DEFLATED) as archive:
        for row, name, log in pool.map(lambda case: run(repo, build, case), cases):
            archive.writestr(f"{name}.log", log)
            key = (row["scene"], row["row_stride"])
            check = row["rgb_sha256"], row["rays_hit"], row["instrs"]
            assert check == checks.setdefault(key, check), name
            rows.append(row)
            if len(rows) % 28 == 0: print(f"{len(rows)}/{len(cases)} passed", flush=True)
    with (args.out / "runs.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
