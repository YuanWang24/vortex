"""Run full-device Verilator raycast using one fixed RV32 application binary."""
import argparse
import csv
import hashlib
import os
from pathlib import Path
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(args, case):
    scene, w, h, fov, stride = case
    mesh = args.assets / (scene + ".obj")
    if not mesh.exists():
        mesh = args.generated / (scene + ".obj")
    assert mesh.is_file(), mesh
    name = f"{scene}-{w}x{h}-f{fov}-s{stride}"
    env = dict(os.environ, LD_LIBRARY_PATH=str(args.runtime), VORTEX_DRIVER="rtlsim",
               VORTEX_PROFILING="15", VORTEX_DRAM_MODEL="ramulator")
    with TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd / "kernel.vxbin").symlink_to(args.app / "kernel.vxbin")
        result = subprocess.run([args.app / "rt_raycast", "-m", mesh, "-w", str(w),
                                 "-h", str(h), "--fov", str(fov), "--row-stride", str(stride)],
                                cwd=wd, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        (args.out / (name+".log")).write_text(result.stdout)
        if result.returncode or "PASSED!" not in result.stdout:
            raise RuntimeError(f"{name} failed, see {args.out / (name+'.log')}")
        count = re.findall(r"PERF: instrs=(\d+), cycles=(\d+)", result.stdout)
        if len(count)!=1: raise ValueError((name, count))
        gpu, cpu = digest(wd / "output.ppm"), digest(wd / "reference.ppm")
        if gpu != cpu:
            raise ValueError(f"{name}: CPU and RTL frame differ; see raw log")
        return dict(scene=scene,width=w,height=h,fov=fov,stride=stride,instructions=int(count[0][0]),
                    cycles=int(count[0][1]),frame_sha256=gpu,reference_sha256=cpu,
                    kernel_sha256=digest(args.app/"kernel.vxbin"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("app","runtime","assets","generated","out"):
        p.add_argument(key,type=lambda s: Path(s).resolve())
    p.add_argument("--suite",choices=["smoke","standard","close","focus"],default="smoke")
    p.add_argument("--jobs",type=int,default=2)
    args = p.parse_args()
    args.out.mkdir(parents=True,exist_ok=True)
    if args.suite == "smoke":
        cases=[("cube",8,8,50,0),("cone",16,12,25,0),("cone",16,12,25,9)]
    elif args.suite == "standard":
        cases=[(s,32,24,50,o) for s in ("cube","cone","sphere","cylinder","crossed_screen_144",
               "crossed_screen_160","panel_rack_144","panel_rack_160") for o in (0,9)]
    elif args.suite == "focus":
        cases=[(s,32,24,50,o) for s in ("cone","crossed_screen_160") for o in (0,9)]
    else:
        cases=[("cone",64,48,25,o) for o in (0,9)]
    with ThreadPoolExecutor(args.jobs) as pool, (args.out / (args.suite+".csv")).open("w",newline="") as output:
        writer = None
        for row in pool.map(lambda case: run(args,case), cases):
            if writer is None:
                writer=csv.DictWriter(output,fieldnames=list(row))
                writer.writeheader()
            writer.writerow(row)
            output.flush()
            print(row["scene"],row["width"],row["stride"],row["cycles"],flush=True)


if __name__ == "__main__":
    main()
