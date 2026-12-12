"""Summarize fixed-to-gated changes within identical workload settings."""

import csv
import math
from pathlib import Path
import sys


def summarize(folder):
    with (folder / "runs.csv").open() as handle:
        rows = list(csv.DictReader(handle))
    groups = {}
    for row in rows:
        key = (row["scene"], int(row["row_stride"]), int(row["reads_per_pixel"]), row["placement"])
        policies = groups.setdefault(key, {})
        assert row["policy"] not in policies
        policies[row["policy"]] = row
    pairs = []
    for (scene, stride, reads, placement), policies in groups.items():
        fixed, gate = policies["fixed"], policies["gate"]
        for field in ("image_sha256", "rays", "rays_hit", "instrs", "reads_per_pixel"):
            assert fixed[field] == gate[field]
        f, g = int(fixed["cycles"]), int(gate["cycles"])
        sf = int(fixed["overlap_shader_reads"])
        sg = int(gate["overlap_shader_reads"])
        lf = int(fixed["overlap_shader_request_ticks"]) / sf if sf else None
        lg = int(gate["overlap_shader_request_ticks"]) / sg if sg else None
        pairs.append(dict(scene=scene, row_stride=stride, reads_per_pixel=reads, placement=placement,
                          fixed_cycles=f, gate_cycles=g, gate_minus_fixed_cycles=g - f,
                          change_percent=round(100 * (g / f - 1), 5),
                          fixed_prefetches=int(fixed["ttp_issued"]), gate_prefetches=int(gate["ttp_issued"]),
                          fixed_shader_read_cycles=round(lf, 4) if lf is not None else "",
                          gate_shader_read_cycles=round(lg, 4) if lg is not None else ""))
    with (folder / "pairs.csv").open("w", newline="") as handle:
        out = csv.DictWriter(handle, list(pairs[0]))
        out.writeheader()
        out.writerows(pairs)
    for mode, reads in sorted({(p["placement"], p["reads_per_pixel"]) for p in pairs}):
        cases = [p for p in pairs if p["placement"] == mode and p["reads_per_pixel"] == reads]
        changes = [p["gate_minus_fixed_cycles"] for p in cases]
        mean_ratio = math.exp(sum(math.log(p["gate_cycles"] / p["fixed_cycles"]) for p in cases) / len(cases))
        print(mode, reads, f"faster={sum(x < 0 for x in changes)} tied={changes.count(0)}",
              f"slower={sum(x > 0 for x in changes)} cycle_change={100*(mean_ratio-1):+.4f}%")


if __name__ == "__main__":
    summarize(Path(sys.argv[1]))
