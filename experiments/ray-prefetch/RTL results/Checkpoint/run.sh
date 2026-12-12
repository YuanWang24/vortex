#!/usr/bin/env bash
# Run from a configured, project-patched RV32 checkout. Arguments may be relative.
set -euo pipefail
repo=$(realpath "${1:?source checkout}")
build=$(realpath "${2:?configured build tree}")
mkdir -p "${3:?new output directory}"
out=$(realpath "$3")
here=$(cd "$(dirname "$0")" && pwd)
scratch=$(mktemp -d)
jobs=${JOBS:-4}
export OBJCACHE=${OBJCACHE-}
: "${VERILATOR_PATH:?set VERILATOR_PATH to the version 5.050 install root}"
export VORTEX_DRIVER=rtlsim
export LD_LIBRARY_PATH="$build/sw/runtime:${LD_LIBRARY_PATH:-}"

"$VERILATOR_PATH/bin/verilator" --version | tee "$out/directed.log"
for test in control core_off core_gated; do
    case "$test" in
        control) args=(check-control);;
        core_off) args=(check-core TTP_FLAGS=);;
        core_gated) args=(check-core);;
    esac
    make -C "$build/hw/unittest/rtu_core" JOBS="$jobs" "${args[@]}" > "$scratch/$test.log" 2>&1
    grep -F 'PASS' "$scratch/$test.log" | tee -a "$out/directed.log"
done
make -s -j"$jobs" -C "$build/sw/runtime/stub"
make -s -j"$jobs" -C "$build/sw/kernel"
app="$build/tests/raytracing/rt_raycast"
for mode in gated off fixed; do
    flags='-DVX_CFG_EXT_RTU_ENABLE -DVX_CFG_RTU_BVH_WIDTH=4 -DVX_CFG_RTCACHE_SIZE=4096'
    case "$mode" in
        gated) flags+=' -DVX_CFG_RTU_TTP_ENABLE -DVX_CFG_RTU_TTP_THRESHOLD=2';;
        fixed) flags+=' -DVX_CFG_RTU_TTP_ENABLE';;
    esac
    make -s -j"$jobs" -C "$app" CONFIGS="$flags" THREADS="$jobs" all runtime-rtlsim \
        > "$scratch/build-$mode.log" 2>&1
    sha256sum "$build/sw/runtime/librtlsim.so" "$app/kernel.vxbin" > "$out/build-$mode.sha256"
    wd="$scratch/$mode"
    mkdir "$wd"
    ln -s "$app/kernel.vxbin" "$wd/kernel.vxbin"
    for spec in 'cube 8 8 0' 'cone 8 8 0' 'cone 32 24 0' 'cone 32 24 9'; do
        read -r scene width height stride <<< "$spec"
        (
            cd "$wd"
            echo "Whole GPU $mode ($flags), $scene, ${width}x${height}, row-stride $stride"
            "$app/rt_raycast" -m "$repo/tests/regression/raycast/assets/$scene.obj" -w "$width" -h "$height" \
                --row-stride "$stride" -o "$scene.ppm"
            cmp "$scene.ppm" reference.ppm
            sha256sum "$scene.ppm" reference.ppm
        ) > "$out/gpu-$mode-$scene-${width}x${height}-stride$stride.log" 2>&1
    done
done
python3 "$here/compare.py" "$out"
