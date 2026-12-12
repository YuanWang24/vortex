# Does recent child choice improve BVH prefetch order?

On the 16 standard scene/order comparisons, the history policy correctly predicted the selected child more frequently and improved whole-kernel speed by **0.20% on geometric mean**. Twelve runs finished sooner, one tied, and three finished later. The best gain on the separate close-up cone tests was **2.81%** at 96 × 72 with dispersed rays.

## What changed

The baseline was the project's measured early-hint B1 design, with one speculative read in flight, a 16-address candidate queue and a 32-line, 2 KiB prefetch return buffer. The occupancy gate was disabled in all three conditions. The history policy changed the order in which a newly decoded internal node's children were offered to that queue. It tried the most recently selected child for this parent first, then filled the remaining candidate positions using the baseline order. A cold lookup or an unavailable lookup port used the baseline order. Both designs retained the same two-candidate limit for the early internal-node hints.

The observer and predictor used exact byte addresses for parents, a 64-entry direct-mapped table, full address tags and a last-child index. A selected child was eligible for training only after its traversal work retired in the front-end/box-test timing model. The functional replay retained up to four fresh selections per context and did not train from replayed prefix descents. A four-entry FIFO allowed one completed update to become visible per tick. The table was reset between kernel launches. Across the 60 simulations, there were no dropped updates in any policy.

The table had one lookup and one update port. Each accepted lookup cost one extra cycle on the speculative internal-node decode path, including tag misses. If two contexts requested a lookup in the same cycle, the later one used the original order with no lookup. A latency control (`delay`) ran the table and paid its lookup delay while keeping the original child order. An ordinary unfiltered BVH4 entry can be represented by a 32-bit parent tag, a valid bit and a two-bit child ID under the measured RV32 configuration: approximately 280 bytes of entry bits, plus staging and control. The simulator stores tags in a 64-bit software type. Hardware area, energy and clock frequency were not measured.

## Matched whole-kernel results

| Workload | Comparisons | Faster / tied / slower vs early B1 | Geometric-mean speedup vs early B1 | Geometric-mean speedup vs delay control |
|---|---:|---:|---:|---:|
| Standard 32 × 24, eight meshes, two orders, 50° view | 16 | 12 / 1 / 3 | 1.00203× | 1.00205× |
| Held-out 160-triangle meshes, subset of standard rows | 4 | 4 / 0 / 0 | 1.00400× | 1.00477× |
| Stock cone, 64 × 48, two orders, 25° view | 2 | 1 / 0 / 1 | 1.00120× | 1.02191× |
| Stock cone, held-out 96 × 72, two orders, 25° view | 2 | 2 / 0 / 0 | 1.01588× | 1.01511× |

At a warm lookup followed by a fresh selected descent, the table's child matched the actual selection **15,440 of 23,231** times across the standard scenes (66.46%). The first nonempty child in original storage order matched the same selections **7,689 times** (33.10%). This diagnostic covers eligible warm descents. It does not count a cache hit, a saved demand, or a timely prefetch. The table hit on 69.42% of accepted standard-view lookups. The history policy issued **37,201 speculative reads versus 35,989** under the static baseline, as it changed which addresses survived duplicate and residency checks. More accurate child choices produced a much smaller overall timing change.

| Selected cases | Static early B1 cycles | Delay-control cycles | History B1 cycles | Speedup vs static early B1 |
|---|---:|---:|---:|---:|
| Crossed screen, 144 triangles, standard raster (best standard case) | 516,168 | 515,776 | 511,109 | 1.00990× |
| Sphere, standard raster (worst standard case) | 156,625 | 156,616 | 157,801 | 0.99255× |
| Cone, 64 × 48 close-up, dispersed | 2,053,260 | 2,139,310 | 2,047,389 | 1.00287× |
| Cone, 96 × 72 close-up, raster | 4,250,527 | 4,248,353 | 4,234,543 | 1.00377× |
| Cone, 96 × 72 close-up, dispersed | 4,637,073 | 4,632,406 | 4,510,222 | **1.02813×** |

For the last row, the team's original checkpoint took 5,921,034 cycles. The previously measured early-hint design already reduced that to 4,637,073. The complete design with history reached **1.313× vs the checkpoint**. The incremental gain attributable to this history experiment was **1.028× vs early B1**.

## Does history help with the original admission gate?

We crossed the fixed history policy with the original T1 rule. When T1 is enabled, total outstanding RT reads must be zero to issue a new prefetch. The comparison kept B1, the candidate queue, the return buffer, and all other settings fixed. The 40 added simulations gave two gated conditions per setting. The earlier ungated conditions provide the other half of this two-factor experiment.

| Geometric-mean speedup on 16 standard settings | Speedup |
|---|---:|
| History only versus static early B1 | 1.00203× |
| Gate only versus static early B1 | 0.99754× |
| History and gate together versus static early B1 | 1.00066× |
| History and gate together versus gate only | 1.00313× |
| History and gate together versus history only | 0.99863× |

On the 64 × 48 dispersed cone, static early B1 took 2,053,260 cycles, history alone took 2,047,389, and the gate alone took 2,031,794. Both together took 2,081,802, more than either individual choice. On the 96 × 72 dispersed cone, the corresponding values were 4,637,073, 4,510,222, 4,626,674 and 4,534,581. There the combined policy improved on gate-only by 2.03%; history alone was the fastest. The benefit of putting a better child first depends on when the admission rule allows that child to issue. [All four cycle counts and relative effects by workload](Gate/factorial.csv)

All 40 added runs matched the CPU framebuffer exactly and preserved the archived dynamic instruction and ray counts. Gate-only without history reproduced archived T1 cycles, RT-cache demand reads, prefetches, return-buffer hits, in-flight joins and RT busy ticks for all 20 settings.

## Checks and reproduction

Each policy used the same kernel binary, a 256 B RT cache, the 800 MT/s Ramulator configuration, identical ray and mesh inputs, and the same budget and FIFO sizes. All 60 runs matched the CPU framebuffer exactly. Every policy matched archived instruction counts, ray-hit counts and images. With child history disabled, all 20 baselines matched archived kernel cycles, RT busy cycles, RT-cache demand reads, issued prefetches, prefetch-buffer hits and in-flight joins. The fixed policy was specified before the development tests. The held-out geometry and 96 × 72 runs followed development without changing the policy.

Use an isolated Linux checkout with the [early-hint and camera patches and build configuration](../Lookahead/README.md). Apply the additional [child-history patch](child-history.patch), rebuild the same SimX runtime, and run the driver:

```sh
git apply --check "$study/child-history.patch"
git apply "$study/child-history.patch"
make -j6 -C build32/tests/raytracing/rt_raycast "CONFIGS=$flags" runtime-simx all
python3 "$study/run.py" "$PWD" "$PWD/build32" --out "$PWD/history-results"
python3 "$study/run.py" "$PWD" "$PWD/build32" --out "$PWD/history-results" --gate
```

`study` is the absolute path of this folder. The driver reads the original benchmark and archived early B1 records from the adjacent Lookahead folder. For the packaged results, `python3 summarize.py` checks archive integrity and rebuilds [all 20 paired comparisons](pairs.csv) and [aggregate measures](summary.csv); `python3 Gate/summarize.py` joins the four policies. Each profile directory contains its per-policy CSV and zipped simulator logs.
