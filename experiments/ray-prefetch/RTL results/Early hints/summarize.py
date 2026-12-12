"""Validate every paired RTL run and write the counters and cycle ratios."""
import argparse
import csv
import re
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED


def read_run(line):
    tokens = dict(re.findall(r"(\w+)=(\w+|-\d+)", line))
    return {k: int(v, 16 if k in {"status", "t"} else 10) for k, v in tokens.items()}


def write_csv(file, rows):
    with file.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("logs", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    modes = ["stack", "parent", "stack-buffer", "parent-buffer"]
    all_runs = []
    cells = {}
    for mode in modes:
        log = (a.logs / (mode + ".log")).read_text()
        runs = [read_run(line) for line in log.splitlines() if line.startswith("PASS ")]
        assert len(runs) == 18, (mode, len(runs))
        for r in runs:
            key = (r["latency"], r["split"], r["mask"])
            group = cells.setdefault(key, {})
            assert mode not in group
            group[mode] = r
            all_runs.append(dict(mode=mode, **r))
            assert r["cycles"] > 0
            if mode.startswith("parent"):
                assert r["parent_candidates"] == 2
                assert 0 <= r["first_hint"] < r["first_box"]
                if r["mask"] & 1:
                    assert r["first_hint"] < r["first_child0_demand"]
            else:
                assert r["parent_candidates"] == 0
            if not mode.endswith("-buffer"):
                assert r["hits"] == r["joins"] == 0

    comparisons = []
    for key, group in sorted(cells.items()):
        assert set(group) == set(modes)
        assert len({(r["status"], r["geom"], r["t"]) for r in group.values()}) == 1
        cyc = {mode.replace("-", "_"): group[mode]["cycles"] for mode in modes}
        comparisons.append(dict(latency=key[0], split=key[1], mask=key[2], **cyc,
            earlier_hints_same_buffer=round(cyc["stack_buffer"]/cyc["parent_buffer"], 6),
            earlier_plus_buffer_vs_stack=round(cyc["stack"]/cyc["parent_buffer"], 6)))
    assert len(comparisons) == 18
    a.output.mkdir(parents=True, exist_ok=True)
    write_csv(a.output / "runs.csv", all_runs)
    write_csv(a.output / "comparisons.csv", comparisons)
    with ZipFile(a.output / "rtl-logs.zip", "w", ZIP_DEFLATED) as archive:
        for mode in modes:
            archive.write(a.logs / (mode + ".log"), mode + ".log")
    print(f"Validated {len(all_runs)} RTL simulations in {len(cells)} paired settings.")


if __name__ == "__main__":
    main()
