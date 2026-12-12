"""Assemble pairing, exact-image eligibility and baseline-specific speedups."""
import csv
from pathlib import Path
import math
import sys


def main(directory):
    with (directory / "runs.csv").open() as f:
        rows = list(csv.DictReader(f))
    groups = {}
    for row in rows:
        key = (row["scene"], row["stride"])
        assert row["policy"] not in groups.setdefault(key, {})
        groups[key][row["policy"]] = row
    output = []
    for (scene, stride), policies in groups.items():
        for depth in (1, 2):
            candidate = policies[f"b{depth}-buf32"]
            results = {"scene": scene, "stride": stride, "fov": candidate["fov"],
                       "width": candidate["width"], "height": candidate["height"], "budget": depth,
                       "max_rgb_error": candidate["maxdiff"], "eligible": candidate["cpu_exact"],
                       "hits": candidate["rays_hit"], "new_cycles": candidate["cycles"]}
            refs = {"off": "off", "checkpoint": "checkpoint", "same_budget": "checkpoint" if depth == 1 else "fixed2",
                    "same_prefetch_buffer": "checkpoint-buf32" if depth == 1 else "checkpoint-b2-buf32",
                    "same_generic_buffer": "fixed-generic32" if depth == 1 else "fixed-generic32-b2",
                    "demand_buffer": "demand-buf32", "gate_on": f"b{depth}-buf32-gate"}
            for field, name in refs.items():
                ref = policies[name]
                assert all(ref[k] == candidate[k] for k in ["image_sha256","reference_sha256","instrs","rays_hit"])
                results[field + "_cycles"] = ref["cycles"]
                results["speedup_vs_" + field] = round(int(ref["cycles"])/int(candidate["cycles"]),7)
            output.append(results)
    with (directory/"comparisons.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,list(output[0]))
        writer.writeheader()
        writer.writerows(output)
    for d in (1,2):
        valid=[r for r in output if r["budget"]==d and r["eligible"]=="1"]
        if not valid: continue
        for key in ("off","checkpoint","same_budget","same_prefetch_buffer","same_generic_buffer","demand_buffer"):
            col="speedup_vs_"+key
            ratios=[r[col] for r in valid]
            print(directory.name,"B",d,key, len(valid),"GM",round(math.exp(sum(map(math.log,ratios))/len(valid)),5),
                  ">=1.15",sum(v>=1.15 for v in ratios),"min/max",min(ratios),max(ratios))


if __name__=="__main__":
    for path in sys.argv[1:]:
        main(Path(path))
