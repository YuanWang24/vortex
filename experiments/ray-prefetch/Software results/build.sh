#!/usr/bin/env bash
# Base is the camera-enabled project checkout used by the full GPU RTL study.
set -euo pipefail
source_repo=$(realpath "${1:?camera-enabled checkpoint sources}")
work=$(realpath -m "${2:?empty application build directory}")
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$work"
if [[ ! -e "$work/source" ]]; then
    mkdir -p "$work/source"
    cp -a "$source_repo/." "$work/source"
    (cd "$work/source" && git apply "$here/software.patch")
fi
mkdir -p "$work/build"
cd "$work/build"
if [[ ! -f config.mk ]]; then "$work/source/configure" --xlen=32 --tooldir="${VORTEX_TOOLS:?RV32 toolchain directory}"; fi
flags='-DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_RTU_BVH_WIDTH=4 -DVX_CFG_RTU_TTP_ENABLE -DVX_CFG_RTU_TTP_BUDGET=1 -DVX_CFG_RTU_TTP_THRESHOLD=0 -DVX_CFG_RTCACHE_SIZE=256 -DVX_CFG_PLATFORM_MEMORY_DATA_RATE=800 -DPERF_ENABLE'
make -s -j4 -C sw/runtime/stub
make -s -j4 -C sw/kernel
app=tests/raytracing/rt_raycast
make -s -j4 -C "$app" "CONFIGS=$flags" all
mkdir -p "$app-tile"
cp "$app/Makefile" "$app-tile/Makefile"
make -s -j4 -C "$app-tile" "CONFIGS=$flags -DRT_RAYCAST_TILE4" kernel.vxbin
cp "$app-tile/kernel.vxbin" "$app/kernel-tile4.vxbin"
mkdir -p "$app-static"
cp "$app/Makefile" "$app-static/Makefile"
make -s -j4 -C "$app-static" "CONFIGS=$flags -DRT_RAYCAST_STATIC_RASTER" kernel.vxbin
cp "$app-static/kernel.vxbin" "$app/kernel-raster.vxbin"
sha256sum "$app/kernel.vxbin" "$app/kernel-tile4.vxbin" "$app/kernel-raster.vxbin"
