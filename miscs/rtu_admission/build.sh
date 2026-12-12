#!/usr/bin/env bash
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
root=$(cd "$here/../.." && pwd)
build=${1:?"usage: bash build.sh BUILD_DIR"}
mkdir -p "$build"
export XLEN=32
python3 "$root/ci/gen_config.py" --config "$root/VX_config.toml" --format cpp --output "$build/VX_config.h"
python3 "$root/ci/gen_config.py" --config "$root/VX_types.toml" --format cpp --resolved --output "$build/VX_types.h"
sx="$root/sim/simx"
incs=("$build" "$root/sim/common" "$root/sw/common" "$root/sw/runtime/include" "$root/third_party" "$sx" "$sx/mem" "$sx/amo" "$sx/rtu")
flags=(-std=c++17 -O2 -DNDEBUG -pthread -DVX_CFG_XLEN=32 -DVX_CFG_XLEN_32 -DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_NUM_THREADS=4 -DVX_CFG_RTU_NUM_CTX=8 -DVX_CFG_RTU_NUM_SLOTS=2)
for dir in "${incs[@]}"; do flags+=("-I$dir"); done
sources=("$here/bench.cpp" "$sx/mem/cache.cpp" "$sx/amo/amo_unit.cpp" "$root/sw/common/util.cpp" "$root/sim/common/mem.cpp")
for unit in core walker memory classifier isect raylog; do sources+=("$sx/rtu/rtu_$unit.cpp"); done
objects=()
jobs=()
for src in "${sources[@]}"; do
  obj="$build/$(basename "${src%.cpp}").o"
  objects+=("$obj")
  "${CXX:-g++}" "${flags[@]}" -c "$src" -o "$obj" &
  jobs+=("$!")
  if (( ${#jobs[@]} == 4 )); then
    for pid in "${jobs[@]}"; do wait "$pid"; done
    jobs=()
  fi
done
for pid in "${jobs[@]}"; do wait "$pid"; done
"${CXX:-g++}" -pthread "${objects[@]}" -o "$build/rtu_admission"
