#!/usr/bin/env bash
set -euo pipefail
repo=${1:?path to checkout containing the final early-lookahead and camera patches}
build=${2:?separate WSL build directory, outside the source checkout}
study=$(cd "$(dirname "$0")/.." && pwd)
out="$study/validation-400"
mkdir -p "$build"
cd "$build"
if test ! -f config.mk; then "$repo/configure" --xlen=32 --tooldir="${VORTEX_TOOLS:?RV32 toolchain}"; fi
configs="-DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_RTU_BVH_WIDTH=4 -DVX_CFG_RTCACHE_SIZE=256 -DVX_CFG_PLATFORM_MEMORY_DATA_RATE=400 -DPERF_ENABLE"
make -s -j6 -C sw/runtime/stub
make -s -j6 -C sw/kernel
make -s -j6 -C tests/raytracing/rt_raycast "CONFIGS=$configs" runtime-simx all
policies=(off checkpoint fixed2 b1-buf32 b2-buf32 demand-buf32 checkpoint-buf32 checkpoint-b2-buf32 fixed-generic32 fixed-generic32-b2 b1-buf32-gate b2-buf32-gate)
python3 "$study/run.py" "$repo" "$build" "$out" --scenes cube cone cylinder sphere crossed_screen_144 crossed_screen_160 --fov 50 --policies "${policies[@]}" --jobs 6
python3 "$study/summarize.py" "$out"
