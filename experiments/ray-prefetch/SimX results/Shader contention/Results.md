# Does a ray-tracing prefetch gate help competing shader reads?

In the full Vortex GPU simulator, shader memory requests and ray-tracing requests overlapped in every loaded trial. Across the 48 primary comparisons with reads between trace issue and wait, the gate issued **7.90% fewer prefetches**. Whole-kernel cycles fell **0.027%** on geometric mean. The average time for a shader read on the shared port changed from **38.764 to 38.758 cycles**. Most of the saved speculation translated into little timing benefit.

## Experiment

Each of 768 pixel threads issued an asynchronous ray trace. We added an adjustable loop of 4, 16, or 64 ordinary shader loads per pixel between trace issue and wait. Each load read one word from a distinct 64-byte input line. The shader computed a per-pixel checksum the host could verify. The original image calculation continued after the wait.

Every pair used the same binary, mesh, rays, input data, launch order, hardware and dynamic instruction count. The fixed policy allowed one prefetch in flight. The gated policy kept that budget and also required zero outstanding RT demand or prefetch reads when issuing a speculative read. The policies already favored demand reads.

The primary study crossed four supplied meshes, raster and dispersed ray launch orders, a 256 B RT cache, and HBM2 data rates of 800 and 400 MT/s. Controls ran the same shader loads after each ray's wait or used zero additional loads. Other warps can still trace during an after-wait load. The 224 primary runs comprise 48 before-wait pairs, 48 after-wait pairs and 16 zero-load pairs. A separately reported two-mesh extension added 56 runs at 800 MT/s.

## Timing and traffic

| Before-wait comparisons | Faster / tied / slower | Change in kernel cycles¹ | Issued prefetches, fixed → gate | Mean shared-port shader read, fixed → gate² |
| --- | ---: | ---: | ---: | ---: |
| Original scenes, 800 MT/s | 14 / 1 / 9 | −0.0562% | 16,145 → 15,087 | 33.3240 → 33.3215 cycles |
| Original scenes, 400 MT/s | 19 / 0 / 5 | +0.0015% | 15,867 → 14,396 | 44.2035 → 44.1954 cycles |
| Both rates, original scenes | 33 / 1 / 14 | −0.0274% | 32,012 → 29,483 | 38.7637 → 38.7585 cycles |
| Additional meshes, 800 MT/s | 7 / 0 / 5 | −0.0679% | 4,875 → 4,499 | 33.3540 → 33.3545 cycles |

¹ Each setting has equal weight in the geometric mean of gated cycles divided by matched fixed-budget cycles. Negative values mean faster execution. Forty-four of the 48 primary changes were within 0.25% in either direction.

² Each observed shader read has equal weight. The observer sums the time each tracked read spent outstanding from arrival at the shared arbiter to response delivery, then divides by completed reads. The GPU configuration has two data-cache egress ports. Only port 0 shares its arbiter with the RT unit. Half the additional shader loads reached this port in the primary experiments. This metric includes arbitration and downstream memory service. Overlapping requests can be served in parallel.

The largest primary improvement was the dispersed cylinder with four loads per ray at 800 MT/s, **408,750 → 404,593 cycles** (1.02% fewer). The largest slowdown was the raster sphere with four loads per ray at 400 MT/s, **218,017 → 220,458 cycles** (1.12% more). At 64 loads per ray the gate cut prefetches 8.77% across the 16 primary pairs, and the geometric-mean cycle change was −0.0013%.

Adding shader reads did not systematically increase the gate's advantage. At 800 MT/s the gated cycle change was −0.246% with zero added loads, −0.056% with loads before wait, and −0.049% with loads after wait. At 400 MT/s the corresponding changes were −0.075%, +0.0015% and −0.133%. The earlier 3.52% improvement came from a separate isolated test with a synthetic client sharing one bandwidth-limited port. This whole-application study uses a real shader instruction stream, cache arbitration, and Ramulator memory timing. The measurements cover a single GPU kernel in simulation.

## Checks and data

All 280 images matched their CPU reference exactly, and all 184,320 added per-pixel checksum comparisons passed. Every nonzero before-wait run recorded intervals with both shader and RT requests outstanding at the shared port. All zero-load controls recorded zero overlap with the experimental shader input. All 112 initial 800 MT/s records reproduced after adding the latency counters. Eight additional trials also reproduced their kernel cycles and outputs with monitoring enabled or disabled.

The stock torus and teapot exceed the raycast host's 16 KiB scene limit. The additional tests used separately generated closed meshes, a 144-triangle torus and a 168-triangle ellipsoid, both within that limit.

- [All primary comparisons plotted](shader-gate-effects.png)
- [800 MT/s pairs](800/pairs.csv) and [400 MT/s pairs](400/pairs.csv)
- [Additional mesh pairs](extra-mesh-800/pairs.csv) and [mesh generator](extra-mesh-800/make_extra_meshes.py)
- [800 MT/s run records](800/runs.csv), [400 MT/s run records](400/runs.csv) and [additional run records](extra-mesh-800/runs.csv)
- [800 MT/s raw logs](800/logs.zip), [400 MT/s raw logs](400/logs.zip), [additional logs](extra-mesh-800/logs.zip) and [stock mesh input checks](larger-800/logs.zip)
- [Observer checks](measurement-check.csv) and [reproduction commands](Reproduce.txt)
