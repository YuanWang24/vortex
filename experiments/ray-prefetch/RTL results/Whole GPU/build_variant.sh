#!/usr/bin/env bash
# Usage: pristine configured project-source path, new build directory, policy
set -euo pipefail
source_repo=$(realpath "${1:?Vortex project checkout with baseline TTP RTL and camera patch}")
work=$(realpath -m "${2:?new workspace for this policy}")
policy=${3:?checkpoint, buffer, early-buffer, or history}
results=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$work"
if [[ ! -d "$work/source" ]]; then
    mkdir "$work/source"
    cp -a "$source_repo/." "$work/source"
    cd "$work/source"
    case "$policy" in
        checkpoint) ;;
        buffer) git apply "$results/Return buffer/return-buffer.patch" ;;
        early-buffer|history)
            git apply "$results/Early hints/parent-hints.patch" "$results/Return buffer/return-buffer.patch"
            if [[ "$policy" == history ]]; then git apply "$results/Child history/history.patch"; fi
            ;;
        *) echo "Unknown policy: $policy" >&2; exit 1 ;;
    esac
fi
mkdir -p "$work/build"
cd "$work/build"
# All variants use the same unsigned equality; spell out the widening for
# the small 256-byte cache so the pinned Verilator's width check is clean.
flush="$work/source/hw/rtl/cache/VX_cache_flush.sv"
sed -i "s/if (counter == ((2/if (32'(counter) == ((2/" "$flush"
if [[ "$policy" == early-buffer || "$policy" == history ]]; then
    scheduler="$work/source/hw/rtl/rtu/VX_rtu_scheduler.sv"
    if ! grep -qF 'UNUSED_VAR (child_addr[' "$scheduler"; then
        sed -i '/wire \[ADDRW-1:0\] child_addr =/a\        `UNUSED_VAR (child_addr[RTU_LINE_SEL_BITS-1:0])' "$scheduler"
    fi
fi
if [[ ! -f config.mk ]]; then "$work/source/configure" --xlen=32 --tooldir="${VORTEX_TOOLS:?RV32 toolchain directory}"; fi
# RTL's default threshold is physical request capacity. Zero disables issue.
flags="-DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_RTU_BVH_WIDTH=4 -DVX_CFG_RTU_TTP_ENABLE -DVX_CFG_RTU_TTP_BUDGET=1 -DVX_CFG_RTCACHE_SIZE=256 -DVX_CFG_PLATFORM_MEMORY_DATA_RATE=800 -DPERF_ENABLE"
if [[ "$policy" != checkpoint ]]; then flags+=" -DVX_CFG_RTU_PF_BUFFER"; fi
if [[ "$policy" == early-buffer || "$policy" == history ]]; then flags+=" -DVX_CFG_RTU_EARLY_HINT"; fi
if [[ "$policy" == history ]]; then flags+=" -DVX_CFG_RTU_CHILD_HISTORY"; fi
echo "$flags"
make -s -j4 -C sw/runtime/stub
make -s -j4 -C sw/runtime/rtlsim "CONFIGS=$flags" "THREADS=${RTL_BUILD_JOBS:-5}" "VERILATOR_PATH=${VERILATOR_PATH:?Verilator installation}" OBJCACHE=
