# Whole-system SimX experiment

An occupancy threshold changed the number of speculative reads more consistently than it changed rendering time. At a budget of one, admitting a prefetch only while the RT memory engine was empty reduced the pooled count from 22,426 to 21,474. Across the 32 matched conditions, ten renders took fewer kernel cycles, fourteen tied, and eight took more. The change in cycles ranged from −0.924% to +0.612%. Every configuration produced the same framebuffer as the CPU ray tracer, byte for byte.

## What ran

The Vortex source was [YuanWang24/vortex at ccbf1f1](https://github.com/YuanWang24/vortex/tree/ccbf1f105b07e22306510d229bb3f8db03771335). The checked-out branch is `simx-ttp`. The project changes extend its stack-driven prefetcher and add an experiment driver. Each row represents a fresh process executing the complete `rt_raycast` kernel under SimX and Ramulator. Counts are deterministic simulator outputs.

| Dimension | Settings |
| --- | --- |
| Geometry | Cube, cone, cylinder, sphere from the repository's OBJ assets |
| Rays | 32 × 24 camera rays per mesh, one ray per pixel |
| Order | Raster, or column-dependent row rotation by 9. For pixel column x, the alternate order visits row (y + 9x) mod 24. Both orders render every original pixel once. |
| RT cache | 256 B or 4 KiB, two ways, 64 B lines, one bank, 16 cache MSHRs |
| Memory | HBM2 in Ramulator, two channels, 400 MHz core clock, data rate 800 or 400 MT/s per pin |
| RTU | One core, four warps, four threads, one trace slot, four ray contexts, four RT-engine read trackers, one active RT-engine issue port |
| Caches beyond RT L1 | L2 and L3 disabled |
| Policies | Off, fixed B1, fixed B2, gated B1/T1, gated B1/T2, gated B2/T2 |

The four meshes, two orders and four memory configurations give 32 workload/hardware combinations. Each uses all six policies, for 192 full simulations. A lower DRAM data rate changes service timing as well as available transfer rate. The dispersed order uses the same rays with extra coordinate arithmetic. Compare policies within the same order to keep the dynamic instruction stream comparable. The sample covers small meshes and primary rays.

## How the policy issues a read

The team walker proposes up to 1, 2 or 16 stack entries for consecutive pops. The RT engine keeps a 16-entry candidate queue and suppresses duplicate queued or outstanding lines. Ready demand reads have priority. B caps outstanding speculative reads. T applies at issue time to the total number of occupied RT-engine read trackers, including both demand and speculative reads. The oldest candidate can issue only when occupancy is strictly below T. A blocked candidate remains queued until it can issue or until demand requests the line.

With B=1 and T=1, a pending demand response is enough to hold a candidate even if the issue port is free. B=1 with the gate disabled reproduces the original issue rule. B=2/T=2 needs the fixed B=2 comparator to isolate the threshold's effect.

## Reading the outputs

The four tables `default.csv`, `large-cache.csv`, `slow-dram.csv` and `large-cache-slow-dram.csv` contain 48 rows each. Every row has a matching output log in `raw/`. An individual log name encodes memory configuration, mesh, ray order and policy. `rtu_sensitivity.csv` describes a separate component experiment.

An independent build of the unmodified checkpoint simulator ran the same benchmark binary configuration for all four scenes and both orders under no prefetching and fixed B1 on the default hardware. All 16 runs matched the extended simulator in whole-kernel cycles, RTU busy cycles, demand reads, issued prefetches and framebuffer SHA-256. The measurements are in `checkpoint_parity.csv` and the program output is in `checkpoint-raw/`. The ray-order option is part of the workload harness in both runs.

| Column | Interpretation |
| --- | --- |
| cycles | Whole-kernel cycles from Vortex's performance report, including shader work |
| rtu_busy | Cycles in which an RTU slot is actively processing a trace. Divide by 768 for amortized busy cycles per ray. |
| demand_wait_ctx_cycles | Bound context-cycles minus active context-cycles, summed over rays. Divide by 768 for mean demand-response wait per ray. Concurrent waits add. |
| demand_reads, pf_issued | RT-engine line reads directed to the RT cache. Their sum is RT cache request traffic. Only downstream misses can reach DRAM. |
| pressure_deferral_ticks | Issue cycles that had a queued candidate and budget available, but the occupancy gate held it. Repeated retries for one candidate contribute multiple cycles. |
| mshr_full | Demand issue attempts stalled by a full RT-engine tracking table |
| peak_rtu_mshr | High-water mark for outstanding reads in that RT-engine table |
| outstanding_entry_ticks, queued_candidate_ticks | Sums sampled during RT busy ticks. Divide each by rtu_busy for mean outstanding reads or mean queued prefetch candidates. |
| rtcache_misses | Demand and prefetch reads that first miss in the RT cache. Misses can merge downstream. |
| rtcache_fill_replacements | Fills that replaced a valid resident line, including clean lines |
| pf_demand_before_response | Prefetches whose next same-line demand issued before the prefetch response. Each prefetch can receive at most one match. |
| pf_demand_after_response | Prefetches whose next same-line demand issued after the response and before any newer same-line prefetch. An intervening eviction can remove the prefetched copy. |
| cpu_max_rgb_difference, image_sha256 | Maximum per-channel deviation from the CPU reference, and SHA-256 of the rendered PPM file |

The after-response count is an upper bound on useful prefetches because address reuse can outlive the prefetched cache copy. The component study separately tracks delivery of the referenced payload. The image comparison checks rendered pixels and the raw log reports ray-hit totals.

## Reproduction

Use a Linux checkout containing the project edits, a configured Vortex RV32 build, its third-party libraries and matching Vortex compiler/toolchain. The command below starts in that checkout. Use a fresh output directory to retain the supplied data.

```bash
mkdir -p build32
(cd build32 && ../configure --xlen=32 --tooldir="$VORTEX_TOOLS")
make -C third_party -j8
python3 ci/rtu_admission_sweep.py build32 results-reproduced --jobs 8
```

Set `VORTEX_TOOLS` to the installed toolchain directory. A fresh Git checkout also needs the submodules initialized. The runner builds the runtime and benchmark for each hardware configuration, runs a separate process for each policy and checks the hashes of the resulting images. To reproduce one mesh on the default hardware, append `--hardware default --scenes cylinder`. The provided runs used Ubuntu 24.04 on WSL2, the existing CS254A lab RV32 compiler/toolchain and third-party libraries. That cached Vortex lab tree identifies toolchain v3.0.1. The project branch's VERSION file requests v3.0.2 for a fresh installation.

The proposal contains a milestone schedule. The baseline numbers here are measurements of the available checkpoint implementation under these stated conditions.
