# Should a tested child move ahead of an older prefetch guess?

Giving already-tested child candidates priority had little effect on whole-kernel throughput. Across the eight scenes and two ray orders at the standard view, the geometric-mean change was **+0.0053%**. The largest change in any of the 22 paired settings was **+0.090%** on the 96 × 72 close-up cone in dispersed order.

| Scene and ray order | Early B1 FIFO, cycles | Tested-child priority, cycles | Throughput change |
|---|---:|---:|---:|
| Standard view, 8 scenes × 2 orders, 32 × 24 | | | +0.0053% geometric mean |
| Close-up cone, raster, 64 × 48 | 1,887,702 | 1,887,805 | −0.0055% |
| Close-up cone, dispersed, 64 × 48 | 2,053,260 | 2,052,981 | +0.0136% |
| Close-up crossed screen (160 triangles), raster, 64 × 48 | 5,849,800 | 5,851,888 | −0.0357% |
| Close-up crossed screen (160 triangles), dispersed, 64 × 48 | 6,504,435 | 6,505,112 | −0.0104% |
| Close-up cone, raster, 96 × 72 | 4,250,527 | 4,250,536 | −0.0002% |
| Close-up cone, dispersed, 96 × 72 | 4,637,073 | 4,632,905 | +0.0900% |

The control is the deck's earlier-hint design, with the 32-line prefetch return FIFO and one outstanding prefetch. At the standard view five cases were faster, four tied, and seven were slower. Changes ranged from −0.030% to +0.068%. At 64 × 48 on the dispersed cone, the new policy issued 10,079 prefetches versus 9,866 under the control, while saving 279 cycles. At 96 × 72 in dispersed order it issued 19,508 versus 19,656 and saved 4,168 cycles. The direction of the traffic change depends on the workload.

## What changed

Both policies propose child addresses as soon as a parent is decoded. When modeled box tests retire, both can also offer the selected child and the nearest deferred sibling, skipping the ray's immediate demand line. The control appends these later candidates in FIFO order. Under the new rule these candidates go ahead of untested guesses. Within each class the RT unit preserves arrival order. A duplicate ordinary address already in the candidate queue can move up. A new high-priority address arriving at a full queue may displace the newest ordinary address. Across the 44 runs, all 4,635 shared-queue promotions occurred with the new rule, and its full-queue displacement counter stayed at zero in every case. A tighter queue or another workload could behave differently.

We kept the 16-entry candidate queue, one early candidate per cycle, one in-flight prefetch, demand priority, 32 × 64-byte return FIFO, 256 B RT cache and 800 MT/s memory configuration. Capacity and modeled cycle timing were matched. Physical circuit costs and clock timing of promotion and queue insertion have not been established.

## Validation and reproduction

The policy was fixed before all tests. Each of the 22 control runs reproduced the archived simulator counters, instruction count and image hash in the original early-hint study. Both policies matched the CPU reference exactly in every setting. Both retired the same instruction count and returned identical hit/miss counts within every pair. Throughput change is 100 × (control cycles / new cycles − 1) for the same image.

Apply [ranked-priority.patch](ranked-priority.patch) over the team's existing admission, earlier-hint and camera patches. Use the 800 MT/s 256 B RT-cache configuration documented in the [earlier-hint experiment](../Lookahead/README.md). With the same toolchain and Ramulator third-party build, compile and run from Linux with:

```sh
flags='-DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_RTU_BVH_WIDTH=4 -DVX_CFG_RTCACHE_SIZE=256 -DVX_CFG_PLATFORM_MEMORY_DATA_RATE=800 -DPERF_ENABLE'
make -C "$build/tests/raytracing/rt_raycast" "CONFIGS=$flags" runtime-simx all
python3 "$study/run.py" "$repo" "$build" "$results"
```

Here `study` is this folder. The driver enables the new rule with `VX_RTU_RANKED_FIRST=1`, checks the original baseline, compares frames and instructions, and records full logs with the per-run counters. Raw runs are available for the [standard view](standard/runs.csv), [64 × 48 close-up](closeup64/runs.csv) and [96 × 72 close-up](closeup96/runs.csv).
