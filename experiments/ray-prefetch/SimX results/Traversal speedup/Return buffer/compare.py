"""Pair renders, check equivalence, and report the fixed-work speedup."""
import csv
import statistics
import sys
from pathlib import Path


def read(path):
    with path.open(newline="") as file:
        rows = list(csv.DictReader(file))
    keys = ("scene", "stride", "width", "height", "fov")
    indexed = {tuple(row[key] for key in keys): row for row in rows}
    assert len(indexed) == len(rows)
    return indexed


out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parent
summary = []
for group in ("standard", "close-64", "close-96"):
    fifo = read(out / (group + "-0") / "runs.csv")
    second = read(out / (group + "-1") / "runs.csv")
    lru = read(out / (group + "-2") / "runs.csv")
    assert fifo.keys() == second.keys() == lru.keys()
    ratios = {"second_chance": [], "lru": []}
    for key, old in fifo.items():
        compared = dict(group=group, scene=key[0], stride=key[1], width=key[2],
                        height=key[3], fov=key[4], fifo_cycles=old["cycles"],
                        fifo_hits=old["pf_buffer_hits"])
        exact = old["image_sha256"] == old["reference_sha256"]
        compared["cpu_exact"] = int(exact)
        for policy, new in (("second_chance", second[key]), ("lru", lru[key])):
            for field in ("instrs", "rays", "rays_hit", "rays_miss", "image_sha256", "reference_sha256"):
                assert old[field] == new[field], (key, policy, field)
            assert int(old["cpu_exact"]) == int(new["cpu_exact"]) == exact
            ratio = int(old["cycles"]) / int(new["cycles"])
            if exact:
                ratios[policy].append(ratio)
            compared[policy + "_cycles"] = new["cycles"]
            compared[policy + "_hits"] = new["pf_buffer_hits"]
            compared[policy + "_speedup_vs_fifo"] = f"{ratio:.8f}" if exact else ""
        summary.append(compared)
    for policy, data in ratios.items():
        print(f"{group} / {policy}: {len(data)} exact pairs, geometric mean {statistics.geometric_mean(data):.5f}x")
with (out / "comparisons.csv").open("w", newline="") as file:
    writer = csv.DictWriter(file, fieldnames=summary[0])
    writer.writeheader()
    writer.writerows(summary)
