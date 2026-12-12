# Earlier traversal hints and a prefetch return buffer

The primary SimX design keeps the checkpoint's budget of one speculative read in flight. It adds earlier hints and a 32-entry FIFO holding returned speculative cache lines. Each line is 64 bytes, so the buffer costs 2 KiB of data plus tags. A secondary design allows two outstanding prefetches. The primary and secondary configurations were fixed using the four original meshes and 144-triangle development scenes before testing either 160-triangle held-out scene.

## Where the time savings come from

1. On binding a ray, the scene-header address is already known. Its line can be requested while ray setup runs.
2. The preceding demand miss identifies which BVH node the walker is waiting to decode. If that node arrives, a side decoder can propose the first two distinct unheld child lines. These addresses come from the parent's data. They may be inaccurate because ray-box tests have yet to prioritize them. A two-cycle decode delay and a shared one-candidate-per-cycle output limit issue. For triangle leaves, the known record lengths can propose up to two following payload lines.
3. Once box tests retire, the selected child and nearest deferred sibling are eligible. Requests matching the next demand are suppressed at this stage. The original pop-based hints continue to operate. A shared 16-entry candidate queue filters queued and in-flight duplicates. Ready demand reads retain port priority.
4. A demand that hits a completed speculative line can consume it in one RT issue opportunity. A demand for an in-flight prefetch can attach one waiter to its response. The original cache and actual memory return timing are used on misses. All demand computation, triangle tests and rendering instructions stay in place. The read-only buffer is cleared on kernel reset. Added side-decoder, FIFO, tag comparison, and forwarding logic require implementation and area/timing validation before making an RTL or hardware claim.

## Fair comparisons

The frozen test uses a 256 B RT cache, 800 MT/s modeled HBM2, 32 × 24 primary rays, two launch orders and two camera fields of view. The close-up changes the vertical field of view from 50° to 25° with the same camera, image size and CPU oracle for both policies. A larger image uses 64 × 48 rays. Reported speedup is fixed-work baseline cycles divided by new cycles. The geometric mean gives each valid setting equal weight.

| Policy | What it isolates |
|---|---|
| `off`, `checkpoint`, `fixed2` | Original engine with prefetching disabled, checkpoint B1, and fixed B2 |
| `b1-buf32`, `b2-buf32` | Earlier hints and 32 returned speculative lines; B1 primary, B2 secondary |
| `checkpoint-buf32`, `checkpoint-b2-buf32` | Original pop hints with exactly the same return buffer, forwarding and budget |
| `demand-buf32` | Same FIFO capacity, demand fills, prefetch disabled |
| `fixed-generic32`, `fixed-generic32-b2` | Same FIFO capacity, demand and speculative fills, checkpoint pop hints and matched budget |
| `b1-buf32-gate`, `b2-buf32-gate` | Same earlier design and buffer with strict occupancy threshold T1 enabled |

The same-capacity experiments match modeled data bytes and FIFO lookup behavior. They do not establish equal synthesized area. The baseline comparisons against the original checkpoint include the new buffer and forwarding as well as earlier issue.

## Full results at 32 × 24

| B1 policy, scene/orders | Faster than checkpoint | At least 1.15× vs checkpoint | Geometric mean vs checkpoint | Geometric mean vs checkpoint + identical prefetch buffer |
|---|---:|---:|---:|---:|
| Original view, four original meshes | 8/8 | 1/8 | 1.0692× | See paired rows |
| Original view, all eight meshes | 16/16 | 1/16 | 1.0793× | 1.0450× |
| Close-up, exact-reference cells | 14/14 | 4/14 | 1.1132× | 1.0573× |

On the stock cone in the original raster view, B1 used **218,101 cycles**, versus 251,384 off, 251,756 checkpoint, 240,447 with original pop hints and the same speculative buffer, and 223,209 with a generic FIFO and checkpoint prefetching. The resulting speedups were 1.153×, 1.154×, 1.102× and 1.023× respectively. Turning T1 on gave 218,266 cycles. A general-purpose demand buffer alone took 221,706 cycles.

On the held-out 160-triangle crossed screen, dispersed order and original view, B2 used **805,568 cycles**, versus 935,156 off, 927,864 fixed B2, 887,618 with pop hints and the identical speculative buffer, and 896,138 with the generic FIFO and fixed B2. Turning T1 on gave 824,336 cycles. In the close-up raster view, primary B1 achieved 1.1540× over off and 1.1522× over the checkpoint on the same held-out geometry.

The strongest 32 × 24 exact case over matched fixed B2 was the **close-up cone with dispersed rays**. Off took 648,554 cycles, checkpoint B1 took 644,409, and fixed B2 took 644,616. The new B2 policy took 531,565, yielding **1.220× vs off and 1.213× vs fixed B2**. Pop hints with the same B2/32 speculative buffer took 624,750 (1.175×). The generic B2/32 FIFO took 586,995 (1.104×). T1 raised the new design's time to 548,200 cycles. The gate by itself cannot receive credit for the 1.213× figure.

The weakest primary result in the original view was the dispersed cube, 1.014× versus the checkpoint. At equal capacity, the generic buffer sometimes won. Over the original 16 comparisons, B1's geometric mean versus the generic checkpoint buffer was 1.017× and its minimum ratio was 0.961×. The 25° development crossed screen had a one-level maximum CPU/GPU RGB discrepancy, already present with prefetch disabled, in both launch orders. These cells are recorded and excluded from exact-reference findings.

## Higher-resolution check

At 64 × 48 we tested the stock cone and held-out crossed screen, both orders and both camera views. All eight scene/order/view cells matched all 3,072 CPU pixels. With the original 50° view, primary B1 ranged from 1.111× to 1.128× versus its checkpoint. With the 25° view, the range was 1.138× to 1.325× and two of four comparisons exceeded 1.15× versus the checkpoint. Secondary B2 exceeded 1.15× against matched fixed B2 in all four close-up comparisons. These targeted scenes were chosen after the 32 × 24 tests.

| Stock cone, dispersed rays, 64 × 48 at 25° | Whole-kernel cycles | Baseline cycles / early B1 cycles |
|---|---:|---:|
| Prefetch off | 2,751,564 | 1.3401× |
| Checkpoint B1 | 2,721,552 | 1.3255× |
| Checkpoint B1 with T1 gate | 2,720,854 | 1.3251× |
| Checkpoint B1 with identical 32-line prefetch buffer | 2,495,505 | 1.2154× |
| Checkpoint B1 with same-size generic FIFO | 2,371,319 | 1.1549× |
| Demand-only generic FIFO | 2,425,333 | 1.1812× |
| Earlier hints + prefetch buffer B1 | 2,053,260 | 1.0000× |
| Earlier hints + prefetch buffer B1 with T1 gate | 2,031,794 | 0.9895× |

All cases retired 419,200 instructions and reported 1,151 ray hits. The checkpoint sent 75,963 demand reads to the RT cache. With the new B1 policy, the same 75,963 demand lookups split into 50,128 prefetch-buffer hits, 1,601 joins to a prefetch already in flight, and 24,234 reads issued to the RT cache. A returned speculative line can serve multiple rays. Issued prefetches changed from 10,095 to 9,866. Repeating six rows reproduced all reported fields. The original checkpoint's gate by itself gained about 0.026% in this case. Adding T1 to the optimized design gained an additional 1.011× over optimized B1. Performance attribution depends on the comparator.

The held-out crossed screen in the 64 × 48 close-up reached 1.153× and 1.154× versus matched fixed B2 in raster and dispersed orders. At B1 the gains were 1.148× and 1.138× respectively. The original camera left smaller gains; both geometry and workload framing matter.

At **96 × 72**, the already frozen 25° stock cone was checked at a resolution unused during design. All 6,912 pixels matched the CPU in both launch orders. In raster order the frozen B1 design took 4,250,527 cycles, a 1.154× speedup over the 4,903,378-cycle checkpoint. In dispersed order it took 4,637,073 cycles, a **1.277× speedup** over the 5,921,034-cycle checkpoint and **1.290×** over 5,983,962 cycles with prefetching off. Original pop hints with the same prefetch FIFO took 5,475,270 cycles, giving the earlier hints a 1.181× advantage at equal prefetch storage and budget. The same-size generic FIFO with checkpoint prefetching took 5,126,992 cycles (1.106×). An additional T1 gate took 4,626,674 cycles. Both launch orders exceeded 15% over their checkpoint; the equal-generic-storage advantage at 96 × 72 was below 15%.

The exploratory close-up capacity sweep was repeated to completion with CPU-difference recording after its initial exact-only assertion stopped at the one-level discrepancy on the development crossed screen. Its retained table and archive contain all 128 cases and supersede that attempt. The 448 frozen 32 × 24 validations and the separate 64 × 48 and 96 × 72 validations have their own directories. Thirty-two original 50° control rows across the four stock meshes reproduced the historical kernel cycles, instruction counts, issued prefetch counts and framebuffer hashes.

The tables contain every measured policy, including losses. The per-run hashes verify identical images across policies and launch orders. Both normalized and raw cycles, in-flight joins and prefetch-buffer hits are retained. `comparisons.csv` uses `eligible=1` for exact CPU matches. `runs.csv` and `logs.zip` hold individual observations.

- [All original-view pairs](validation-fov50/comparisons.csv)
- [All close-up pairs and reference checks](validation-fov25/comparisons.csv)
- [64 × 48 original view](highres-fov50/comparisons.csv) and [close-up](highres-fov25/comparisons.csv)
- [Repeated headline run and original gated checkpoint](headline-repeat/runs.csv)
- [Untuned 96 × 72 checks](final-check-96/runs.csv)
- [Initial 4/16/32/64-line development capacity sweep](capacity-fov50/runs.csv)
- [Complete close-up capacity sweep with reference diagnostics](capacity-fov25/runs.csv)

## Reproduce

In a separate Linux checkout at the final project revision including the team's original RT changes, set `study` to this directory and apply the two optional patches. The original checkout and presentation can stay as they are.

```sh
git apply --check "$study/early-lookahead.patch" "$study/camera.patch"
git apply "$study/early-lookahead.patch" "$study/camera.patch"
repo="$PWD"
mkdir -p build32
(cd build32 && ../configure --xlen=32 --tooldir="$VORTEX_TOOLS")
flags="-DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_RTU_BVH_WIDTH=4 -DVX_CFG_RTCACHE_SIZE=256 -DVX_CFG_PLATFORM_MEMORY_DATA_RATE=800 -DPERF_ENABLE"
make -C build32/sw/runtime/stub -j5
make -C build32/sw/kernel -j5
make -C build32/tests/raytracing/rt_raycast -j5 "CONFIGS=$flags" runtime-simx all
for fov in 50 25; do
  dest="$repo/reproduced-fov$fov"
  python3 "$study/run.py" "$repo" "$repo/build32" "$dest" --fov "$fov" \
    --scenes cube cone cylinder sphere crossed_screen_144 panel_rack_144 crossed_screen_160 panel_rack_160 \
    --policies off checkpoint fixed2 gate1 early1 b1-buf32 b2-buf32 demand-buf32 fixed-generic32 fixed-generic32-b2 \
      checkpoint-buf32 checkpoint-b2-buf32 b1-buf32-gate b2-buf32-gate --record-reference-differences
  python3 "$study/summarize.py" "$dest"
done
```
