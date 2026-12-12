"""Draw the matched full-application results for B=1 and T=1."""
import argparse
import csv
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, Normalize
import numpy as np


def make_figure(folder, output):
    profiles = ["default", "slow-dram", "large-cache", "large-cache-slow-dram"]
    keys = [(name, stride) for name in ("cube", "cone", "cylinder", "sphere")
            for stride in ("0", "9")]
    values = {key: np.zeros((len(keys), len(profiles))) for key in ("cycles", "pf_issued")}
    for col, profile in enumerate(profiles):
        with (folder / f"{profile}.csv").open() as f:
            rows = {(r["scene"], r["row_stride"], r["policy"]): r for r in csv.DictReader(f)}
        for row, (scene, stride) in enumerate(keys):
            base, gate = [rows[scene, stride, p] for p in ("fixed1", "gate1")]
            for metric, cells in values.items():
                cells[row, col] = 100 * (int(gate[metric]) / int(base[metric]) - 1)

    fig, axes = plt.subplots(1, 2, figsize=(11.5, 6.7))
    fig.subplots_adjust(left=.16, right=.98, bottom=.14, top=.78, wspace=.09)
    fig.text(.038, .94, "How much does the occupancy gate change?", fontsize=21, weight="bold")
    fig.text(.039, .885, "Both allow one outstanding prefetch. The gate issues only when the RT request table is empty.",
             fontsize=12, color="#374859")
    colors = [
        LinearSegmentedColormap.from_list("cycles", ["#46989a", "#f8fafb", "#db895f"]),
        LinearSegmentedColormap.from_list("requests", ["#458dba", "#f8fafb"]),
    ]
    for i, (metric, cells) in enumerate(values.items()):
        ax = axes[i]
        norm = Normalize(-1, 1) if metric == "cycles" else Normalize(-25, 0)
        ax.imshow(cells, cmap=colors[i], norm=norm, aspect="auto")
        ax.set_title(("Change in kernel cycles", "Change in issued prefetches")[i],
                     fontsize=14, fontweight="bold", loc="left", pad=11)
        ax.set_xticks(range(4), ["256 B\n800 MT/s", "256 B\n400 MT/s",
                                 "4 KiB\n800 MT/s", "4 KiB\n400 MT/s"], fontsize=9)
        ax.set_yticks(range(8), [s.capitalize() + ("   raster" if k == "0" else "   dispersed")
                                 for s, k in keys] if i == 0 else [""] * 8, fontsize=10)
        for row in range(8):
            for col in range(4):
                v = cells[row, col]
                label = "0" if v == 0 else (f"{v:+.3f}%" if i == 0 else f"{v:+.1f}%")
                ax.text(col, row, label, ha="center", va="center", fontsize=9.3, color="#102536")
        ax.set_xticks(np.arange(-.5, 4, 1), minor=True)
        ax.set_yticks(np.arange(-.5, 8, 1), minor=True)
        ax.grid(which="minor", color="white", linewidth=1.4)
        ax.tick_params(which="both", length=0)
        for spine in ax.spines.values():
            spine.set_visible(False)
    fig.text(.038, .038, "Negative values mean fewer cycles or requests. Each cell compares the same 768 primary rays.",
             fontsize=10, color="#374859")
    fig.savefig(output, dpi=180, facecolor="white")
    plt.close(fig)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("results", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    make_figure(args.results, args.output)
