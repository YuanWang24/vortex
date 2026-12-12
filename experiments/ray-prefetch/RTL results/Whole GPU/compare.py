"""Join the four full-GPU RTL variants, reject mismatched work or reference frames."""
import csv
import re
from pathlib import Path
from statistics import geometric_mean

HERE = Path(__file__).resolve().parent
MODES = ("checkpoint", "buffer", "early-buffer", "history")
KEY = ("scene", "width", "height", "fov", "stride")
RT_STATS = re.compile(
    r"rtu: rays=(\d+), hits=(\d+).*?box_tests=(\d+).*?tri_tests=(\d+)"
    r".*?rtcache: reqs=(\d+).*?miss=(\d+)"
)


def load_mode(mode, suite):
    with (HERE / mode / (suite + ".csv")).open(newline="") as file:
        rows = list(csv.DictReader(file))
    indexed = {tuple(r[k] for k in KEY): r for r in rows}
    assert len(rows) == len(indexed)
    return indexed


def read_log(mode, key, measured):
    scene, width, height, fov, stride = key
    path = HERE / mode / f"{scene}-{width}x{height}-f{fov}-s{stride}.log"
    raw = path.read_text()
    pixels = int(width) * int(height)
    assert f"compare: maxdiff=0 mismatched=0/{pixels} (0%)" in raw, path
    assert "PASSED!" in raw, path
    perf = re.findall(r"PERF: instrs=(\d+), cycles=(\d+)", raw)
    assert perf == [(measured["instructions"], measured["cycles"])], path
    stats = RT_STATS.search(raw)
    assert stats and int(stats[1]) == pixels, path
    return tuple(map(int, stats.groups()))


def compare():
    out = []
    for suite, expected in (("smoke", 3), ("standard", 16), ("close", 2)):
        modes = {m: load_mode(m, suite) for m in MODES}
        base = modes["checkpoint"]
        assert len(base) == expected and all(v.keys() == base.keys() for v in modes.values())
        for key, checkpoint in base.items():
            row = dict(suite=suite, **dict(zip(KEY, key)), instructions=checkpoint["instructions"],
                       frame_sha256=checkpoint["frame_sha256"])
            for mode in MODES:
                measured = modes[mode][key]
                assert measured["frame_sha256"] == measured["reference_sha256"] == checkpoint["frame_sha256"]
                assert measured["instructions"] == checkpoint["instructions"]
                assert measured["kernel_sha256"] == checkpoint["kernel_sha256"]
                row[f"{mode}_cycles"] = int(measured["cycles"])
                rays, hits, boxes, triangles, reads, misses = read_log(mode, key, measured)
                work = (rays, hits, boxes, triangles)
                if mode == "checkpoint":
                    reference_work = work
                assert work == reference_work, (mode, key, work, reference_work)
                row[f"{mode}_rtcache_reads"] = reads
                row[f"{mode}_rtcache_misses"] = misses
            for mode in MODES[1:]:
                row[mode+"_speedup_vs_checkpoint"] = row["checkpoint_cycles"] / row[mode+"_cycles"]
            row["earlier_hints_vs_same_buffer"] = row["buffer_cycles"] / row["early-buffer_cycles"]
            row["history_vs_same_early_buffer"] = row["early-buffer_cycles"] / row["history_cycles"]
            out.append(row)
        current = [r for r in out if r["suite"] == suite]
        print(suite, len(current), "final geometric mean speedup over checkpoint:",
              geometric_mean(r["history_speedup_vs_checkpoint"] for r in current))
    with (HERE/"comparisons.csv").open("w",newline="") as dst:
        writer = csv.DictWriter(dst,fieldnames=list(out[0]))
        writer.writeheader()
        writer.writerows(out)


if __name__ == "__main__":
    compare()
