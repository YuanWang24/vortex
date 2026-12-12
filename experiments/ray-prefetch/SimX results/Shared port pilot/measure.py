"""Paired busy-port measurements with the published no-stream runs as controls."""
import csv
import os
from pathlib import Path
import re
import subprocess
import sys


def main():
    binary = Path(sys.argv[1])
    project = Path(sys.argv[2])
    with (project / "SimX results" / "rtu_sensitivity.csv").open() as f:
        controls = {(r["scene"], r["order"], r["policy"]): r for r in csv.DictReader(f)
                    if r["cache_bytes"] == "256" and r["line_interval"] == "16"
                    and r["pf_budget"] == "1" and
                    (r["policy"] == "fixed" or (r["policy"] == "gate" and r["occ_limit"] == "1"))}
    rows = []
    for scene, order in [("tiles", "raster"), ("layers", "raster"),
                         ("layers", "shuffled"), ("layers", "mixed-directions")]:
        # Release periods are cycles per new background miss, fixed per matched pair.
        # The separate 2048/8192 comparisons change duration under heavy offered load.
        for lines, period in [(0, 16), (4096, 64), (4096, 32), (4096, 16),
                              (2048, 8), (8192, 8)]:
            pairs = []
            for policy in ["fixed", "gate"]:
                env = dict(os.environ, VX_RTU_TTP="1", VX_RTU_TTP_BUDGET="1", VX_RTU_STATS="1")
                env.pop("VX_RTU_TTP_OCC_LIMIT", None)
                if policy == "gate":
                    env["VX_RTU_TTP_OCC_LIMIT"] = "1"
                run = subprocess.run([str(binary), scene, order, "256", "16", str(lines), str(period)],
                                     env=env, text=True, capture_output=True, check=True)
                v = {k: int(x) for k, x in re.findall(r"(\w+)=(\d+)", run.stdout + run.stderr)}
                assert v["checked"] == v["hits"] + v["misses"] == 256
                assert v["stream_returned"] == v["stream_sent"] == lines
                assert v["cycles"] == max(v["rt_done"], v["stream_done"])
                assert v["ttp_issued"] == v["obs_prefetches"]
                assert v["ttp_budget"] == 1 and v["ttp_occ_limit"] == int(policy == "gate")
                if lines == 0:
                    control = controls[scene, order, policy]
                    for key in ["cycles", "line_fills_requested", "ttp_issued", "hits", "misses"]:
                        assert int(control[key]) == v[key], (scene, order, policy, key)
                    assert v["rt_done"] == v["cycles"] and v["stream_done"] == 0
                else:
                    assert v["contested"] > 0
                row = dict(scene=scene, order=order, stream_lines=lines, release_period=period,
                           policy=policy, **{k: v[k] for k in ["cycles", "rt_done", "stream_done",
                           "stream_returned", "contested", "stream_queue_cycles", "checked",
                           "hits", "misses", "ttp_issued", "line_fills_requested"]})
                rows.append(row)
                pairs.append(row)
            assert pairs[0]["hits"] == pairs[1]["hits"]
            if scene == "tiles":
                assert all(pairs[0][key] == pairs[1][key] for key in pairs[0] if key != "policy")
    output = Path(__file__).with_name("shared_port_results.csv")
    with output.open("w", newline="") as f:
        w = csv.DictWriter(f, rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} checked runs saved to {output}", flush=True)
    for a, b in zip(rows[::2], rows[1::2]):
        print(a["scene"], a["order"], a["stream_lines"], a["release_period"],
              "both", a["cycles"], b["cycles"], "rt", a["rt_done"], b["rt_done"],
              "stream", a["stream_done"], b["stream_done"])


if __name__ == "__main__":
    main()
