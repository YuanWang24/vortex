# Testing ray-traversal prefetching in RTL

The tests use Verilator 5.050 to execute the Vortex SystemVerilog. The original checkpoint, the added buffer, the parent-derived hints and the child-history policy are separate builds of the same GPU and raycast kernel. Performance is measured in GPU kernel clocks for a fixed image.

## Whole-GPU results

Across eight meshes rendered at 32 × 24 in both raster and dispersed pixel order, **the parent-hint, return-buffer and child-history RTL improved throughput 12.93%** over the one-slot stack-prefetch RTL checkpoint. This is the geometric mean of sixteen matched cycle ratios. All sixteen settings improved, and seven exceeded 15%. The four variants used identical kernel binaries and retired identical instruction counts within each setting. Ray, hit, box-test and triangle-test counts matched, and all images matched the CPU reference byte for byte.

| Standard view, 50° | Raster order | Dispersed order |
|---|---:|---:|
| Cube | +9.00% | +2.42% |
| Cone | +19.71% | +14.26% |
| Cylinder | +16.44% | +18.46% |
| Sphere | +11.12% | +2.61% |
| Crossed screen, 144 triangles | +23.55% | +16.28% |
| Crossed screen, 160 triangles | +23.87% | +17.19% |
| Panel rack, 144 triangles | +12.86% | +5.33% |
| Panel rack, 160 triangles | +12.29% | +4.69% |

| RTL configuration | Standard throughput gain over checkpoint |
|---|---:|
| Stack hints + 2 KiB return buffer | +7.31% |
| Add decoded-parent hints, fixed child order | +11.96% |
| Add the 64-entry child-history predictor | +12.93% |

Holding the return buffer fixed, the earlier hints contributed another **4.33%** relative to buffered stack hints. Child history added **0.87%** relative to static early hints. Ratios compound. All modes had the same 256 B RT cache, four physical request slots, B1 speculative budget and 800 MT/s memory configuration. These runs used the fixed-budget setting without an additional occupancy restriction. [Matched whole-GPU cycle counts and RT-cache counters](Whole%20GPU/comparisons.csv)

In a separate 4 KiB RT-cache experiment, tightening the checkpoint's occupancy gate to two gave throughput changes of 0%, 0%, −0.602% and +0.005% across four settings. The 12.93% standard-suite gain comes from the added buffer, earlier requests and learned child order. [Checkpoint gate comparison](Checkpoint/README.md)

## Close-up cone at 64 × 48

For the 25° close-up from the presentation, the combined design improved throughput **23.12%** in raster order and **26.50%** in dispersed order. Both render the same image. These two settings are reported separately from the 16-setting standard mean.

| 3,072 rays per image | Checkpoint clocks | With buffer | With buffer and static early hints | With buffer, early hints and history | Combined throughput gain |
|---|---:|---:|---:|---:|---:|
| Raster order | 2,253,679 | 1,933,119 | 1,874,045 | 1,830,497 | +23.12% |
| Dispersed order | 2,972,283 | 2,395,925 | 2,425,736 | 2,349,698 | +26.50% |

On the dispersed close-up, the buffer alone produced most of the gain. Adding static early hints to that buffer cost 29,811 clocks. Using child history to prioritize early requests then saved 76,038 clocks relative to static order. The four builds each ran three smoke tests, sixteen standard cases and two close-ups. All 84 renders matched the CPU reference. Within each setting, all four builds retired the same number of instructions and performed the same ray, box and triangle tests. [Cycle counts and trace-derived cache counters](Whole%20GPU/comparisons.csv)

## What the directed tests establish

- **Original stack prefetch and admission gate.** The controller tests cover one-slot budgeting, demand priority, the occupancy threshold, tagged responses and duplicate suppression. With four leaves, the integrated RT core returns geometry 0 at hit distance 1.0 in both modes. Demand-only issues ten demand reads. Gated prefetching issues ten demand reads and two speculative reads. [Checkpoint test logs](Checkpoint/directed.log)
- **Early parent hints.** In 72 RT-core simulations the same four implementations returned matching ray results. With an aligned four-child parent and a 32-cycle backing-memory response, the first speculative child request reached the cache interface at clock 144, the first box result returned at 169, and the actual demand for that child appeared at 205. Stack hints with a 2 KiB buffer took 837 clocks. Adding parent hints took 706. When the first two guessed children both missed, the extra requests saved no clocks in the 12 tested configurations. [RT-core measurements and code](Early%20hints/README.md)
- **Return data and forwarding.** A module test checked the actual 64-byte data and context tag, 32-entry FIFO replacement, simultaneous fills and requests, one pending-demand join, backpressure and reset. It passed 893 directed checks. [Buffer checks and integration patch](Return%20buffer/README.md)
- **Learning child order.** The tagged 64-entry table passed 154 unit checks. In a repeated-ray full-core fixture, all 24 warm rays whose correct child was 1, 2 or 3 issued that child as their first speculative request. The 12 miss rays did not train the table. [Predictor tests and trace](Child%20history/Directed%20verification.md)

## Scope

The new RTL offers child hints from a decoded parent alongside the existing stack hints. SimX also modeled scene-header, triangle-payload and post-box-test hints. The two front ends schedule candidates differently. The 8.15% figure in the presentation is the earlier SimX result. The 12.93% result here uses the RTL implementation and RTL checkpoint. All tests assume read-only scene data until device reset. Physical clock frequency, silicon area, energy and FPGA performance remain unmeasured. [Whole-GPU method and reproduction](Whole%20GPU/README.md)
