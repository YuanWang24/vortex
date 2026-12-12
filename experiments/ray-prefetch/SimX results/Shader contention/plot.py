"""Plot all matched before-wait shader settings, with one point per scene/order."""
import csv
import math
from pathlib import Path
import sys

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.ticker import FuncFormatter


def main(root):
    groups = []
    for profile in ["800", "400"]:
        with (root / profile / "pairs.csv").open() as file:
            pairs = list(csv.DictReader(file))
        for reads in [4, 16, 64]:
            rows = [r for r in pairs if r["placement"] == "overlap" and int(r["reads_per_pixel"]) == reads]
            ratios = [int(r["gate_cycles"]) / int(r["fixed_cycles"]) for r in rows]
            groups.append((profile, reads, [100 * (r - 1) for r in ratios],
                           100 * (math.exp(sum(map(math.log, ratios)) / len(ratios)) - 1)))
    fig, ax = plt.subplots(figsize=(9.8, 5.25))
    fig.patch.set_facecolor("white")
    fig.subplots_adjust(left=.22, right=.96, bottom=.18, top=.80)
    fig.text(.045, .94, "Does the gate help while shader loads are running?", size=18, weight="bold", color="#20313C")
    fig.text(.045, .875, "Each dot is a scene and ray order. Diamonds show the geometric mean for that row.", size=11, color="#435363")
    colors = {"400": "#246B9A", "800": "#287771"}
    ax.axvline(0, lw=1, color="#455361", zorder=0)
    for index, (profile, reads, effects, mean) in enumerate(groups):
        y = len(groups) - index
        ax.scatter(effects, [y - .14 + .28 * j / max(1, len(effects) - 1) for j in range(len(effects))],
                   s=30, facecolors="white", edgecolors=colors[profile], linewidths=1.2, zorder=2)
        ax.scatter(mean, y, marker="D", s=52, c=colors[profile], edgecolors="white", linewidths=.7, zorder=3)
    ax.set_yticks(range(len(groups), 0, -1), [f"{p} MT/s   ·   {r} loads/ray" for p, r, *_ in groups])
    ax.set_ylim(.4, len(groups)+.6)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda x,pos: f"{x:g}%"))
    ax.set_xlabel("Change in whole-kernel cycles versus fixed budget     (negative = faster)", labelpad=10)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#E1E6EA", lw=.7)
    ax.tick_params(axis="both", length=0, pad=7, labelcolor="#344451")
    for sp in ax.spines.values(): sp.set_visible(False)
    fig.savefig(root / "shader-gate-effects.png", dpi=190)
    plt.close(fig)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
