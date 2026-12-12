"""Run the software policies on an already-built full-GPU Verilator runtime."""
import argparse
import csv
from concurrent.futures import ThreadPoolExecutor, as_completed
import hashlib
from itertools import product
import os
from pathlib import Path
import re
import subprocess
import tempfile

SCENES = ("cube", "cone", "cylinder", "sphere", "crossed_screen_144", "panel_rack_144",
          "crossed_screen_160", "panel_rack_160")
POLICIES = ("packed-raster", "top2-raster", "aligned-raster", "packed-tile", "top2-tile",
            "aligned-tile", "packed-dispersed", "top2-dispersed", "aligned-dispersed",
            "packed-static", "aligned-static", "top2-static")


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def run(a, scene, policy):
    layout, order = policy.split("-")
    mesh = a.assets / f"{scene}.obj"
    if not mesh.exists():
        mesh = a.generated / f"{scene}.obj"
    flags = {"tile":["--tile4"],"static":["--static-raster"],
             "raster":["--row-stride","0"],"dispersed":["--row-stride","9"]}[order]
    binary = {"tile":"kernel-tile4.vxbin","static":"kernel-raster.vxbin"}.get(order,"kernel.vxbin")
    name = f"{scene}-{a.width}x{a.height}-f{a.fov}-{policy}"
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        for k in {"kernel.vxbin",binary}:
            (wd/k).symlink_to(a.app/k)
        cmd = [a.app/"rt_raycast", "-m", mesh, "-w", str(a.width), "-h", str(a.height),
               "--fov", str(a.fov), "--layout", layout] + flags
        env = dict(os.environ, LD_LIBRARY_PATH=str(a.runtime), VORTEX_DRIVER="rtlsim",
                   VORTEX_PROFILING="15", VORTEX_DRAM_MODEL="ramulator")
        proc = subprocess.run(cmd, cwd=wd, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        (a.out/"logs"/(name+".log")).write_text(proc.stdout)
        if proc.returncode or "PASSED!" not in proc.stdout:
            raise RuntimeError(f"simulation failed: {name}\n{proc.stdout[-500:]}")
        gpu, cpu = digest(wd/"output.ppm"), digest(wd/"reference.ppm")
    def ints(pattern):
        m = re.search(pattern, proc.stdout)
        if not m:
            raise ValueError((name, pattern))
        return [int(i) for i in m.groups()]
    instrs, cycles = ints(r"PERF: instrs=(\d+), cycles=(\d+)")
    rays, hits = ints(r"PERF: rtu: rays=(\d+), hits=(\d+)")
    req, misses = ints(r"rtcache: reqs=(\d+).*?miss=(\d+)")
    nodes, size = ints(r"CW-BVH4: (\d+) nodes, (\d+) bytes")
    err, = ints(r"compare: maxdiff=(\d+)")
    assert rays == a.width*a.height and misses <= req and (err==0) == (cpu==gpu), name
    return dict(scene=scene, layout=layout, order=order, width=a.width, height=a.height, fov=a.fov,
                cycles=cycles, instructions=instrs, rays=rays, hits=hits, rt_requests=req, rt_misses=misses,
                scene_nodes=nodes, scene_bytes=size, maxdiff=err, cpu_exact=int(cpu==gpu), image_sha256=gpu,
                cpu_sha256=cpu, kernel_sha256=digest(a.app/binary))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    for key in ("app","runtime","assets","generated","out"):
        p.add_argument(key, type=lambda s: Path(s).resolve())
    p.add_argument("--scenes",choices=SCENES,nargs="+",default=SCENES)
    p.add_argument("--policies",choices=POLICIES,nargs="+",default=POLICIES[:7])
    p.add_argument("--width",type=int,default=32)
    p.add_argument("--height",type=int,default=24)
    p.add_argument("--fov",type=int,default=50)
    p.add_argument("--jobs",type=int,default=4)
    a=p.parse_args()
    (a.out/"logs").mkdir(parents=True,exist_ok=True)
    results=[]
    with ThreadPoolExecutor(a.jobs) as pool:
        tasks=[pool.submit(run,a,scene,policy) for scene,policy in product(a.scenes,a.policies)]
        for task in as_completed(tasks):
            row=task.result(); results.append(row)
            staged=a.out/"runs.tmp"
            with staged.open("w",newline="") as o:
                writer=csv.DictWriter(o,list(row));writer.writeheader()
                writer.writerows(sorted(results,key=lambda r:(r["scene"],r["layout"],r["order"])))
            staged.replace(a.out/"runs.csv")
            print(f"{row['scene']} {row['layout']} {row['order']}: {row['cycles']} cycles, exact={row['cpu_exact']}",flush=True)


if __name__ == "__main__":
    main()
