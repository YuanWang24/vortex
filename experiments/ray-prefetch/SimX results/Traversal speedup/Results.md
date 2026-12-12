# Reaching 15% on ray traversal

**Earlier BVH prefetching reached the 1.15× whole-kernel target on selected workloads.** The clearest case was the stock cone at 64×48, a 25° camera field of view, dispersed ray order and 800 MT/s memory. Keeping one speculative read in flight, the checkpoint took **2,721,552 cycles** and the new design took **2,053,260**. That is **32.5% higher throughput**, or **24.6% fewer cycles**. The same image also finished 21.5% faster than the checkpoint with an identical 2 KiB prefetch buffer, and 15.5% faster than a same-budget control that could retain ordinary demand reads in its 2 KiB buffer. All 3,072 pixels matched the CPU reference, 1,151 rays hit, and each policy retired 419,200 instructions. This was a targeted scene/view result. At the original 32×24 resolution and 50° view, the one-slot design averaged 7.9% higher throughput across 16 scene/order combinations. [64×48 measurements](Lookahead/highres-fov25/comparisons.csv) · [Original-view comparisons](Lookahead/validation-fov50/comparisons.csv)

## Follow-up after the presentation deck

We kept the 16-entry candidate queue, one outstanding prefetch, 2 KiB return buffer and cache configuration fixed. The new rule tries the child that a recent ray selected at the same parent. We trained the predictor only after a ray's modeled box tests finished and charged an extra cycle when it used the lookup port.

| Same scene and launch order | Checkpoint | Early hints from the slides | Early hints plus child history | Additional throughput from history | Total throughput gain over checkpoint |
|---|---:|---:|---:|---:|---:|
| 64 × 48 close-up cone, dispersed | 2,721,552 cycles | 2,053,260 cycles | 2,047,389 cycles | +0.29% | +32.93% |
| 96 × 72 close-up cone, dispersed | 5,921,034 cycles | 4,637,073 cycles | 4,510,222 cycles | +2.81% | +31.28% |
| 16 standard scene/order settings, geometric mean | | | | +0.20% | +8.15% |

On standard views with a warm table hit and a subsequent child selection, history picked the selected child on 66.5% of those decisions. The first nonempty child in the stored order was correct on 33.1%. A correct guess only saves time if the requested data can arrive soon enough to shorten a wait. Standard-view history also issued 37,201 prefetches, up from 35,989. Every rendered image in the study matched its CPU reference and every policy retired the same instructions within a workload. These are simulated GPU kernel cycles. The area and clock timing of the predictor remain unmeasured. [Child-history study and implementation](Child%20history/Results.md)

The admission gate and child predictor interacted. On the 64 × 48 dispersed cone, early hints alone took 2,053,260 cycles, the gate alone on top of early hints took 2,031,794, and enabling both gate and history took 2,081,802. On the 96 × 72 dispersed cone, both together reached 4,534,581 cycles. History alone reached 4,510,222 there. [All four policies on every workload](Child%20history/Gate/factorial.csv)

We also tried giving a confirmed child higher queue priority and changing which already-prefetched node the buffer evicts. Promoting confirmed children changed standard-view mean throughput by +0.005%, while second chance and least-recently-used replacement gave −0.053% and −0.096%, respectively. [Queue-priority study](Ranked%20priority/Results.md) · [Buffer-replacement study](Return%20buffer/Results.md)

## How the design works

The checkpoint issues hints on stack pops. A ray can already be close to needing that node when the hint is generated. The new SimX design can request the known scene-header line during ray setup, propose child addresses when a parent arrives, and use the selected child and nearest deferred sibling once the ray-box tests finish. Triangle-leaf records can supply a hint for a following payload line. A bounded 32-line FIFO holds returned prefetch data and lets a demand reuse or join a speculative read. The regular 256 B RT cache, demand priority, GPU kernel and image remain the same within each comparison. The additional FIFO contains 2 KiB of data plus tags. Hardware timing, area and energy for this extension remain unmeasured. [Implementation and reproduction](Lookahead/README.md) · [SimX code patch](Lookahead/early-lookahead.patch)

## What the baselines tell us

In the 64×48 example, 50,128 demand reads were served by the new buffer and another 1,601 could wait on a prefetch already in flight. This accounts for the fall in demand reads sent to the RT cache, from 75,963 to 24,234. Issued prefetches also fell slightly, from 10,095 to 9,866. Turning on the strict occupancy gate with the new design took 2,031,794 cycles, another 1.06% throughput gain on this workload. The larger improvement came from generating hints earlier and reusing returned lines. [Individual counters](Lookahead/highres-fov25/runs.csv)

All rows below use the identical close-up cone workload, dispersed ray order, two speculative slots and 800 MT/s memory. Speedup divides the comparison's cycles by 531,565. Thus 1.175× means 17.5% higher throughput or 14.9% fewer cycles.

| Comparison | Whole-kernel cycles | Speedup with earlier hints and the 2 KiB prefetch buffer |
| --- | ---: | ---: |
| Original pop-based prefetching, original cache | 644,616 | 1.213× |
| Original pop-based prefetching, identical 2 KiB prefetch buffer and forwarding | 624,750 | 1.175× |
| Original pop-based prefetching, 2 KiB buffer also allowed to retain demand reads | 586,995 | 1.104× |
| Earlier hints and the 2 KiB prefetch buffer | 531,565 | 1.000× |

The earlier design issued 3,074 speculative reads on this case. The identical prefetch-buffer control issued 12 from stack-pop hints; the original unbuffered two-request design issued 2,919. Generating useful requests sooner can be valuable even when it increases speculative traffic. Applying the original strict occupancy gate to the new design took 548,200 cycles here. The 15% speed claim belongs to the earlier-hint design. [Raw counters](Lookahead/validation-fov25/runs.csv)

## Does it transfer?

- **New resolution after freezing the design.** On the same close-up cone at 96×72 with dispersed rays, the one-slot checkpoint took 5,921,034 cycles and the new design took 4,637,073. This confirms 27.7% higher throughput over the checkpoint and 18.1% over the old hint rule with identical prefetch storage. Against the general read-buffer control the gain was 10.6%. Raster order reached 15.4% over the checkpoint on this view. All 6,912 pixels matched the CPU reference in both orders. [96×72 check](Lookahead/final-check-96/runs.csv) · [64×48 comparison chart](close-up-cone.png)
- **Original camera, one in-flight prefetch.** On the 32×24 raster cone at 800 MT/s, the checkpoint took 251,756 cycles and the new design took 218,101 cycles, a 1.154× speedup. The prefetch-off run took 251,384 cycles. A demand-only buffer with the same added data capacity took 221,706 cycles, so extra storage explains much of this result. The single-slot design averaged 1.079× over the checkpoint across 16 scene/order combinations, with one reaching 1.15×. The two-slot design reached 1.15× over its own fixed-budget baseline in three of those 16 combinations. [Original-view results](Lookahead/validation-fov50/comparisons.csv) · [Figure showing all 16 cases at both budgets](early-prefetch-speedup.png)
- **Held-out geometry.** On the dispersed 160-triangle crossed screen at 800 MT/s, the original two-slot design took 927,864 cycles and the new design took 805,568, a 1.152× speedup. The same-buffer original took 887,618 cycles, a 1.102× difference. The design issued 9,263 prefetches versus 4,897 under the original two-slot policy. At 64×48 in the same view, the gain over the two-slot baseline was 1.142×. [32×24](Lookahead/validation-fov50/comparisons.csv) · [64×48](Lookahead/highres-fov50/comparisons.csv)
- **Slower memory.** At 400 MT/s the stock raster cone with one prefetch in flight went from 261,033 to 220,523 cycles at 32×24, an 18.4% throughput increase and 15.5% fewer cycles. The same setup at 64×48 gained 14.0% in raster order and 15.0% in dispersed order versus the checkpoint. [400 MT/s study](Lookahead/validation-400/README.txt)
- **Validation.** The CPU renderer verified the headline images pixel for pixel. Within each paired comparison the accelerated and baseline kernels retired the same instruction counts. Two 32×24 close-up settings for the 144-triangle development screen were excluded because the baseline already differed from the CPU image by one RGB level. These experiments use small, read-only meshes and primary rays in simulation. [Frame and instruction checks](Lookahead/validation-fov25/runs.csv)

## Other variations tested

Increasing backing-memory latency with the original prefetcher reached at most 1.051× over off in the component study. A conventional 1 KiB RT cache beat a 256 B RT cache plus 768 B of general reuse storage in all 12 matched cases in that study. Aligning BVH records and pruning deferred nodes whose entry distance exceeded the closest hit gave 1.191× on a 64×48 dispersed close-up cylinder. Its largest contributions came from layout and skipped traversal. The aligned layout combined with earlier prefetching also gave 1.163× over the checkpoint on the 32×24 stock raster cylinder and 1.135× at 64×48. [Latency](Latency/README.txt) · [Reuse](Reuse/Results.md) · [Layout and pruning](Stack%20and%20layout/Results.md) · [Combined design](Composed/Results.md)
