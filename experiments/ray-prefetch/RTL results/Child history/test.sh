#!/usr/bin/env bash
# Unit only: bash test.sh. Include repeated-ray integration: bash test.sh <project src> <configured build/hw>
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d "${TMPDIR:-/tmp}/vx-rtu-history-XXXXXX")
compiler=${VERILATOR:-verilator}
export OBJCACHE=
echo "Work directory $work"
"$compiler" --version
"$compiler" --binary --timing --Mdir "$work/unit" --top-module history_unit_tb -j 4 \
    "$here/VX_rtu_child_history.sv" "$here/history_unit_tb.sv" > "$work/unit-build.log"
"$work/unit/Vhistory_unit_tb"
if [[ "$#" == 0 ]]; then exit 0; fi
src=$(realpath "$1")
cfg=$(realpath "$2")
mkdir -p "$work/src/hw"
cp -RL "$src/hw/rtl" "$work/src/hw/rtl"
(
    cd "$work/src"
    git apply --ignore-space-change "$here/../Early hints/parent-hints.patch"
    git apply --ignore-space-change "$here/history.patch"
)
cp "$here/../Early hints/parent_core_tb.sv" "$work/history_core_tb.sv"
(cd "$work"; git apply "$here/repeated-ray-fixture.patch")
rtl="$work/src/hw/rtl"
args=(--binary --timing -Wno-fatal --top-module history_core_tb --output-split 3000
      --Mdir "$work/core" -j "${JOBS:-4}" -DVX_CFG_XLEN=32 -DVX_CFG_EXT_RTU_ENABLE
      -DVX_CFG_RTU_TTP_ENABLE -DVX_CFG_RTU_TTP_BUDGET=1 -DVX_CFG_RTU_EARLY_HINT -DVX_CFG_RTU_CHILD_HISTORY
      "-I$cfg" "-I$rtl" "-I$rtl/libs" "-I$rtl/interfaces" "-I$rtl/fpu" "-I$rtl/rtu" "-I$rtl/mem"
      "-I$rtl/core" "-I$rtl/cache" "-I$src/hw/dpi")
if "$compiler" --version | grep -q '5.020'; then args+=(-fno-gate); fi
"$compiler" "${args[@]}" "$rtl/VX_gpu_pkg.sv" "$rtl/fpu/VX_fpu_pkg.sv" "$rtl/rtu/VX_rtu_pkg.sv" \
    "$work/history_core_tb.sv" > "$work/core-build.log" 2>&1 || { tail -45 "$work/core-build.log"; exit 1; }
for split in 0 1; do
    for mask in 0 1 2 4 8; do
        for latency in 8 32; do
            "$work/core/Vhistory_core_tb" "+split=$split" "+mask=$mask" "+latency=$latency"
        done
    done
done
