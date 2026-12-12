Whole-GPU validation at 400 MT/s

The frozen SimX implementation from ../early-lookahead.patch was built
separately with the camera-only host patch, RV32, BVH4, a 256 B RT cache,
and Ramulator at 400 MT/s. Every 32x24 image used the stock 50-degree field
of view, and all 12 policies were run on both ray orders for all four stock
meshes plus the development and held-out crossed screens. All 144 images
matched their CPU references byte-for-byte. All 24 stock-mesh off, fixed B1
and fixed B2 controls reproduced the previous slow-dram.csv exactly for
cycles, issued prefetches, demand reads and image hashes.

The original checkpoint allows one speculative request in flight. The new
B1 design preserves that budget and adds earlier hints, a 32-line speculative
return buffer, and forwarding to a demand from a matching in-flight
prefetch. Speedup is matched baseline cycles divided by new cycles.

B1: 1.11140x geometric-mean speedup vs checkpoint over 12 scene/order pairs;
four pairs reached 1.15x. On the raster cone the checkpoint took 261,033
cycles, off took 259,150, and the new design took 220,523. That represents
1.18370x vs checkpoint and 1.17516x vs off. The same-capacity generic-buffer
plus checkpoint control took 226,877 cycles, giving 1.02881x for the final
design over that control. Geometric-mean speedup vs this capacity-matched
control was 1.02276x across the 12 pairs.

B2: 1.11861x geometric mean vs the B1 checkpoint, with six pairs reaching
1.15x. Comparing the two-read design with the matched-budget B2 baseline
gave 1.11886x geometric mean. The equal-capacity B2 generic-buffer control
gave 1.02941x. For the held-out dispersed crossed screen, the B2 design was
1.17664x vs B1 checkpoint and 1.12972x vs the B2 generic-buffer control.

At 64x48, the four additional scene/order pairs (the cone and the held-out
screen) all matched the CPU exactly for every policy, giving 48 further
checked runs. The dispersed cone took 1,606,337 checkpoint cycles and
1,396,268 with B1 (1.15045x); the held-out raster screen took 2,265,969
and 1,965,885 (1.15265x). The raster cone gave 1.14014x at this resolution.
Across these four pairs B2 gave 1.15602x geometric mean vs checkpoint,
1.15575x vs the two-prefetch baseline and 1.05941x vs the equal-capacity
B2 generic-buffer control. This larger-image test covers only these two
selected meshes.

build_run.sh reconfigures a separate WSL/Linux build, then executes the
complete 32x24 experiment. Pass paths to the patched source and a dedicated
out-of-tree build directory. Set VORTEX_TOOLS and, if using a separate
dependency tree, THIRD_PARTY_DIR. highres.sh reuses this separate build to
run the cone and held-out screen at 64x48. Each results directory contains
per-policy runs.csv, matched comparisons.csv, and an archive of original
run logs. Per-row CPU image hashes distinguish exact far-field roundoff
from policy effects; performance claims use the entries with eligible=1.
