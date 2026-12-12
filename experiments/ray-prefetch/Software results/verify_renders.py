from collections import Counter
import csv
from pathlib import Path
import re

data = Path(__file__).resolve().parent
counts, work = Counter(), {}
for file in data.rglob("runs.csv"):
    for r in csv.DictReader(file.open(newline="")):
        scene, width, height, fov = (r[k] for k in ("scene", "width", "height", "fov"))
        name = f"{scene}-{width}x{height}-f{fov}-{r['layout']}-{r['order']}.log"
        raw = (file.parent / "logs" / name).read_text()
        assert "PASSED!" in raw and r["cpu_exact"] == "1" and r["maxdiff"] == "0"
        assert r["image_sha256"] == r["cpu_sha256"]
        assert re.findall(r"PERF: instrs=(\d+), cycles=(\d+)", raw) == [(r["instructions"], r["cycles"])]
        assert f"maxdiff=0 mismatched=0/{int(width)*int(height)} " in raw
        geom = re.search(r"rtu: rays=(\d+), hits=(\d+).*?box_tests=(\d+).*?tri_tests=(\d+)",raw).groups()
        assert int(geom[0]) == int(width)*int(height) and geom[1] == r["hits"]
        key = (scene,width,height,fov)
        identity = (r["image_sha256"], geom)
        assert work.setdefault(key,identity) == identity
        counts[file.parent.relative_to(data).as_posix()] += 1
expected = {"checkpoint":16, "standard":56, "dispersed":16, "static":16, "close":12,
            "edges/1x1":3, "edges/7x5":3, "edges/31x23":3}
assert counts == expected, counts
print(f"{sum(counts.values())} RTL software renders passed; raw counters, CPU frame hashes and geometry agree.")
print(dict(counts))
