"""Summarize frozen matched trials; speedup is baseline cycles / history cycles."""
import csv
import math
from pathlib import Path
from zipfile import ZipFile


def load(folder):
    pairs = []
    for group in ("standard-development","standard-heldout","cone-64","cone-96"):
        with (folder/group/"runs.csv").open() as f:
            rows=list(csv.DictReader(f))
        with ZipFile(folder/group/"logs.zip") as z:
            assert len(z.namelist()) == len(rows) and z.testzip() is None
        for baseline,delay,history in zip(rows[::3],rows[1::3],rows[2::3]):
            assert [r["policy"] for r in (baseline,delay,history)] == ["baseline","delay","history"]
            for k in ("scene","stride","width","height","fov","image_sha256","reference_sha256","instrs","rays_hit"):
                assert baseline[k] == delay[k] == history[k]
            assert all(r["cpu_exact"]=="1" for r in (baseline,delay,history))
            b,d,h = (int(r["cycles"]) for r in (baseline,delay,history))
            pair=dict(profile=group, scene=baseline["scene"], stride=baseline["stride"],
                      baseline_cycles=b,delay_cycles=d,history_cycles=h,
                      speedup_vs_baseline=b/h,speedup_vs_delay=d/h,
                      baseline_prefetches=int(baseline["ttp_issued"]),
                      history_prefetches=int(history["ttp_issued"]))
            for key,value in history.items():
                if key.startswith("ch_"): pair[key]=int(value)
            pairs.append(pair)
    return pairs


def describe(rows):
    base=[r["speedup_vs_baseline"] for r in rows]
    delay=[r["speedup_vs_delay"] for r in rows]
    acc = lambda k:sum(r[k] for r in rows)
    gm=lambda v: math.exp(sum(map(math.log,v))/len(v))
    return dict(pairs=len(rows), faster=sum(x>1 for x in base), tied=base.count(1.0),
                slower=sum(x<1 for x in base),gm_baseline=gm(base),gm_delay=gm(delay),
                min_speedup=min(base),max_speedup=max(base),
                history_accuracy=acc("ch_correct") / acc("ch_evaluated"),
                static_first_accuracy=acc("ch_static_correct") / acc("ch_evaluated"),
                tag_hit_rate=acc("ch_hits")/acc("ch_reads"), lookup_reads=acc("ch_reads"),
                conflicts=acc("ch_conflicts"), changed=acc("ch_changed"), evaluated=acc("ch_evaluated"),
                correct=acc("ch_correct"),static_correct=acc("ch_static_correct"),
                writes=acc("ch_writes"), dropped=acc("ch_dropped"),
                pf_fixed=acc("baseline_prefetches"), pf_history=acc("history_prefetches"))


if __name__ == "__main__":
    folder=Path(__file__).resolve().parent
    pairs=load(folder)
    with (folder/"pairs.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,list(pairs[0]));w.writeheader();w.writerows(pairs)
    groups = {
        "standard": [p for p in pairs if p["profile"].startswith("standard")],
        "held_geometry": [p for p in pairs if p["profile"]=="standard-heldout"],
        "cone64": [p for p in pairs if p["profile"]=="cone-64"],
        "cone96": [p for p in pairs if p["profile"]=="cone-96"],
        "all":pairs,
    }
    result = [dict(group=k, **describe(v)) for k,v in groups.items()]
    with (folder/"summary.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,list(result[0]));w.writeheader();w.writerows(result)
    for r in result: print(r)
