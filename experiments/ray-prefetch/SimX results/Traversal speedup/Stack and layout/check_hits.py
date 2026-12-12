"""Exercise the stock independent per-ray closest-hit oracle with stack checks enabled."""
import csv
import os
from pathlib import Path
import re
import subprocess
import sys
from zipfile import ZipFile, ZIP_DEFLATED

exe, out = map(Path, sys.argv[1:])
out.mkdir(parents=True, exist_ok=True)
rows = []
with ZipFile(out / "logs.zip", "w", ZIP_DEFLATED) as archive:
    for scene in ("tiles", "layers"):
        for order in ("raster", "shuffled", "mixed-directions"):
            for interval in (1, 16):
                for mode in ("off", "filter", "prune"):
                    for enabled in (0, 1):
                        env = dict(os.environ, VX_RTU_TTP=str(enabled), VX_RTU_TTP_BUDGET="1",
                                   VX_RTU_STACK_BOUNDS=mode, VX_RTU_STATS="1")
                        env.pop("VX_RTU_TTP_OCC_LIMIT", None)
                        cmd = [str(exe), scene, order, "256", str(interval)]
                        log = subprocess.check_output(cmd, env=env, text=True, stderr=subprocess.STDOUT)
                        c = dict(re.findall(r"\b(\w+)=(\d+)", log))
                        assert int(c["checked"]) == int(c["hits"]) + int(c["misses"]) == 256
                        archive.writestr(f"{scene}-{order}-{interval}-{mode}-{enabled}.log", log)
                        rows.append(dict(scene=scene, order=order, interval=interval, bounds=mode,
                                         prefetch=enabled, **{k:c[k] for k in ("checked","hits","misses","cycles","pop_skips")}))
with (out / "checks.csv").open("w", newline="") as f:
    writer = csv.DictWriter(f,list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
print(f"{len(rows)*256} closest-hit checks passed")
