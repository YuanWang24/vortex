# Whole-GPU RTL raycast

This study runs the RV32 raycast kernel on Verilator's compiled Vortex SystemVerilog model. Each run opens a fresh simulated device, renders a static read-only BVH, compares its complete output image with the CPU reference, and reads the GPU's instruction and cycle counters. Simulation wall-clock time is excluded from the comparison.

| Build | Candidate addresses | Returned prefetch data | Child order |
|---|---|---|---|
| `checkpoint` | Existing stack-pop scanner | Standard RT cache path | Original |
| `buffer` | Existing stack-pop scanner | Additional 32-line FIFO and in-flight forwarding | Original |
| `early-buffer` | Stack scanner and decoded parent | Same FIFO and forwarding | Fixed |
| `history` | Stack scanner and decoded parent | Same FIFO and forwarding | Prior selected child at a tagged parent |

The four variants use one pending prefetch, the same 16-address candidate queue, the same 256 B RT cache and 800 MT/s memory configuration. The RTL admission threshold defaults to physical capacity. In this RTL, setting the threshold to zero would suppress all speculative reads. Models use the same RV32 kernel binary and one common host executable, with an independently built RTL runtime selected by shared-library path.

The RTL experiment implements the parent-derived hints, buffer and causal per-parent history. Its static mode offers up to two nonempty physical slots among child slots 0 and 1 as their box tests enter the pipeline, after assembling the parent. History can put a different valid child first; box tests still run in their usual order. Stack hints take priority when both hint sources contend. The SimX implementation also offered scene-header, triangle-leaf payload and post-box-test ranked hints and used a different modeled candidate-dispatch schedule. Its previously measured 8.15% and the RTL results correspond to different implementations.

The RTL buffer assumes an immutable scene until reset. There is no general cache-coherence or scene-update protocol for this experimental buffer. A synthesized clock rate, FPGA execution, area, and power are outside the measured quantities.

## Reproduce

Start from the course Vortex source with the checkpoint stack-prefetch RTL and the archived [host-only field-of-view patch](../../SimX%20results/Traversal%20speedup/Lookahead/camera.patch) already applied. Use a source directory without in-tree build products. Set `VORTEX_TOOLS`, `THIRD_PARTY_DIR`, and `VERILATOR_PATH` to the RV32 toolchain, built Vortex third-party dependencies and Verilator 5.050 installation. Use Linux build paths without spaces.

1. Build the raycast host and `kernel.vxbin` **once** using the RV32 configuration in the [project instructions](../../README.md). Point `app` at its configured `tests/raytracing/rt_raycast` build directory.
2. From this study directory, run the following for each policy in the table. Supply a fresh `work` directory for each policy. The script creates an independent source and build directory and applies that policy's RTL patches.

   ```sh
   bash build_variant.sh "$pristine_source" "$work" "$policy"
   for suite in smoke standard close; do
       python3 run_cases.py "$app" "$work/build/sw/runtime" "$stock_assets" "$generated_scenes" "./$policy" --suite "$suite"
   done
   ```

   The stock OBJ inputs are in `tests/regression/raycast/assets` in the checkout. The four generated workload files are [in the earlier scene study](../../SimX%20results/Traversal%20speedup/Scenes).

3. Run `python3 compare.py` in this directory. It checks GPU and CPU image hashes, instruction counts, workload coverage and the common kernel binary hash before producing `comparisons.csv`. The reported throughput ratio is checkpoint cycles divided by candidate cycles for each fixed image. Each scene and ray order has equal weight in the standard geometric mean.
