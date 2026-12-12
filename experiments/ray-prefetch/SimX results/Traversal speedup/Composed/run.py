"""Compare aligned/packed BVHs and earlier prefetch hints at fixed hardware."""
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

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="Vortex tree with stock OBJ meshes")
    parser.add_argument("app", type=Path, help="Directory with alignment-capable rt_raycast and stock kernel.vxbin")
    parser.add_argument("lib", type=Path, help="sw/runtime of the early-lookahead SimX build")
    parser.add_argument("out", type=Path)
    parser.add_argument("--scenes-dir", type=Path, default=Path(__file__).resolve().parent.parent/"Scenes")
    parser.add_argument("--budget", type=int, required=True)
    parser.add_argument("--entries", type=int, required=True)
    parser.add_argument("--width", type=int, default=32)
    parser.add_argument("--height", type=int, default=24)
    parser.add_argument("--jobs", type=int, default=5)
    parser.add_argument("--scenes", nargs="+", default=["cube","cone","cylinder","sphere","crossed_screen_144","crossed_screen_160"])
    args = parser.parse_args()
    args.app, args.lib = args.app.resolve(), args.lib.resolve()
    args.out.mkdir(exist_ok=True, parents=True)
    configs = {
        "off": (0, False, 0, False),
        "checkpoint": (1, False, 0, False),
        "fixed-budget": (args.budget, False, 0, False),
        "early-nobuf": (args.budget, True, 0, False),
        "checkpoint-pfbuf": (args.budget, False, args.entries, False),
        "demand-buf": (0, False, args.entries, True),
        "fixed-generic-buf": (args.budget, False, args.entries, True),
        "early-pfbuf": (args.budget, True, args.entries, False),
    }
    if args.budget == 1:
        del configs["fixed-budget"]
    cases = [(s,o,l,p) for s in args.scenes
             for o in (0,9) for l in ("packed","aligned") for p in configs]
    def run(case):
        s, order, layout, policy = case
        b, early, entries, demand = configs[policy]
        gpuenv = dict(os.environ, VORTEX_DRIVER="simx", VORTEX_DRAM_MODEL="ramulator",
                      VORTEX_PROFILING="15", VX_RTU_TTP=str(int(b>0)), VX_RTU_TTP_BUDGET=str(b or 1),
                      VX_RTU_STATS="1", VX_RAYCAST_NODE_LAYOUT=layout,
                      LD_LIBRARY_PATH=str(args.lib)+":"+os.environ.get("LD_LIBRARY_PATH",""))
        for key,val in (("VX_RTU_EARLY_HINTS",early),("VX_RTU_PF_BUFFER",entries),("VX_RTU_DEMAND_BUFFER",demand),
                        ("VX_RTU_TTP_OCC_LIMIT",0),("VX_RTU_STACK_BOUNDS",0)):
            gpuenv.pop(key,None)
            if val: gpuenv[key]=str(int(val))
        mesh = args.source / "tests/regression/raycast/assets" / (s+".obj")
        if not mesh.exists(): mesh = args.scenes_dir/(s+".obj")
        with tempfile.TemporaryDirectory(prefix="rt-layout-") as wd:
            work=Path(wd)
            (work/"kernel.vxbin").symlink_to(args.app/"kernel.vxbin")
            sim=subprocess.run([args.app/"rt_raycast","-m",mesh,"-w",str(args.width),"-h",str(args.height),"--row-stride",str(order)],
                               env=gpuenv,cwd=work,stdout=subprocess.PIPE, stderr=subprocess.STDOUT,text=True)
            if sim.returncode or "PASSED!" not in sim.stdout:
                raise RuntimeError(f"{case}: {sim.stdout[-1500:]}")
            image=(work/"output.ppm").read_bytes()
            assert image==(work/"reference.ppm").read_bytes()
        stats={k:int(v) for k,v in re.findall(r"\b(\w+)=(\d+)",sim.stdout)}
        assert stats["maxdiff"]==stats["mismatched"]==0 and stats["rays"]==args.width*args.height
        if b:
            assert "pf_buffer_hits" in stats and stats["ttp_budget"]==b
            assert 0 <= stats["ttp_issued"] - stats["ttp_completed"] <= b
        n, size=re.search(r"CW-BVH4: (\d+) nodes, (\d+) bytes",sim.stdout).groups()
        row=dict(scene=s,stride=order,layout=layout,policy=policy,budget=b,buffer_entries=entries,
                 early=int(early),save_demand=int(demand),width=args.width,height=args.height,
                 nodes=int(n),bytes=int(size),image=hashlib.sha256(image).hexdigest())
        row.update({k:stats.get(k,0) for k in ["cycles","instrs","rays_hit","mem_reads","ttp_issued","ttp_completed","pf_buffer_hits","pf_flight_joins","maxdiff"]})
        return row,sim.stdout
    rows, checks = [], {}
    with ThreadPoolExecutor(args.jobs) as pool, ZipFile(args.out/"logs.zip","w",ZIP_DEFLATED) as logs:
        for case,(row,log) in zip(cases,pool.map(run,cases)):
            assert (row["image"],row["instrs"],row["rays_hit"])==checks.setdefault(case[:2],(row["image"],row["instrs"],row["rays_hit"]))
            rows.append(row)
            logs.writestr("-".join(map(str,case))+".log",log)
            if len(rows)%20==0: print(f"{len(rows)}/{len(cases)} passed",flush=True)
    with (args.out/"runs.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,rows[0]); writer.writeheader(); writer.writerows(rows)
    print(f"{len(rows)} runs verified",flush=True)

if __name__=="__main__":
    main()
