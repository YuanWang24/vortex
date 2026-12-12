"""Evaluate the matched two-factor interaction with the original occupancy gate."""
import csv
import math
from pathlib import Path
from zipfile import ZipFile


def read_group(folder):
    with (folder/"runs.csv").open() as f:
        rows=list(csv.DictReader(f))
    with ZipFile(folder/"logs.zip") as z:
        assert len(z.namelist()) == len(rows) and z.testzip() is None
    return {(r["scene"],r["stride"],r["policy"]):r for r in rows}


def main():
    folder=Path(__file__).resolve().parent
    joined=[]
    for group in ("standard-development","standard-heldout","cone-64","cone-96"):
        ungated=read_group(folder.parent/group)
        gated=read_group(folder/group)
        for (scene,order,mode),b in ungated.items():
            if mode != "baseline": continue
            h=ungated[scene,order,"history"]
            g=gated[scene,order,"baseline"]
            hg=gated[scene,order,"history"]
            for r in (h,g,hg):
                for key in ("scene","stride","width","height","fov","image_sha256","reference_sha256","instrs","rays_hit"):
                    assert b[key] == r[key]
                assert r["cpu_exact"]=="1"
            B,H,G,HG=(int(r["cycles"]) for r in (b,h,g,hg))
            joined.append(dict(profile=group,scene=scene,stride=order,
                base_cycles=B,history_cycles=H,gate_cycles=G,history_gate_cycles=HG,
                history_vs_base=B/H,gate_vs_base=B/G,
                combined_vs_base=B/HG,combined_vs_gate=G/HG,
                combined_vs_history=H/HG,interaction=(G/HG)/(B/H),
                base_prefetches=b["ttp_issued"],history_prefetches=h["ttp_issued"],
                gate_prefetches=g["ttp_issued"],history_gate_prefetches=hg["ttp_issued"]))
    with (folder/"factorial.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,list(joined[0]))
        w.writeheader();w.writerows(joined)
    for label,group in [("standard",[r for r in joined if r["profile"].startswith("standard")]),
                        ("held geometry",[r for r in joined if r["profile"]=="standard-heldout"]),
                        ("cone64",[r for r in joined if r["profile"]=="cone-64"]),
                        ("cone96",[r for r in joined if r["profile"]=="cone-96"]),
                        ("all",joined)]:
        print(label)
        for key in ("history_vs_base","gate_vs_base","combined_vs_base","combined_vs_gate","combined_vs_history","interaction"):
            ratios=[r[key] for r in group]
            print(key,math.exp(sum(map(math.log,ratios))/len(ratios)),sum(x>1 for x in ratios),
                  sum(x==1 for x in ratios),sum(x<1 for x in ratios))


if __name__=="__main__":
    main()
