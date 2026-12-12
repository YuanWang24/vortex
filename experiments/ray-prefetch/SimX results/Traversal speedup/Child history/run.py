"""Compare child-history ordering with the frozen early-hint B1/32 design."""
import argparse
from concurrent.futures import ProcessPoolExecutor
import csv
import importlib.util
from pathlib import Path
import os
import re
from types import SimpleNamespace
from zipfile import ZipFile, ZIP_DEFLATED


HERE = Path(__file__).resolve().parent
spec = importlib.util.spec_from_file_location("early_bench", HERE.parent / "Lookahead/run.py")
early_bench = importlib.util.module_from_spec(spec)
spec.loader.exec_module(early_bench)

STANDARD = ["cube", "cone", "cylinder", "sphere", "crossed_screen_144", "panel_rack_144"]
PROFILES = {
    "standard-development": (32, 24, 50, STANDARD, "validation-fov50"),
    "cone-64": (64, 48, 25, ["cone"], "highres-fov25"),
    "standard-heldout": (32, 24, 50, ["crossed_screen_160", "panel_rack_160"], "validation-fov50"),
    "cone-96": (96, 72, 25, ["cone"], "final-check-96"),
}
MODES = {"baseline": None, "delay": "delay", "history": "rank"}


def one(job):
    config, scene, stride, policy = job
    mode = MODES[policy]
    os.environ.pop("VX_RTU_CHILD_HISTORY", None)
    if mode:
        os.environ["VX_RTU_CHILD_HISTORY"] = mode
    early_mode = "b1-buf32-gate" if config.gate else "b1-buf32"
    row, log = early_bench.measure(config, (scene, stride, early_mode))
    row["policy"] = policy
    if row["cpu_exact"] != 1:
        raise ValueError(f"{scene} stride {stride}: CPU image mismatch")
    extra = {k: int(v) for k, v in re.findall(r"\b(ch_\w+)=(\d+)", log)}
    assert extra["ch_mode"] == ["baseline","delay","history"].index(policy)
    assert extra["ch_correct"] <= extra["ch_evaluated"] <= extra["ch_hits"] <= extra["ch_reads"]
    if mode:
        assert extra["ch_reads"] > 0 and extra["ch_writes"] > 0
    else:
        assert not any(extra.values())
    row.update(extra)
    return row, log


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("repo", type=Path)
    p.add_argument("build", type=Path)
    p.add_argument("--profiles", choices=PROFILES, nargs="+", default=list(PROFILES))
    p.add_argument("--out", type=Path, default=HERE)
    p.add_argument("--jobs", type=int, default=5)
    p.add_argument("--gate", action="store_true", help="Use the original T=1 gate in both policies.")
    args = p.parse_args()
    for profile in args.profiles:
        width, height, fov, scenes, reference = PROFILES[profile]
        cfg = SimpleNamespace(repo=args.repo.resolve(), build=args.build.resolve(),
                              scenes_dir=HERE.parent / "Scenes", width=width, height=height,
                              fov=fov, gate=args.gate, record_reference_differences=False)
        early_mode = "b1-buf32-gate" if args.gate else "b1-buf32"
        with (HERE.parent / "Lookahead" / reference / "runs.csv").open() as f:
            archive = {(r["scene"],r["stride"]):r for r in csv.DictReader(f) if r["policy"]==early_mode}
        modes = ["baseline","history"] if args.gate else MODES
        jobs = [(cfg, scene, stride, policy) for scene in scenes for stride in (0,9) for policy in modes]
        rows = []
        output = (args.out/"Gate" if args.gate else args.out)/profile
        output.mkdir(exist_ok=True,parents=True)
        with ProcessPoolExecutor(args.jobs) as pool, ZipFile(output/"logs.zip","w",ZIP_DEFLATED) as logs:
            for row, log in pool.map(one,jobs):
                scene, stride, policy = row["scene"], row["stride"], row["policy"]
                saved = archive[scene,str(stride)]
                for key in ("instrs","image_sha256","reference_sha256","rays_hit","rays_miss"):
                    assert str(row[key]) == saved[key], (scene,stride,policy,key)
                if policy == "baseline":
                    for key in ("cycles","ttp_issued","mem_reads","pf_buffer_hits","pf_flight_joins","busy_ticks"):
                        assert str(row[key]) == saved[key], (scene,stride,key)
                logs.writestr(f"{scene}-stride{stride}-{policy}.log",log)
                rows.append(row)
        with (output/"runs.csv").open("w",newline="") as f:
            writer=csv.DictWriter(f,list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
        print(f"{profile}: {len(rows)} matched, CPU-verified simulations", flush=True)


if __name__=="__main__":
    main()
