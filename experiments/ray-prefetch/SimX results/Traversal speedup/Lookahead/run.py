"""Compare early BVH hints and a bounded prefetch-only result buffer in SimX."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
import hashlib
import os
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED


POLICIES = {
    "off": (0, False, 0, 0),
    "checkpoint": (1, False, 0, 0),
    "gate1": (1, False, 0, 1),
    "early1": (1, True, 0, 0),
    "buffer1": (1, False, 16, 0),
    "early-buffer1": (1, True, 16, 0),
    "early-buffer1-gate": (1, True, 16, 1),
    "fixed2": (2, False, 0, 0),
    "early-buffer2": (2, True, 16, 0),
}
for entries in (4, 16, 32, 64):
    POLICIES[f"b1-buf{entries}"] = (1, True, entries, 0)
    POLICIES[f"b2-buf{entries}"] = (2, True, entries, 0)
    POLICIES[f"demand-buf{entries}"] = (0, False, entries, 0)
    POLICIES[f"checkpoint-buf{entries}"] = (1, False, entries, 0)
    POLICIES[f"fixed-generic{entries}"] = (1, False, entries, 0)
POLICIES.update({
    "b1-buf32-gate": (1, True, 32, 1),
    "b2-buf32-gate": (2, True, 32, 1),
    "checkpoint-b2-buf32": (2, False, 32, 0),
    "fixed-generic32-b2": (2, False, 32, 0),
})


def measure(args, case):
    scene, stride, policy = case
    budget, early, buffer, threshold = POLICIES[policy]
    assets = args.repo / "tests/regression/raycast/assets"
    mesh = assets / (scene + ".obj")
    if not mesh.exists():
        mesh = args.scenes_dir / (scene + ".obj")
    env = dict(os.environ, VX_RTU_STATS="1", VORTEX_DRIVER="simx",
               VORTEX_DRAM_MODEL="ramulator", VORTEX_PROFILING="15",
               VX_RTU_TTP=str(int(budget > 0)), VX_RTU_TTP_BUDGET=str(budget or 1))
    for key, value in (("VX_RTU_EARLY_HINTS", int(early)), ("VX_RTU_PF_BUFFER", buffer),
                       ("VX_RTU_TTP_OCC_LIMIT", threshold),
                       ("VX_RTU_DEMAND_BUFFER", int(policy.startswith(("demand-buf","fixed-generic"))))):
        env.pop(key, None)
        if value:
            env[key] = str(value)
    app = args.build / "tests/raytracing/rt_raycast"
    env["LD_LIBRARY_PATH"] = str(args.build / "sw/runtime") + ":" + env.get("LD_LIBRARY_PATH", "")
    with tempfile.TemporaryDirectory() as tmp:
        wd = Path(tmp)
        (wd / "kernel.vxbin").symlink_to(app / "kernel.vxbin")
        result = subprocess.run([app / "rt_raycast", "-m", mesh, "-w", str(args.width),
                                 "-h", str(args.height), "--row-stride", str(stride), "--fov", str(args.fov)],
                                cwd=wd, env=env, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        log = result.stdout
        if result.returncode or "PASSED!" not in log:
            raise ValueError((case,log[-2000:]))
        stats = {k:int(v) for k,v in re.findall(r"\b(\w+)=(\d+)", log)}
        assert stats["rays"] == args.width * args.height, case
        if not args.record_reference_differences:
            assert stats["maxdiff"] == stats["mismatched"] == 0, case
        completed = stats.get("ttp_completed",0)
        # Final speculative reads might still be queued at kernel completion.
        assert 0 <= stats.get("ttp_issued",0) - completed <= budget, case
        if budget: assert stats["ttp_budget"] == budget and stats["ttp_occ_limit"] == threshold
        pixel_hash = hashlib.sha256((wd / "output.ppm").read_bytes()).hexdigest()
        cpu_hash = hashlib.sha256((wd / "reference.ppm").read_bytes()).hexdigest()
    row=dict(scene=scene,stride=stride,policy=policy,width=args.width,height=args.height,fov=args.fov,
             image_sha256=pixel_hash, reference_sha256=cpu_hash, cpu_exact=int(cpu_hash==pixel_hash))
    for key in ("cycles","instrs","rays","rays_hit","rays_miss","mem_reads","busy_ticks",
                "ttp_issued","ttp_completed","pf_buffer_hits","pf_flight_joins","maxdiff","mismatched"):
        row[key]=stats.get(key,0)
    return row,log


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo",type=Path)
    p.add_argument("build",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--scenes-dir",type=Path,default=Path(__file__).resolve().parent.parent/"Scenes")
    p.add_argument("--scenes",nargs="+",default=["cube","cone","sphere","cylinder","crossed_screen_144"])
    p.add_argument("--policies",nargs="+",choices=POLICIES,default=list(POLICIES))
    p.add_argument("--strides",nargs="+",type=int,default=[0,9])
    p.add_argument("--width",type=int,default=32)
    p.add_argument("--height",type=int,default=24)
    p.add_argument("--fov",type=int,choices=[25,50],default=50)
    p.add_argument("--jobs",type=int,default=5)
    p.add_argument("--record-reference-differences",action="store_true",
                   help="Keep CPU-mismatch diagnostics, exclude non-exact cells from performance claims.")
    args=p.parse_args()
    args.output.mkdir(exist_ok=True,parents=True)
    args.repo,args.build=args.repo.resolve(),args.build.resolve()
    cases=[(s,o,policy) for s in args.scenes for o in args.strides for policy in args.policies]
    rows=[]; checks={}; images={}
    with ThreadPoolExecutor(args.jobs) as pool, ZipFile(args.output/"logs.zip","w",ZIP_DEFLATED) as logs:
        for row,log in pool.map(lambda c:measure(args,c),cases):
            key=(row["scene"],row["stride"])
            assert checks.setdefault(key,row["instrs"]) == row["instrs"]
            assert images.setdefault(key[0],row["image_sha256"]) == row["image_sha256"]
            logs.writestr(f"{key[0]}-{key[1]}-{row['policy']}.log",log)
            rows.append(row)
    with (args.output/"runs.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,list(rows[0]));w.writeheader();w.writerows(rows)
    for s,o in checks:
        group={r["policy"]:r for r in rows if (r["scene"],r["stride"])==(s,o)}
        if "checkpoint" in group:
            print(s,o," ".join(f"{n}={group['checkpoint']['cycles']/r['cycles']:.4f}x" for n,r in group.items()))


if __name__=="__main__":
    main()
