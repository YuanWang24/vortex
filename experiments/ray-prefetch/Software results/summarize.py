"""Pair variants against packed raster, verify frames, and aggregate by scene."""
import argparse
import csv
import json
from pathlib import Path
import re
from statistics import geometric_mean


def save(file, rows):
    with file.open("w", newline="") as out:
        writer=csv.DictWriter(out, list(rows[0])); writer.writeheader(); writer.writerows(rows)

def load_runs(path):
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    for row in rows:
        name = "{scene}-{width}x{height}-f{fov}-{layout}-{order}.log".format(**row)
        log = (path.parent / "logs" / name).read_text()
        counters = re.search(r"box_tests=(\d+).*?tri_tests=(\d+).*?busy=(\d+)", log)
        assert counters and "PASSED!" in log, name
        row["box_tests"], row["tri_tests"], row["busy"] = counters.groups()
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("directory",type=Path)
    p.add_argument("--archive",type=Path,help="original, same hardware and unmodified raster/dispersed kernel")
    p.add_argument("--supplement",type=Path,help="additional runs.csv with disjoint policies on the same hardware")
    a=p.parse_args()
    runs = load_runs(a.directory / "runs.csv")
    if a.supplement:
        runs.extend(load_runs(a.supplement))
    base={r["scene"]:r for r in runs if r["layout"]=="packed" and r["order"]=="raster"}
    assert base, "missing packed raster"
    assert len({(r["scene"],r["layout"],r["order"]) for r in runs})==len(runs)
    dimensions={(r["width"],r["height"],r["fov"]) for r in runs}
    assert len(dimensions)==1
    archive={}
    if a.archive:
        with a.archive.open() as f: archive={(r["scene"],r["stride"]):r for r in csv.DictReader(f)}
    comparisons=[]; groups={}
    for r in runs:
        b=base[r["scene"]]
        assert r["cpu_exact"]==b["cpu_exact"]=="1", r
        assert all(r[k]==b[k] for k in ("scene_nodes","hits","rays","box_tests","tri_tests","cpu_sha256","image_sha256")), r
        if r["order"]=="raster":
            assert r["instructions"]==b["instructions"] and r["kernel_sha256"]==b["kernel_sha256"]
        if archive and r["layout"]=="packed" and r["order"] in ("raster","dispersed"):
            ref=archive[r["scene"],"0" if r["order"]=="raster" else "9"]
            assert all(ref[k]==r[k] for k in ("fov","height","width","cycles","instructions","kernel_sha256")), r
            assert r["image_sha256"]==ref["frame_sha256"],r
        ratios={field:int(r[field])/int(b[field]) for field in ("cycles","instructions","rt_requests","scene_bytes")}
        bm=int(b["rt_misses"]); rm=int(r["rt_misses"])
        ratio=1/ratios["cycles"]
        row=dict(scene=r["scene"], layout=r["layout"], order=r["order"], cycles=r["cycles"], base_cycles=b["cycles"],
                 speedup=ratio, rt_requests=r["rt_requests"], base_requests=b["rt_requests"], rt_misses=rm,
                 base_misses=bm, scene_bytes=r["scene_bytes"], base_bytes=b["scene_bytes"],
                 box_tests=r["box_tests"], tri_tests=r["tri_tests"], busy_cycles=r["busy"], base_busy_cycles=b["busy"])
        comparisons.append(row)
        g=groups.setdefault((r["layout"],r["order"]),[])
        g.append((row,ratios))
    summaries=[]
    for (layout,order),g in groups.items():
        ratios=[row["speedup"] for row,_ in g]
        summaries.append(dict(layout=layout,order=order,scenes=len(g),gm_speedup=geometric_mean(ratios),
            faster=sum(v>1 for v in ratios),slower=sum(v<1 for v in ratios),speedup_min=min(ratios),speedup_max=max(ratios),
            total_requests=sum(int(row["rt_requests"]) for row,_ in g),
            total_misses=sum(row["rt_misses"] for row,_ in g),
            gm_scene_size_ratio=geometric_mean(r["scene_bytes"] for _,r in g)))
    save(a.directory/"comparisons.csv",comparisons); save(a.directory/"summary.csv",summaries)
    by_key={(r["scene"],r["layout"],r["order"]):r for r in runs}
    controls=[]
    for r in runs:
        if r["order"]!="static":
            continue
        key=(r["scene"],r["layout"])
        t=by_key[(*key,"tile")]
        b=by_key[(*key,"raster")]
        controls.append(dict(scene=r["scene"],layout=r["layout"],generic_cycles=b["cycles"],
                             static_cycles=r["cycles"],tile_cycles=t["cycles"],
                             generic_over_static=int(b["cycles"])/int(r["cycles"]),
                             static_over_tile=int(r["cycles"])/int(t["cycles"]),
                             static_instrs=r["instructions"],tile_instrs=t["instructions"],
                             static_misses=r["rt_misses"],tile_misses=t["rt_misses"]))
    if controls:
        save(a.directory/"order_control.csv",controls)
        aggregate=[]
        for layout in sorted({c["layout"] for c in controls}):
            group=[c for c in controls if c["layout"]==layout]
            ratios=[c["static_over_tile"] for c in group]
            aggregate.append(dict(layout=layout,scenes=len(group),
                                  gm_generic_over_static=geometric_mean(c["generic_over_static"] for c in group),
                                  gm_static_over_tile=geometric_mean(ratios),
                                  tile_faster=sum(x>1 for x in ratios),tile_slower=sum(x<1 for x in ratios)))
        save(a.directory/"order_control_summary.csv",aggregate)
    print(json.dumps(summaries,indent=2))


if __name__=="__main__":
    main()
