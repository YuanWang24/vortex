# Software experiments on the Vortex ray-tracing unit

These experiments change the raycast application while keeping the compiled GPU RTL fixed. Every run renders one full image on Verilator, reads GPU cycles and RT-cache counters, and independently renders the same image on the CPU. Each speedup divides the cycles for the baseline frame by the cycles for the comparison frame. Geometric means give equal weight to each scene.

Timing measures active GPU cycles for the raycast kernel. Host BVH construction, upload time and offline simulation wall time are outside that metric.

## Results on the eight standard scenes

**Full node alignment and 4×4 ray tiles increased throughput by 11.00% on the final RTL** compared with the original packed, raster-order application on that same RTL. All eight scenes finished sooner. Combining these software changes with the hardware changes increased throughput by **28.75%** against the original checkpoint RTL running the original application. Across scenes the combined improvement ranged from 19.55% to 42.93%. [Hardware and software comparisons](hardware-order.csv)

| Software on the same final RTL | Geometric mean gain over packed raster | Range across eight scenes | BVH bytes relative to packed, geometric mean |
|---|---:|---:|---:|
| Align top two internal levels, raster | 1.09% | 0.74–1.85% | +2.98% |
| Align every node, raster | 7.75% | 2.04–13.80% | +9.99% |
| Packed nodes, 4×4 tiles | 3.71% | 0.78–8.68% | Same |
| Align top two internal levels, 4×4 tiles | 4.29% | 1.49–8.54% | +2.98% |
| Align every node, 4×4 tiles | **11.00%** | **7.53–15.39%** | **+9.99%** |

The combined software changes reduced total reads reaching the RT cache from 52,202 to 39,485 and total read misses from 27,482 to 25,692. The ray, hit, bounding-box test and triangle test counts matched for each scene. The largest software gain occurred on Crossed Screen 160, which improved from 628,409 to 544,614 cycles. [Per-scene measurements](standard/comparisons.csv)

Across all 72 combinations of three layouts, three ray orders and eight scenes, full alignment improved throughput by 7.75% with raster order, 7.03% with tiles and 6.66% with dispersed rays, each against packed nodes in the same ray order. The corresponding gains from aligning only the top two levels were 1.09%, 0.55% and 0.87%. [Full matrix](layout-order-grid.csv) · [Individual frames](layout-order-runs.csv)

Removing the optional stride branch from packed raster alone increased throughput by 1.78%. Comparing tiled execution with that dedicated raster kernel gave another 1.90% geometric mean gain. Tiling won on six of eight scenes against the dedicated kernel. With all nodes aligned, this matched comparison gave a 1.29% gain, again on six scenes. [Specialization controls](standard/order_control_summary.csv)

All three boundary images matched the CPU byte for byte in every tested configuration. Tiling can still cost cycles on short, partial tiles. The 7×5 cube took 13,142 packed-tile cycles versus 10,567 packed-raster cycles. [Boundary case](edges/7x5/comparisons.csv)

## Transfer to a closer camera

The camera moves from a 50° field of view at 32×24 to a 25° field of view at 64×48. The two parameters change together in this test. Full alignment carried over on both scenes. The best shared software choice at this camera setting was **full alignment with raster order**, averaging 14.88% higher throughput than packed raster. [Close-up measurements](close/comparisons.csv)

| Close-up scene | Packed raster cycles | Aligned raster cycles | Aligned raster gain | Aligned tile cycles | Aligned tile gain |
|---|---:|---:|---:|---:|---:|
| Cone | 1,830,497 | 1,676,235 | 9.20% | 1,675,776 | 9.23% |
| Cylinder | 1,837,057 | 1,520,208 | 20.84% | 1,569,727 | 17.03% |

With packed nodes, tiling alone gained 0.32% on the close cone and lost 1.53% on the close cylinder. The close cone also illustrates why misses and time must be reported separately. After alignment, changing from raster to tiling lowered its RT-cache misses from 13,953 to 9,764, while throughput increased only 0.027%.

## Layout and ray order

The host serializes a four-way bounding-volume hierarchy (BVH). Internal nodes occupy 64 bytes and leaves occupy 56 bytes. A 16-byte scene header precedes the nodes. The original packed layout writes them consecutively. The selective layout (`top2`) aligns the root and its internal children to 64-byte boundaries. Full alignment (`aligned`) aligns every node. All layouts use the same tree, primitive order, child pointers expressed as relocated offsets, and triangles. The size counter includes both the header and padding.

The original GPU kernel assigns neighboring threads pixels from one raster row and optionally rotates the row within each column. Setting the row stride to zero gives ordinary raster order. Setting it to nine produces dispersed rays while covering the same pixels. The tile kernel assigns four consecutive four-thread groups to the rows of a 4×4 tile. It discards out-of-range coordinates on partial tiles. The dedicated raster control compiles out the optional stride branch, like the tile kernel. Its comparison with the tile kernel addresses how much the tile implementation gains after removing general-purpose dispatch overhead. The two specialized kernels still perform different coordinate calculations.

## Test matrix

| Output | Hardware | Workloads | Software configurations |
|---|---|---|---|
| [Standard](standard/runs.csv) | Final parent hints, return buffer and child history | 8 scenes, 32×24, 50° vertical field of view | Raster and tile on each of the three layouts, plus packed dispersed |
| [Raster controls](static/runs.csv) | Same final RTL | Same 8 scenes, 32×24, 50° | Dedicated packed and fully aligned raster kernels |
| [Close-up](close/runs.csv) | Same final RTL | Cone and cylinder, 64×48, 25° | Raster and tile on each of the three layouts |
| [Checkpoint](checkpoint/runs.csv) | Original stack-hint RTL | Same 8 scenes, 32×24, 50° | Packed raster and packed tile |
| [Image boundaries](edges) | Final RTL | Cube, 1×1, 7×5 and 31×23 | Packed raster, packed tile and top-two tile |
| [Dispersed layout controls](dispersed/runs.csv) | Final RTL | Same 8 scenes, 32×24, 50° | Dispersed rays with selectively aligned and fully aligned nodes |

The eight scenes comprise four original meshes (cube, cone, cylinder and sphere) and four generated meshes (crossed screen and panel rack, each at 144 and 160 triangles). Each output directory includes the individual simulator logs. The CSV stores raw cycles and instructions, RT-cache requests and misses, serialized BVH bytes, ray and hit counts, maximum channel error, and SHA-256 hashes of the GPU image, CPU reference and GPU program. The boundary suite also checks the GPU ray counter against the exact image pixel count.

All 125 frames in this matrix matched their CPU references byte for byte. The original raster and dispersed runs reproduced all 16 corresponding archived measurements, including GPU cycles, retired instructions, image hashes and GPU program hashes.

The RT cache counters count reads reaching the cache and its read misses. The return buffer can satisfy a demand before the cache sees it. Consequently, these counters combine the demand and speculative requests that reach the cache.

## Reproduction

The [software patch](software.patch) is cumulative. Its base is the checkpoint application with the [camera patch](../SimX%20results/Traversal%20speedup/Lookahead/camera.patch). The current project checkout also contains the integrated application. The [incremental static-control patch](static-control-increment.patch) is for the intermediate revision that already contains tile ordering and alignment.

A clean build through the integrated project Makefile reproduced the three GPU program hashes below. [Build and smoke-test records](Integrated%20build)

Use Linux, the project RV32 compiler, the prebuilt Vortex third-party dependencies and Verilator 5.050. The [hardware build instructions](../RTL%20results/Whole%20GPU/README.md) produce a checkpoint and final `history` runtime. All tests here use one core, four warps, four threads per warp, 256-byte RT cache, one pending prefetch and 800 MT/s Ramulator memory. A fresh simulated device and process are created for each frame.

```sh
# Run from the Software results folder. Set these paths for your installation.
export VORTEX_TOOLS=/path/to/rv32/toolchain
export THIRD_PARTY_DIR=/path/to/built/vortex/third_party
source_repo=/path/to/camera-enabled-checkpoint
work=/path/to/empty/software-build
bash build.sh "$source_repo" "$work"
app="$work/build/tests/raytracing/rt_raycast"
history=/path/to/history/build/sw/runtime
checkpoint=/path/to/checkpoint/build/sw/runtime
stock="$source_repo/tests/regression/raycast/assets"
generated="../SimX results/Traversal speedup/Scenes"

python3 run.py "$app" "$history" "$stock" "$generated" standard
python3 run.py "$app" "$history" "$stock" "$generated" static --policies packed-static aligned-static
python3 summarize.py standard --supplement static/runs.csv --archive "../RTL results/Whole GPU/history/standard.csv"
python3 run.py "$app" "$history" "$stock" "$generated" close --width 64 --height 48 --fov 25 \
    --scenes cone cylinder --policies packed-raster top2-raster aligned-raster packed-tile top2-tile aligned-tile
python3 summarize.py close
python3 run.py "$app" "$checkpoint" "$stock" "$generated" checkpoint --policies packed-raster packed-tile
python3 run.py "$app" "$history" "$stock" "$generated" dispersed --policies top2-dispersed aligned-dispersed
python3 compare_hardware.py
python3 layout_order_grid.py
for size in 1x1 7x5 31x23; do
    python3 run.py "$app" "$history" "$stock" "$generated" "edges/$size" \
        --width "${size%x*}" --height "${size#*x}" --scenes cube --policies packed-raster packed-tile top2-tile
done
```

| Binary in measured runs | SHA-256 |
|---|---|
| Original GPU raster/dispersed | `1df8ace82cf38ac9ba2785ae62c8a547b62b5083c4784d5432541d6ca1160aa1` |
| GPU 4×4 tile | `4b8f0304eb8c27a511ba18f95b49368d702ff54d2fc63314a3f61fe1721e6caa` |
| GPU dedicated raster | `1c723391c11c2534ea45a7369c1270c0c366cbb52b008704b8420f7ad91534ff` |
| Final Verilated GPU model (`librtlsim.so`) | `47b86b09dde1793d9ae6041cc0260b3a9f90ea9917957638b3d888668e15337c` |
| Checkpoint Verilated GPU model (`librtlsim.so`) | `c884876537f22e1913eb5885499ea6dab260ca325edfd64eddf4c375a8213ca7` |
