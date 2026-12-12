#!/usr/bin/env bash
set -euo pipefail
repo=${1:?path to patched source}
build=${2:?separate validated 400 MT/s build}
study=$(cd "$(dirname "$0")/.." && pwd)
out="$study/validation-400/64x48"
python3 "$study/run.py" "$repo" "$build" "$out" --scenes cone crossed_screen_160 --fov 50 --width 64 --height 48 \
  --policies off checkpoint fixed2 b1-buf32 b2-buf32 demand-buf32 checkpoint-buf32 checkpoint-b2-buf32 fixed-generic32 fixed-generic32-b2 b1-buf32-gate b2-buf32-gate --jobs 5 --record-reference-differences
python3 "$study/summarize.py" "$out"
