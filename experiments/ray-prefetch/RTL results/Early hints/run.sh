#!/usr/bin/env bash
# Usage: run.sh /path/to/checkpoint/vortex /path/to/configured/build/hw /empty/work/dir
# Optional fourth argument selects one build, e.g. parent-buffer.
set -eu -o pipefail
src=$(realpath "$1")
cfg=$(realpath "$2")
work=$(realpath -m "$3")
mode=${4:-all}
here=$(cd "$(dirname "$0")" && pwd)
mkdir -p "$work"
if [[ ! -f "$work/src/.early-fixture-source" ]]; then
    test ! -e "$work/src"
    mkdir -p "$work/src/hw"
    cp -RL "$src/hw/rtl" "$work/src/hw/rtl"
    (cd "$work/src"; git apply --ignore-space-change "$here/parent-hints.patch" "$here/../Return buffer/return-buffer.patch")
    touch "$work/src/.early-fixture-source"
fi
rtl="$work/src/hw/rtl"
export OBJCACHE=
compiler=${VERILATOR:-verilator}
args=("--binary" "--timing" "-Wno-fatal" "--top-module" "parent_core_tb"
      "--output-split" "3000" "-j" "${JOBS:-4}" "-DVX_CFG_XLEN=32"
      "-DVX_CFG_EXT_RTU_ENABLE" "-DVX_CFG_RTU_TTP_ENABLE" "-DVX_CFG_RTU_TTP_BUDGET=1"
      "-I$cfg" "-I$rtl" "-I$rtl/libs" "-I$rtl/interfaces" "-I$rtl/fpu" "-I$rtl/rtu"
      "-I$rtl/mem" "-I$rtl/core" "-I$rtl/cache" "-I$src/hw/dpi")
if "$compiler" --version | grep -q '5.020'; then args+=(-fno-gate); fi
for policy in stack parent stack-buffer parent-buffer; do
    [[ "$mode" == all || "$mode" == "$policy" ]] || continue
    flags=()
    if [[ "$policy" == parent* ]]; then flags+=(-DVX_CFG_RTU_EARLY_HINT); fi
    if [[ "$policy" == *-buffer ]]; then flags+=(-DVX_CFG_RTU_PF_BUFFER); fi
    echo "Building $policy in $work"
    "$compiler" "${args[@]}" "${flags[@]}" --Mdir "$work/$policy" "$rtl/VX_gpu_pkg.sv" \
       "$rtl/fpu/VX_fpu_pkg.sv" "$rtl/rtu/VX_rtu_pkg.sv" "$here/parent_core_tb.sv" >"$work/$policy.build.log" 2>&1 || { tail -30 "$work/$policy.build.log"; exit 1; }
    : >"$work/$policy.log"
    for latency in 8 32 64; do
        for split in 0 1; do
            for mask in 15 12 0; do
                "$work/$policy/Vparent_core_tb" "+latency=$latency" "+split=$split" "+mask=$mask" >>"$work/$policy.log" || { tail -10 "$work/$policy.log"; exit 1; }
            done
        done
    done
    echo "$policy: $(grep -c '^PASS ' "$work/$policy.log") RT-core cases passed"
done
