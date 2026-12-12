"""Run matched RTU + RT-cache measurements and retain the counters for each run."""
import argparse
import csv
import itertools
import os
from pathlib import Path
import re
import subprocess


def run(executable, output):
    settings = itertools.product(
        ("tiles", "layers"), ("raster", "shuffled", "mixed-directions"), (256, 4096), (1, 16)
    )
    policies = [("off", 0, None)]
    for budget in (1, 2):
        policies.append(("fixed", budget, None))
        policies.extend(("gate", budget, limit) for limit in (1, 2, 4))
    rows = []
    for scene, order, cache, interval in settings:
        for policy, budget, limit in policies:
            env = dict(os.environ, VX_RTU_STATS="1", VX_RTU_TTP=str(int(policy != "off")),
                       VX_RTU_TTP_BUDGET=str(budget or 1))
            env.pop("VX_RTU_TTP_OCC_LIMIT", None)
            if limit is not None:
                env["VX_RTU_TTP_OCC_LIMIT"] = str(limit)
            result = subprocess.run([executable, scene, order, str(cache), str(interval)],
                                    env=env, text=True, capture_output=True)
            if result.returncode:
                raise RuntimeError(f"{scene}/{order}/{cache}/{interval}/{policy}/{budget}/{limit}: {result.stderr[-1500:]}")
            counters = {key: int(value) for key, value in re.findall(r"(\w+)=(\d+)", result.stdout + result.stderr)}
            assert counters["checked"] == counters["hits"] + counters["misses"] == 256
            assert counters["hits"] == counters["rays_hit"] and counters["misses"] == counters["rays_miss"]
            assert counters["obs_prefetches"] == counters.get("ttp_issued", 0)
            if policy != "off":
                assert counters["ttp_budget"] == budget and counters["ttp_occ_limit"] == (limit or 0)
            assert counters["wait_ticks"] == counters["ctx_bound_ticks"] - counters["ctx_active_ticks"]
            row = dict(scene=scene, order=order, cache_bytes=cache, line_interval=interval,
                       policy=policy, pf_budget=budget, occ_limit=limit, **counters)
            rows.append(row)
    fields = dict.fromkeys(k for row in rows for k in row)
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fields, restval=0)
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {len(rows)} oracle-checked configurations to {output}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("executable", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    run(args.executable.resolve(), args.output)
