"""Audit the full RTL software factorial against raw counters and CPU images."""

import csv
from itertools import product
from pathlib import Path
import re
from statistics import geometric_mean


HERE = Path(__file__).resolve().parent
ORDERS = ("raster", "tile", "dispersed")
LAYOUTS = ("packed", "top2", "aligned")


def save(name, rows):
    with (HERE / name).open("w", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)


def main():
    with (HERE.parent / "RTL results/Whole GPU/history/standard.csv").open(newline="") as file:
        archive = {(r["scene"], r["stride"]): r for r in csv.DictReader(file)}
    with (HERE.parent / "RTL results/Whole GPU/checkpoint/standard.csv").open(newline="") as file:
        checkpoint = {(r["scene"], r["stride"]): r for r in csv.DictReader(file)}
    scenes = sorted({s for s, _ in archive})
    assert len(scenes) == 8
    data = {}
    for directory, expected in (("standard", 56), ("dispersed", 16)):
        with (HERE / directory / "runs.csv").open(newline="") as file:
            rows = list(csv.DictReader(file))
        assert len(rows) == expected, directory
        for r in rows:
            scene, layout, order = r["scene"], r["layout"], r["order"]
            key = (scene, layout, order)
            assert key not in data, key
            assert (r["width"], r["height"], r["fov"]) == ("32", "24", "50")
            log = HERE / directory / "logs" / f"{scene}-32x24-f50-{layout}-{order}.log"
            raw = log.read_text()
            assert "PASSED!" in raw and "maxdiff=0 mismatched=0/768" in raw, log
            assert r["cpu_sha256"] == r["image_sha256"] == archive[scene, "0"]["frame_sha256"], log
            assert re.findall(r"PERF: instrs=(\d+), cycles=(\d+)", raw) == [(r["instructions"], r["cycles"])], log
            stats = re.search(r"rtu: rays=(\d+), hits=(\d+).*?box_tests=(\d+).*?tri_tests=(\d+).*?rtcache: reqs=(\d+).*?miss=(\d+)", raw)
            assert stats and stats.groups()[:2] == ("768", r["hits"]), log
            assert stats.groups()[-2:] == (r["rt_requests"], r["rt_misses"]), log
            r.update(boxes=stats[3], triangles=stats[4], log=f"{directory}/logs/{log.name}")
            if layout == "packed" and order in ("raster", "dispersed"):
                prior = archive[scene, "9" if order == "dispersed" else "0"]
                assert all(r[k] == prior[k] for k in ("cycles", "instructions", "kernel_sha256")), log
            data[key] = r

    assert set(data) == set(product(scenes, LAYOUTS, ORDERS))
    for (scene, layout, order), r in data.items():
        packed = data[scene, "packed", order]
        raster = data[scene, "packed", "raster"]
        assert all(r[k] == raster[k] for k in ("rays", "hits", "boxes", "triangles", "scene_nodes"))
        assert r["instructions"] == packed["instructions"] and r["kernel_sha256"] == packed["kernel_sha256"]
        r["vs_packed_same_order"] = int(packed["cycles"]) / int(r["cycles"])
        r["vs_packed_raster"] = int(raster["cycles"]) / int(r["cycles"])
        r["size_vs_packed"] = int(r["scene_bytes"]) / int(raster["scene_bytes"])
        r["checkpoint_same_order_cycles"] = ""
        r["vs_checkpoint_same_order"] = ""
        if order in ("raster", "dispersed"):
            prior = checkpoint[scene, "9" if order == "dispersed" else "0"]
            assert r["image_sha256"] == prior["frame_sha256"] and r["instructions"] == prior["instructions"]
            r["checkpoint_same_order_cycles"] = int(prior["cycles"])
            r["vs_checkpoint_same_order"] = int(prior["cycles"]) / int(r["cycles"])
    save("layout-order-runs.csv", [data[k] for k in sorted(data)])

    summary = []
    for layout, order in product(LAYOUTS, ORDERS):
        rows = [data[s, layout, order] for s in scenes]
        summary.append(dict(layout=layout, order=order, scenes=len(rows),
                            vs_packed_same_order=geometric_mean(r["vs_packed_same_order"] for r in rows),
                            vs_packed_raster=geometric_mean(r["vs_packed_raster"] for r in rows),
                            size_vs_packed=geometric_mean(r["size_vs_packed"] for r in rows),
                            faster_vs_packed_raster=sum(r["vs_packed_raster"] > 1 for r in rows),
                            pooled_cache_reads=sum(int(r["rt_requests"]) for r in rows),
                            pooled_cache_misses=sum(int(r["rt_misses"]) for r in rows)))
    save("layout-order-grid.csv", summary)
    for r in summary:
        print(f'{r["layout"]:7s} {r["order"]:10s} '
              f'{(r["vs_packed_raster"]-1)*100:+7.2f}% vs packed raster, '
              f'{(r["vs_packed_same_order"]-1)*100:+7.2f}% vs packed in this order')
    aligned = [r for r in data.values() if r["layout"] == "aligned" and r["order"] in ("raster", "dispersed")]
    mean_joint = geometric_mean(r["vs_checkpoint_same_order"] for r in aligned)
    print(f'Final aligned vs checkpoint packed with both original ray orders preserved: {(mean_joint-1)*100:+.4f}%')


if __name__ == "__main__":
    main()
