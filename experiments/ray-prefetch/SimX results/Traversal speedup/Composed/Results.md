# Earlier ray-traversal prefetches with cache-line-aligned BVH nodes

The stock raster cylinder at 32×24 finished in **214,484 simulated GPU kernel cycles**, compared with **250,536** for the original packed layout and no prefetching, and **249,514** for the team checkpoint. That gives **1.1681×** and **1.1633×** speedup, respectively. The speedup ratio divides comparator cycles by optimized cycles. Elapsed cycles fell 14.39% and 14.04%, respectively. This result includes three changes together: node alignment, earlier hints, and a 32-line prefetch return buffer. This secondary configuration also permits two outstanding prefetches.

| Raster cylinder configuration, 32×24 | Kernel cycles |
| --- | ---: |
| Packed, no prefetch | 250,536 |
| Packed, checkpoint B1 | 249,514 |
| Packed, checkpoint-style B2 | 249,893 |
| Aligned, checkpoint-style B2 | 235,699 |
| Packed, early hints + B2 + 32-line prefetch buffer | 226,574 |
| Aligned, checkpoint-style B2 + 32-line prefetch-only buffer | 224,967 |
| Aligned, checkpoint-style B2 + 32-line buffer holding demand and prefetch fills | 223,160 |
| Aligned, early hints + B2 + 32-line prefetch buffer | **214,484** |

With the layout, prefetch storage and budget held fixed, advancing the hints produced a **1.0489×** speedup on the raster cylinder. Against the same-capacity buffer also permitted to retain demand fills, the result was **1.0405×**. The 2 KiB buffer is additional to the unchanged 256 B RT L1. Alignment pads the beginning of each BVH record to a 64-byte boundary and grows the cylinder scene from 12,144 to 13,176 bytes. It does not change geometry, image resolution, camera, ray directions, or shader instructions.

### Transfer across settings

| Setting | B1 + 32 lines, speedup vs packed/off | B2 + 32 lines, speedup vs packed/off |
| --- | ---: | ---: |
| Stock 32×24 cylinder, raster | 1.1468× | 1.1681× |
| Stock 32×24 cylinder, dispersed | 1.1505× | 1.1557× |
| Stock 32×24, geometric mean over 4 meshes × 2 orders | 1.0892× | 1.0924× |
| Crossed screens 32×24, geometric mean over 2 meshes × 2 orders | 1.0842× | 1.1034× |
| Follow-up 64×48 cylinder, raster | 1.1452× | 1.1399× |
| Follow-up 64×48 cylinder, dispersed | 1.1334× | 1.1424× |

The equal-budget B1 configuration on the 32×24 dispersed cylinder achieved 1.1235× over the team's checkpoint. B2 achieved 1.0854× over the checkpoint across all eight stock 32×24 settings. Its geometric mean over aligned checkpoint hints with the same B2 and 32-line prefetch-only storage was 1.0217× across that suite. On the crossed screens, mandatory alignment made the early-prefetch design slower than the same design using a packed hierarchy. A single fixed layout and admission policy did not dominate.

### Scope and reproduction

The main runs used stock activity at a 50° camera field of view and HBM2 800 MT/s, with no extra shader loop. We used the early-hint design's previously selected B1/32-entry working point and B2/32-entry sensitivity. The 64×48 cylinder cases are a follow-up on the strongest original-mesh result. All 420 runs matched their CPU reference framebuffers exactly. Every scene/order/resolution had identical shader instruction count, hit count, and image SHA-256 across layouts and policies. These are whole-application SimX results; the composed design has not been evaluated in RTL.

In a separate checkout of the final Vortex project apply the [early prefetch patch](../Lookahead/early-lookahead.patch) and the host-only alignment hunk from the [layout patch](../Stack%20and%20layout/stack-layout.patch). Use `git apply --include='tests/raytracing/rt_raycast/main.cpp' "/path/to/stack-layout.patch"` for the latter. The experiment uses the original walker pruning behavior. Build the RV32 raycast and runtime with RT and performance counters enabled, BVH4, 256 B RT cache, and 800 MT/s. The runner also supports the alignment-capable host and early-hint simulator in separate build trees, as used here. The installed Vortex stub loads the selected simulator from the supplied runtime directory.

    python3 run.py "$repo" "$build/tests/raytracing/rt_raycast" "$build/sw/runtime" results-b1 --budget 1 --entries 32
    python3 run.py "$repo" "$build/tests/raytracing/rt_raycast" "$build/sw/runtime" results-b2 --budget 2 --entries 32

Repeat either run with `--scenes cylinder --width 64 --height 48` for the follow-up. Every output directory includes per-run metrics and complete logs. [B1 matrix](B1/runs.csv) · [B2 matrix](B2/runs.csv) · [64×48 B1](cylinder-64x48/runs.csv) · [64×48 B2](cylinder-B2-64x48/runs.csv)
