# Checkpoint tests on Vortex RTL

These tests exercise the original traversal-stack prefetcher and its occupancy gate in compiled SystemVerilog. The source is the team's checkout at `ccbf1f105b07e22306510d229bb3f8db03771335` with the project checkpoint changes. We used the project-pinned Verilator 5.050 toolchain and a clean RV32 configuration.

## Controller and RT-core tests

The stack and admission controller passed the directed tests for lookahead depth, the bottom-level-stack boundary, per-context reset, demand priority, threshold enforcement, retry, a two-request budget, duplicate suppression and tagged returns.

The integrated RT-core fixture traversed four triangle leaves against an eight-cycle memory responder with periodic request backpressure. Both configurations returned closest geometry 0 at a ray distance of 1.0, issuing ten demand reads each. The demand-only build issued zero speculative reads. With one prefetch slot and occupancy threshold two, it issued two speculative reads. [Directed RTL output](directed.log)

## Whole-GPU tests

The full raycast application runs on Vortex's `rtlsim` backend. We use one core, four warps, four threads per warp, BVH4, a 4 KiB RT cache, and the default HBM2/Ramulator configuration. All three modes use the same RISC-V kernel. The settings are:

* **Off** disables stack prefetching.
* **Fixed** allows one outstanding prefetch, subject to demand priority and physical request-table capacity.
* **Gated** keeps that one-slot budget and permits prefetching when total request occupancy is less than two.

Cycles are the simulated GPU kernel's hardware counter, separate from elapsed simulator runtime. For a given frame and launch order, the cycle ratio `fixed / gated` gives gated throughput relative to the fixed policy. The gate threshold and 4 KiB RT cache match the project's archived RTL smoke-test settings. The early-hint/child-history SimX result used a different design and a 256 B RT cache.

| Whole-GPU workload | Off cycles | Fixed one-slot cycles | Gated one-slot cycles | Gated throughput vs. fixed |
|---|---:|---:|---:|---:|
| Cube, 8 × 8, raster | 17,420 | 17,378 | 17,378 | 0.000% |
| Cone, 8 × 8, raster | 36,192 | 36,039 | 36,039 | 0.000% |
| Cone, 32 × 24, raster | 239,509 | 239,437 | 240,888 | −0.602% |
| Cone, 32 × 24, dispersed | 374,856 | 374,128 | 374,110 | +0.005% |

All twelve renders matched the independent CPU framebuffer byte for byte. Every variant retired the same instruction count for the same scene, resolution and launch order. Three distinct RTL runtime hashes were recorded against one common GPU kernel hash. The gated 8 × 8 cube reproduced the archived 17,378 cycles and exact image checksum. On these workloads the original occupancy gate gave nearly identical throughput on three of four cases and a small slowdown on the 32 × 24 raster cone. [Matched counter data](comparisons.csv) · [Raw cube reproduction](gpu-gated-cube-8x8-stride0.log)

## Reproduction

From a configured RV32 build of `Final Project/vortex`, point `VERILATOR_PATH` to the Verilator 5.050 install root. Supply the Vortex toolchain and simulator dependencies as in the rest of the project. `run.sh` runs the directed tests, builds each whole-GPU configuration in turn, runs all four workloads, and writes the per-run counters and image hashes. Use a dedicated build tree and output directory.

```sh
bash run.sh "$vortex_source" "$rv32_build" "$output"
python3 compare.py "$output"
```

The comparator requires zero maximum RGB error and byte-for-byte agreement with the CPU image. It also checks matching instructions and images across modes, the same 32 × 24 image in both launch orders, and one shared shader hash across three RTL build hashes. [Reproduction driver](run.sh) · [Comparator](compare.py)
