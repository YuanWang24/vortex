"""Rerun the original 256-ray RTU study with a variable backing-store latency."""
import csv
import os
from concurrent.futures import ThreadPoolExecutor
from itertools import product
from pathlib import Path
import re
import subprocess
import tempfile
from zipfile import ZipFile, ZIP_DEFLATED


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Could not uniquely locate {old!r} in the original harness")
    return text.replace(old, new)


def build_binary(repo, work):
    original = repo / "miscs/rtu_admission"
    bench = replace((original / "bench.cpp").read_text(), "constexpr uint64_t kResponseLatency = 80;", "")
    bench = replace(bench, 'argc != 5', 'argc != 6')
    bench = replace(bench, 'CACHE_BYTES LINE_INTERVAL', 'CACHE_BYTES LINE_INTERVAL RESPONSE_LATENCY')
    bench = replace(bench, '  const auto tris =', '  const uint64_t kResponseLatency = std::stoull(argv[5]);\n  const auto tris =')
    (work / "bench.cpp").write_text(bench)
    script = replace((original / "build.sh").read_text(), 'here=$(cd "$(dirname "$0")" && pwd)', 'here=$1')
    script = replace(script, 'root=$(cd "$here/../.." && pwd)', 'root=$2')
    script = replace(script, 'build=${1:?"usage: bash build.sh BUILD_DIR"}', 'build=$1')
    (work / "build.sh").write_text(script)
    subprocess.run(["bash", str(work / "build.sh"), str(work), str(repo)], check=True)
    return work / "rtu_admission"


def measure(binary, case):
    scene, order, interval, latency, policy = case
    budget = 2 if policy == "fixed2" else 1
    env = dict(os.environ, VX_RTU_TTP=str(int(policy != "off")), VX_RTU_STATS="1",
               VX_RTU_TTP_BUDGET=str(budget))
    env.pop("VX_RTU_TTP_OCC_LIMIT", None)
    if policy == "gate1":
        env["VX_RTU_TTP_OCC_LIMIT"] = "1"
    cmd = [str(binary), scene, order, "256", str(interval), str(latency)]
    run = subprocess.run(cmd, env=env, check=True, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    stats = {k: int(v) for k, v in re.findall(r"(\w+)=(\d+)", run.stdout)}
    assert stats["checked"] == stats["hits"] + stats["misses"] == 256
    assert stats["ttp_issued"] == stats["ttp_completed"] if policy != "off" else not stats["obs_prefetches"]
    row = dict(scene=scene, order=order, line_interval=interval, response_latency=latency, policy=policy)
    for k in ["cycles", "checked", "hits", "misses", "line_fills_requested", "obs_prefetches", "timely_reused", "late"]:
        row[k] = stats[k]
    return row, run.stdout


def main():
    out = Path(__file__).resolve().parent
    project = out.parents[2]
    cases = list(product(["tiles", "layers"], ["raster", "shuffled", "mixed-directions"],
                         [1, 16], [80, 160, 320], ["off", "fixed1", "fixed2", "gate1"]))
    with (project / "SimX results/rtu_sensitivity.csv").open() as f:
        original = {(r["scene"], r["order"], int(r["line_interval"]), r["policy"], r["pf_budget"], r["occ_limit"]): r
                    for r in csv.DictReader(f) if r["cache_bytes"] == "256"}
    policies = {"off": ("off", "0", ""), "fixed1": ("fixed", "1", ""),
                "fixed2": ("fixed", "2", ""), "gate1": ("gate", "1", "1")}
    with tempfile.TemporaryDirectory(prefix="component-latency-") as temp:
        binary = build_binary(project / "vortex", Path(temp))
        with ThreadPoolExecutor(max_workers=3) as pool:
            outputs = list(pool.map(lambda case: measure(binary, case), cases))
    for row, _ in outputs:
        if row["response_latency"] == 80:
            key = (row["scene"], row["order"], row["line_interval"], *policies[row["policy"]])
            ref = original[key]
            for k in ["cycles", "checked", "hits", "misses", "obs_prefetches", "line_fills_requested"]:
                assert row[k] == int(ref[k]), (key, k, row[k], ref[k])
    with (out / "runs.csv").open("w", newline="") as f, ZipFile(out / "logs.zip", "w", ZIP_DEFLATED) as z:
        writer = csv.DictWriter(f, outputs[0][0].keys()); writer.writeheader()
        for (row, log), case in zip(outputs, cases):
            writer.writerow(row)
            z.writestr("-".join(map(str, case)) + ".log", log)
    print(f"{len(outputs)} checked component simulations")


if __name__ == "__main__":
    main()
