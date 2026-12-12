"""Compare the same two launch orders on checkpoint and final RTL."""

import csv
from pathlib import Path
import re
from statistics import geometric_mean


HERE = Path(__file__).resolve().parent
ARCHIVE = HERE.parent / "RTL results" / "Whole GPU" / "comparisons.csv"


def measure(directory, layout, orders):
    with (directory / "runs.csv").open(newline="") as file:
        rows = [r for r in csv.DictReader(file)
                if r["layout"] == layout and r["order"] in orders]
    result = {}
    for r in rows:
        scene, order = r["scene"], r["order"]
        log = (directory / "logs" / f"{scene}-32x24-f50-{layout}-{order}.log").read_text()
        assert "PASSED!" in log and "maxdiff=0 mismatched=0/768" in log
        assert int(r["rays"]) == 768 and r["image_sha256"] == r["cpu_sha256"]
        assert (r["width"], r["height"], r["fov"]) == ("32", "24", "50")
        assert re.findall(r"PERF: instrs=(\d+), cycles=(\d+)", log) == [(r["instructions"], r["cycles"])]
        work = re.search(r"rtu: rays=(\d+), hits=(\d+).*?box_tests=(\d+).*?tri_tests=(\d+)", log)
        assert work, (scene, order)
        result[scene, order] = (r, work.groups())
    assert len(result) == len(rows) == 8 * len(orders), directory
    return result


def main():
    checkpoint = measure(HERE / "checkpoint", "packed", {"raster", "tile"})
    final = measure(HERE / "standard", "packed", {"raster", "tile"})
    aligned = measure(HERE / "standard", "aligned", {"tile"})
    with ARCHIVE.open(newline="") as file:
        original = {r["scene"]: r for r in csv.DictReader(file)
                    if r["suite"] == "standard" and r["stride"] == "0"}
    results = []
    for scene, archived in original.items():
        ref, ref_work = checkpoint[scene, "raster"]
        row = {"scene": scene}
        for machine, data in (("checkpoint", checkpoint), ("final", final)):
            for order in ("raster", "tile"):
                trial, work = data[scene, order]
                assert work == ref_work, (machine, scene, order, work, ref_work)
                assert trial["cpu_sha256"] == archived["frame_sha256"] == ref["cpu_sha256"]
                assert trial["kernel_sha256"] == checkpoint[scene, order][0]["kernel_sha256"]
                assert trial["instructions"] == checkpoint[scene, order][0]["instructions"]
                row[f"{machine}_{order}_cycles"] = int(trial["cycles"])
        assert row["checkpoint_raster_cycles"] == int(archived["checkpoint_cycles"])
        assert row["final_raster_cycles"] == int(archived["history_cycles"])
        aligned_tile, work = aligned[scene, "tile"]
        assert work == ref_work and aligned_tile["cpu_sha256"] == ref["cpu_sha256"]
        assert aligned_tile["instructions"] == final[scene, "tile"][0]["instructions"]
        assert aligned_tile["kernel_sha256"] == final[scene, "tile"][0]["kernel_sha256"]
        row["final_aligned_tile_cycles"] = int(aligned_tile["cycles"])
        row["tile_vs_raster_checkpoint"] = row["checkpoint_raster_cycles"] / row["checkpoint_tile_cycles"]
        row["tile_vs_raster_final"] = row["final_raster_cycles"] / row["final_tile_cycles"]
        row["hardware_gain_tiled"] = row["checkpoint_tile_cycles"] / row["final_tile_cycles"]
        row["final_tile_vs_checkpoint_raster"] = row["checkpoint_raster_cycles"] / row["final_tile_cycles"]
        row["final_aligned_tile_vs_checkpoint_raster"] = row["checkpoint_raster_cycles"] / row["final_aligned_tile_cycles"]
        results.append(row)
    assert len(results) == 8
    with (HERE / "hardware-order.csv").open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=results[0])
        writer.writeheader()
        writer.writerows(results)
    for metric in ("tile_vs_raster_checkpoint", "tile_vs_raster_final",
                   "hardware_gain_tiled", "final_tile_vs_checkpoint_raster",
                   "final_aligned_tile_vs_checkpoint_raster"):
        print(f"{metric}: {100 * (geometric_mean(r[metric] for r in results) - 1):+.4f}%")


if __name__ == "__main__":
    main()
