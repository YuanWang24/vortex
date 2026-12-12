#!/usr/bin/env bash
set -euo pipefail
repo=${1:?source directory}
build=${2:?configured build directory}
out=${3:?output directory}
lookahead=$(cd "$(dirname "$0")/../Lookahead" && pwd)
scenes=(cube sphere cone cylinder crossed_screen_144 crossed_screen_160 panel_rack_144 panel_rack_160)
for mode in ${4:-0 1 2}; do
    unset VX_RTU_SECOND_CHANCE
    unset VX_RTU_PF_LRU
    if [[ "$mode" == 1 ]]; then export VX_RTU_SECOND_CHANCE=1; fi
    if [[ "$mode" == 2 ]]; then export VX_RTU_PF_LRU=1; fi
    python3 "$lookahead/run.py" "$repo" "$build" "$out/standard-$mode" --policies b1-buf32 --jobs 4 --scenes "${scenes[@]}"
    for w in 64 96; do
        python3 "$lookahead/run.py" "$repo" "$build" "$out/close-$w-$mode" --policies b1-buf32 --jobs 3 --record-reference-differences --fov 25 --width "$w" --height "$((w*3/4))" --scenes cone crossed_screen_160
    done
done
