"""Summarize the joint layout and traversal design with single-change controls."""
import csv
import math
from collections import defaultdict
from pathlib import Path


def main():
    root = Path(__file__).resolve().parent
    rows = []
    for suite in ("stock", "targeted", "close", "repeat64"):
        cases = defaultdict(dict)
        with (root / suite / "runs.csv").open() as handle:
            for r in csv.DictReader(handle):
                cases[(r["scene"], r["row_stride"])][r["layout"], r["bounds"], r["policy"]] = r
        for (scene, stride), c in cases.items():
            off, fixed = c["packed", "off", "off"], c["packed", "off", "fixed"]
            optimized, drop_pf = c["aligned", "prune", "fixed"], c["aligned", "prune", "off"]
            align = c["aligned", "off", "fixed"]
            prune = c["packed", "prune", "fixed"]
            assert len({(r["instrs"], r["rgb_sha256"], r["rays_hit"]) for r in c.values()}) == 1
            a, b, n = int(off["cycles"]), int(fixed["cycles"]), int(optimized["cycles"])
            row = dict(suite=suite, scene=scene, stride=stride, width=off["width"],
                       height=off["height"], fov=off.get("fov", 50),
                       packed_off_cycles=a, packed_checkpoint_cycles=b,
                       aligned_fixed_cycles=align["cycles"], packed_prune_fixed_cycles=prune["cycles"],
                       aligned_prune_off_cycles=drop_pf["cycles"], aligned_prune_fixed_cycles=n,
                       speedup_vs_off=a/n, speedup_vs_checkpoint=b/n,
                       packed_bytes=off["scene_bytes"], aligned_bytes=optimized["scene_bytes"],
                       skipped_stack_entries=optimized["pop_skips"], rays=off["rays"])
            rows.append(row)
        group = [r for r in rows if r["suite"] == suite]
        print(suite, "speedup vs checkpoint", round(math.exp(sum(math.log(r["speedup_vs_checkpoint"]) for r in group)/len(group)), 5))
    with (root / "comparisons.csv").open("w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
