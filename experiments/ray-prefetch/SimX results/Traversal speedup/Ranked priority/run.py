"""Exercise two prefetch queue policies with matching RT and GPU timing parameters."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import csv
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import re
from types import SimpleNamespace
from zipfile import ZIP_DEFLATED, ZipFile

STUDY = Path(__file__).resolve().parent
SPEC = spec_from_file_location("early_experiment", STUDY.parent / "Lookahead/run.py")
early = module_from_spec(SPEC)
SPEC.loader.exec_module(early)
SCENES = ("cube", "cone", "cylinder", "sphere", "crossed_screen_144",
          "panel_rack_144", "crossed_screen_160", "panel_rack_160")
SETTINGS = {
    "standard": (32, 24, 50, SCENES),
    "closeup64": (64, 48, 25, ("cone", "crossed_screen_160")),
    "closeup96": (96, 72, 25, ("cone",)),
}
ARCHIVE = {"standard": "validation-fov50", "closeup64": "highres-fov25", "closeup96": "final-check-96"}


def experiment(options, name):
    width, height, fov, scenes = SETTINGS[name]
    args = SimpleNamespace(width=width, height=height, fov=fov, repo=options.repo.resolve(),
                           build=options.build.resolve(), scenes_dir=STUDY.parent / "Scenes",
                           record_reference_differences=False)
    cases = [(scene, stride, "b1-buf32") for scene in scenes for stride in (0, 9)]
    destination = options.output / name
    destination.mkdir(parents=True, exist_ok=True)
    rows = []
    baselines = {}
    with (STUDY.parent / "Lookahead" / ARCHIVE[name] / "runs.csv").open(newline="") as stream:
        archived = {(row["scene"], int(row["stride"])): row for row in csv.DictReader(stream)
                    if row["policy"] == "b1-buf32"}
    with ZipFile(destination / "logs.zip", "w", ZIP_DEFLATED) as logs:
        for policy in ("b1-buf32", "ranked-first"):
            os.environ["VX_RTU_RANKED_FIRST"] = "1" if policy == "ranked-first" else "0"
            with ThreadPoolExecutor(options.jobs) as pool:
                for row, log in pool.map(lambda case: early.measure(args, case), cases):
                    row["policy"] = policy
                    for field in ("ranked_added", "ranked_promoted", "ranked_displaced"):
                        row[field] = int(re.search(rf"\b{field}=(\d+)", log)[1])
                    key = (row["scene"], row["stride"])
                    if policy == "b1-buf32":
                        assert row["ranked_added"] == row["ranked_promoted"] == 0
                        for field, value in archived[key].items():
                            assert str(row[field]) == value, (key, field, row[field], value)
                        baselines[key] = row
                    for field in ("instrs", "image_sha256", "reference_sha256",
                                  "rays", "rays_hit", "rays_miss"):
                        assert row[field] == baselines[key][field], (key, field)
                    logs.writestr(f"{key[0]}-{key[1]}-{policy}.log", log)
                    rows.append(row)
    with (destination / "runs.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    print(f"{name}: {len(rows)} records, exact CPU images, identical instructions", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "build", "output"):
        parser.add_argument(name, type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--settings", choices=SETTINGS, nargs="+", default=list(SETTINGS))
    options = parser.parse_args()
    for group in options.settings:
        experiment(options, group)


if __name__ == "__main__":
    main()
