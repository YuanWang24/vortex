# Ray-traversal prefetching on Vortex

Haoran Li and Yuan Wang · UCLA CS 254A

| Project material | PDF | Editable file |
|---|---|---|
| Four-page submission report | [Submission PDF](Final%20submission/Ray-traversal%20prefetching%20on%20Vortex%20-%204-page%20report.pdf) | [Word](Final%20submission/Ray-traversal%20prefetching%20on%20Vortex%20-%204-page%20report.docx) |
| Full research report | [Full PDF](Final%20submission/Ray-traversal%20prefetching%20on%20Vortex.pdf) | [Word](Final%20submission/Ray-traversal%20prefetching%20on%20Vortex.docx) |
| Final slides | [Slides PDF](Final%20submission/Ray-Traversal%20Prefetching%20on%20Vortex%20-%20Slides.pdf) | [PowerPoint](Final%20submission/Ray-Traversal%20Prefetching%20on%20Vortex%20-%20Slides.pptx) |

The course project asks when the Vortex ray-tracing unit should admit a speculative read. We reproduced the traversal-stack hint mechanism and tested an occupancy gate against fixed budgets. Across 32 matched SimX settings, allowing one outstanding stack prefetch improved throughput by 0.25% over disabling prefetching. Adding a strict occupancy gate to the one-slot design issued 4.25% fewer prefetches and reduced geometric-mean kernel cycles by 0.022%. That result motivated two changes to the RT unit. It could issue a useful request earlier and keep the returned node available for the ray. [Original TTP paper](https://arxiv.org/abs/2605.16253) · [Admission experiment](SimX%20results/Whole-system%20experiment.md)

The software study asks a narrower follow-up on the same hardware. A different memory layout changes how many cache lines hold a BVH node. A different pixel order changes how soon nearby rays may reuse that node. These are application-level extensions to the course proposal. Their comparisons preserve the rays, geometry, and output image. Timing covers the GPU kernel. Host construction and upload are outside the measured interval. The throughput ratio is baseline kernel cycles divided by candidate kernel cycles for the same image.

## Main findings

| Comparison | Workloads | Geometric-mean throughput gain |
|---|---|---:|
| Final hardware design vs. stack-pop checkpoint, original renderer | Eight meshes × raster and dispersed ray orders | +8.15% in SimX, +12.93% in RTL |
| Final RTL with fully aligned records vs. checkpoint RTL with packed records, keeping both original ray orders | The same 16 matched settings | +21.07% |
| Fully aligned records and 4×4 tiles vs. packed raster rendering on the same final RTL | Eight meshes, standard view | +11.00% |
| Final RTL with aligned tiles vs. checkpoint RTL with packed raster | Same eight meshes, paired directly | +28.75% |

Full alignment increased the geometric-mean size of the serialized trees by 9.99%. With packed records held fixed, tiling improved throughput by 3.71% over the general raster shader and by 1.90% over a dedicated raster shader. The 16-setting hardware comparison and the eight-setting joint comparison use different sets of workloads. [Hardware evidence](RTL%20results/Results.md) · [Software factorial](Software%20results/layout-order-grid.csv) · [Direct joint comparison](Software%20results/hardware-order.csv)

### What each hardware change contributed

The same 16 RTL scene/order settings, one speculative slot and identical kernel binary were used for every row. The step and total columns use different denominators. The ratios compound.

| Change | Why it can save cycles | Gain over preceding row or checkpoint | Gain over stack checkpoint |
|---|---|---:|---:|
| Add a 2 KiB return buffer to the stack prefetcher | A demand can read a returned line locally or join a prefetch already in flight. | +7.31% | +7.31% |
| Also generate child hints when the parent is decoded | The memory read can overlap the box tests that decide whether the child is needed. | +4.33% | +11.96% |
| Also prioritize the child selected on the last visit to that parent | Under a one-request budget, a useful guess can get the first available slot. | +0.87% | +12.93% |

The 2 KiB buffer adds capacity beyond the regular 256 B RT cache. The next two comparisons hold that capacity fixed. For software, across eight raster-origin scenes on the final RTL, full alignment alone gained 7.75%. Tiled launch added 3.02% over the aligned general raster renderer, or 1.29% over an aligned raster shader with the optional row-order branch compiled out. [Hardware cycle table](RTL%20results/Whole%20GPU/comparisons.csv) · [Specialized renderer controls](Software%20results/standard/order_control_summary.csv)

## Implementation

| Component | Where to look |
|---|---|
| Stack-pop hints, one-slot budget, occupancy gating and demand priority | [Stack scanner](../../hw/rtl/rtu/VX_rtu_prefetch_walk.sv), [issue controller](../../hw/rtl/rtu/VX_rtu_prefetch_issue.sv) |
| Early child addresses from decoded parents, selected by static order or past descents | [RTL scheduler](../../hw/rtl/rtu/VX_rtu_scheduler.sv), [64-entry child table](../../hw/rtl/rtu/VX_rtu_child_history.sv) |
| 32 × 64-byte prefetch return buffer, demand forwarding and in-flight matching | [Return buffer](../../hw/rtl/rtu/VX_rtu_prefetch_buffer.sv), [RT-core integration](../../hw/rtl/rtu/VX_rtu_core.sv) |
| SimX walker, scheduling, prefetch storage and memory instrumentation | [Walker](../../sim/simx/rtu/rtu_walker.cpp), [RT core](../../sim/simx/rtu/rtu_core.cpp), [RT memory](../../sim/simx/rtu/rtu_memory.cpp) |
| Record alignment and launch order | [Host scene builder](../../tests/raytracing/rt_raycast/main.cpp), [ray kernel](../../tests/raytracing/rt_raycast/kernel.cpp), [build targets](../../tests/raytracing/rt_raycast/Makefile) |

## Results and reproduction

| Question | Data, methods and rerun instructions |
|---|---|
| Does queue occupancy justify suppressing a speculative read? | [32 comparison settings](SimX%20results/Whole-system%20experiment.md), [concurrent shader traffic](SimX%20results/Shader%20contention/Results.md), [RTL gate controls](RTL%20results/Checkpoint/README.md) |
| Which changes improved whole-kernel throughput in SimX? | [Prefetch timing, space controls and validation](SimX%20results/Traversal%20speedup/Lookahead/README.md), [child history](SimX%20results/Traversal%20speedup/Child%20history/Results.md) |
| Which alternative designs were tested? | [Layout and pruning](SimX%20results/Traversal%20speedup/Stack%20and%20layout/Results.md), [replacement](SimX%20results/Traversal%20speedup/Return%20buffer/Results.md), [ranked hints](SimX%20results/Traversal%20speedup/Ranked%20priority/Results.md), [larger caches and reuse storage](SimX%20results/Traversal%20speedup/Reuse/Results.md), [combined layout and early hints](SimX%20results/Traversal%20speedup/Composed/Results.md) |
| Does the hardware perform the same traversal correctly and finish earlier? | [Directed Verilator and whole-GPU results](RTL%20results/Results.md), [per-workload counts](RTL%20results/Whole%20GPU/comparisons.csv) |
| What do record alignment and ray order add on fixed RTL? | [Software experiments](Software%20results/), [eight-scene hardware and order comparison](Software%20results/hardware-order.csv) |

The original team simulator is [commit ccbf1f1](https://github.com/YuanWang24/vortex/commit/ccbf1f105b07e22306510d229bb3f8db03771335). In this repository, commit `b4a9903` captures the hardware stack-prefetch and admission checkpoint. Commit `23225f4` integrates the early hints, storage, predictor and renderer. The archived experiment directories retain the frozen patches that produced each comparison. Their patch-based drivers start from `b4a9903`, plus the camera patch when specified. Historical alternatives such as stack-distance pruning or replacement policies can be reconstructed individually with the corresponding study's patch and instructions.

### Build and run the integrated design

Use a fresh Linux RV32 build and the external dependencies in the [Vortex setup guide](../../docs/install_vortex.md). Set `VORTEX_TOOLS` to the RISC-V toolchain and `VERILATOR_PATH` to the Verilator 5.050 installation. The following commands start at the repository root. The hardware flags reproduce the final RTL configuration with one speculative request, a 256-byte RT cache and 800 MT/s memory. The RTL occupancy threshold defaults to physical request capacity.

```sh
repo=$PWD
mkdir -p build-ray && cd build-ray
"$repo/configure" --xlen=32 --tooldir="$VORTEX_TOOLS"
make -C sw/runtime/stub -j4
make -C sw/kernel -j4
base='-DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_RTU_BVH_WIDTH=4 -DVX_CFG_RTU_TTP_ENABLE -DVX_CFG_RTU_TTP_BUDGET=1 -DVX_CFG_RTCACHE_SIZE=256 -DVX_CFG_PLATFORM_MEMORY_DATA_RATE=800 -DPERF_ENABLE'
rtl="$base -DVX_CFG_RTU_PF_BUFFER -DVX_CFG_RTU_EARLY_HINT -DVX_CFG_RTU_CHILD_HISTORY"
make -C sw/runtime/rtlsim -j4 CONFIGS="$rtl" VERILATOR_PATH="$VERILATOR_PATH"
make -C tests/raytracing/rt_raycast -j4 CONFIGS="$base" all
export LD_LIBRARY_PATH="$PWD/sw/runtime${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
export VORTEX_DRIVER=rtlsim VORTEX_PROFILING=15 VORTEX_DRAM_MODEL=ramulator
cd tests/raytracing/rt_raycast
./rt_raycast -m "$repo/tests/regression/raycast/assets/cube.obj" -w 32 -h 24 --layout packed
./rt_raycast -m "$repo/tests/regression/raycast/assets/cube.obj" -w 32 -h 24 --layout top2 --tile4
```

The application also accepts `--layout aligned` for full-record alignment, `--row-stride 9` for the dispersed order, and `--static-raster` for a specialized raster kernel that removes the runtime row-order branch. The comparison drivers run each workload on a fresh simulated device, capture its counters, and compare the entire framebuffer with a CPU reference. This design assumes immutable scene data until the device is reset.

For the hardware design comparison, running `python3 compare.py` in [RTL results/Whole GPU](RTL%20results/Whole%20GPU/) checks all 84 saved logs and regenerates the joined cycle table. In [Software results](Software%20results/), `python3 verify_renders.py` checks all 125 software experiments. Run `python3 layout_order_grid.py` and `python3 compare_hardware.py` there to regenerate the layout matrix and hardware/renderer comparisons.

The final build separately compiled the raster, dedicated raster and tiled shader binaries through the raycast Makefile. All three matched the measured binaries by SHA-256. Five additional 32×24 cube runs exercised the integrated simulator and RTL implementations and matched the CPU reference. [Build checks and hashes](Software%20results/Integrated%20build/)
