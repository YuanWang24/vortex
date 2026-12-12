#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
build=$(mktemp -d "${TMPDIR:-/tmp}/vx-rtu-buffer-XXXXXX")
verilator_bin=${VERILATOR:-verilator}
"$verilator_bin" --version
"$verilator_bin" --binary --timing --top-module return_buffer_tb --Mdir "$build" -j 4 \
    "$here/VX_rtu_prefetch_buffer.sv" "$here/return_buffer_tb.sv" > "$build/build.log"
"$build/Vreturn_buffer_tb"
