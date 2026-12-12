"""Plot the fixed-configuration, original-camera validation comparisons."""
import csv
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
from matplotlib import pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FuncFormatter


def case_figure(root):
    with (root / "Lookahead/highres-fov25/runs.csv").open() as file:
        data = {r["policy"]: int(r["cycles"]) for r in csv.DictReader(file)
                if r["scene"] == "cone" and r["stride"] == "9" and r["cpu_exact"] == "1"}
    policies = ["checkpoint", "checkpoint-buf32", "fixed-generic32", "b1-buf32", "b1-buf32-gate"]
    names = ["Checkpoint", "Checkpoint + prefetch buffer", "Checkpoint + general read buffer",
             "Earlier hints + prefetch buffer", "Earlier hints + buffer + gate"]
    values = [data[p] for p in policies]
    fig, ax = plt.subplots(figsize=(10.4,5.7))
    fig.subplots_adjust(left=.355,right=.91,bottom=.20,top=.77)
    fig.text(.045,.935,"Earlier prefetches cut time on the close-up cone",color="#243846",fontsize=18,weight="bold")
    fig.text(.045,.865,"64 × 48 pixels · dispersed rays · one prefetch in flight · 800 MT/s · each added buffer holds 2 KiB",fontsize=10.7,color="#45606D")
    y = list(range(len(values)))[::-1]
    ax.barh(y, [v/1e6 for v in values], height=.52, color=["#94A4AA"]*3+["#136F7D","#39818A"])
    for yi,val in zip(y,values):
        ax.text(val/1e6+.035,yi,f"{val:,}",va="center",fontsize=10.6,color="#20343D")
    ax.set_yticks(y,names)
    ax.set_xlim(0,3.15)
    ax.set_xticks([0,1,2,3])
    ax.set_axisbelow(True)
    ax.grid(axis="x",color="#E4E8EB",lw=.7)
    ax.tick_params(axis="both",length=0,pad=6,labelsize=10.5)
    for side in ax.spines.values(): side.set_visible(False)
    ax.set_xlabel("Whole-kernel cycles (millions)    ·    lower is better",labelpad=10)
    fig.text(.045,.045,"All settings rendered the same 3,072 pixels and retired 419,200 instructions.",fontsize=10.5,color="#45606D")
    fig.savefig(root/"close-up-cone.png",dpi=190)
    plt.close(fig)


def main():
    root = Path(__file__).resolve().parent
    with (root / "Lookahead/validation-fov50/runs.csv").open() as file:
        rows = list(csv.DictReader(file))
    measures = {(r["scene"], int(r["stride"]), r["policy"]): int(r["cycles"]) for r in rows}
    assert all(r["cpu_exact"] in ("1", "True") for r in rows)
    scenes = [("cube", "Cube"), ("cone", "Cone"), ("cylinder", "Cylinder"),
              ("sphere", "Sphere"), ("crossed_screen_144", "Crossed screen · 144"),
              ("crossed_screen_160", "Crossed screen · 160"),
              ("panel_rack_144", "Panel rack · 144"), ("panel_rack_160", "Panel rack · 160")]
    fig, axes = plt.subplots(1, 2, figsize=(10, 5.8), sharey=True)
    fig.subplots_adjust(left=.212, right=.95, bottom=.20, top=.78, wspace=.14)
    fig.text(.035, .94, "When did early prefetching reach a 15% speedup?", weight="bold", color="#20343D", fontsize=18)
    fig.text(.035, .886, "Original 50° view at 32 × 24 pixels · 256 B RT cache · 800 MT/s · added 2 KiB prefetch buffer", fontsize=10.5, color="#45606D")
    for ax, budget in zip(axes, (1, 2)):
        baseline = "checkpoint" if budget == 1 else "fixed2"
        for idx, (scene, _) in enumerate(scenes):
            for stride, shape, color, dy in [(0, "o", "#17717B", .12), (9, "s", "#BA643F", -.12)]:
                base = measures[scene, stride, baseline]
                new = measures[scene, stride, f"b{budget}-buf32"]
                ax.scatter(100*(base/new-1), len(scenes)-idx+dy, c=color,
                           marker=shape, s=42, linewidth=0, zorder=3)
        ax.axvline(15, ls="--", lw=1.2, color="#5E6870")
        ax.axhline(4.5,color="#C7CFD1",lw=.8)
        ax.set_xlim(0, 18)
        ax.set_xticks([0,5,10,15])
        ax.xaxis.set_major_formatter(FuncFormatter(lambda x,_: f"{x:g}%"))
        ax.set_ylim(.5,8.5)
        ax.set_title(f"{budget} prefetch in flight" if budget == 1 else "2 prefetches in flight", fontsize=12, pad=10)
        ax.grid(axis="x",color="#E3E7E8",lw=.7)
        ax.tick_params(axis="both",length=0,pad=5)
        for spine in ax.spines.values(): spine.set_visible(False)
    axes[0].set_yticks(range(8,0,-1),[n for _,n in scenes])
    fig.text(.55,.112,"Throughput increase versus the original prefetcher at the same in-flight budget",
             fontsize=10.5,ha="center")
    fig.legend(handles=[Line2D([0],[0],marker="o",color="#17717B",ls="",label="Raster order"),
                        Line2D([0],[0],marker="s",color="#BA643F",ls="",label="Dispersed order"),
                        Line2D([0],[0],ls="--",color="#5E6870",label="15% target")],
               loc="lower center",bbox_to_anchor=(.55,.008),ncol=3,frameon=False,fontsize=10)
    fig.savefig(root/"early-prefetch-speedup.png",dpi=200)
    plt.close(fig)
    case_figure(root)


if __name__ == "__main__":
    main()
