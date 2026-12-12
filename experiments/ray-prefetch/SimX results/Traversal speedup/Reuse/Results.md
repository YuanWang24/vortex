# Reuse of scene lines across rays

The best whole-kernel result with the 12-entry buffer and the checkpoint B=1 prefetcher was **1.0702×** the original no-prefetch speed, on the raster cube. Across the four stock meshes and two launch orders, the geometric-mean speedup was **1.0365× versus no prefetch**, **1.0298× versus checkpoint B=1**, and **1.0096× versus the same reuse hardware with prefetch disabled**. None of the twelve workload/order combinations reached 1.15×.

The prototype stores twelve 64-byte scene lines next to the RTU and uses FIFO replacement. It can join a ray to an already outstanding read of the same line, including an outstanding prefetch. The model registers the selected demand for one clock before checking tags and processes at most one selected demand per clock. An external response can update at most four waiting contexts, the number of RT contexts in the tested configuration. Only data returned by a completed memory read can be forwarded. The model clears its local data on each kernel reset. The acceleration structure is read-only for the entire dispatch; scenes modified during a dispatch would require explicit invalidation or coherence. These are SimX measurements.

The baseline has a 256 B RT cache. Adding 768 B of local line storage therefore increases the available data capacity. A control used a conventional 1 KiB RT cache and the same unmodified B=1 prefetcher, holding total data bytes equal. This control completed faster than the split buffer plus prefetcher in all twelve comparisons. On the stock workloads the split design's geometric-mean speedup over that control was **0.9920×**. Data bytes are matched; associative comparators, ports and metadata have different costs.

### Attribution on the stock meshes

| Policy with 256 B RT cache | Geometric-mean speedup over no prefetch |
| --- | ---: |
| Checkpoint B=1 | 1.0065× |
| Merge outstanding reads only, no added data storage or prefetch | 0.9932× |
| 12-line buffer and merge, prefetch off | 1.0267× |
| 12-line buffer and merge restricted to speculative reads, B=1 | 1.0313× |
| 12-line buffer and merge for all reads, B=1 | 1.0365× |

The crossed-screen meshes were run with the same frozen parameters. The full buffer and B=1 achieved 1.0220× to 1.0529× over off on the 144-triangle development mesh and 1.0194× to 1.0345× on the 160-triangle held-out mesh.

### Reproduce

Apply [reuse.patch](reuse.patch) to an isolated copy of the final project checkout. Use the stock raycast application, 32×24 pixels, 50° camera field of view, RTU enabled, BVH width four, Ramulator HBM2 at 800 MT/s, and the normal profiler. Build once at 256 B RT cache and again at 1,024 B. From a configured RV32 build tree, use `make -j6 -C tests/raytracing/rt_raycast 'CONFIGS=-DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_RTU_BVH_WIDTH=4 -DVX_CFG_RTCACHE_SIZE=256 -DVX_CFG_PLATFORM_MEMORY_DATA_RATE=800 -DPERF_ENABLE' runtime-simx all`. Substitute 1024 in the second build. Both builds need the regular kernel library and runtime stub.

    python3 run.py /path/to/vortex /path/to/build256 results-256
    python3 run.py /path/to/vortex /path/to/build1024 results-1024 --policies off fixed gate

All 144 complete SimX runs produced the exact CPU framebuffer; instructions matched across each policy comparison. On the 256 B build, the original off, fixed and gated comparisons reproduced all 24 archived stock kernel-cycle counts exactly. Per-run checksums, demand traffic, prefetch counts, joins and hits are in the [256 B results](cache256/runs.csv) and [capacity control](cache1024/runs.csv), with compressed logs beside each table.
