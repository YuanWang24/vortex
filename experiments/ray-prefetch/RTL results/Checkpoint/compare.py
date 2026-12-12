"""Verify matched RTL renders, then report kernel cycle counts and throughput."""
from pathlib import Path
import argparse
import csv
import re


def extract(log):
    def match(pattern):
        result = re.search(pattern, log, re.MULTILINE)
        if result is None:
            raise ValueError(f"Missing {pattern!r} in simulator log")
        return result.groups()

    scene, width, height, stride = match(r", (\w+), (\d+)x(\d+), row-stride (\d+)$")
    width, height, stride = int(width), int(height), int(stride)
    diff, mismatches, pixels = map(int, match(r"maxdiff=(\d+) mismatched=(\d+)/(\d+)"))
    if "PASSED!" not in log or (diff, mismatches, pixels) != (0, 0, width * height):
        raise ValueError("CPU image or ray count mismatch")
    hashes = re.findall(r"^([0-9a-f]{64})  .+\.ppm$", log, re.MULTILINE)
    if len(hashes) != 2 or hashes[0] != hashes[1]:
        raise ValueError("CPU and RTL output file hashes differ")
    instrs, cycles = map(int, match(r"PERF: instrs=(\d+), cycles=(\d+)"))
    return (scene, width, height, stride), (instrs, hashes[0], cycles)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, nargs="?", default=Path(__file__).resolve().parent)
    out = parser.parse_args().directory
    by_mode = {}
    kernel_hashes, rtl_hashes = set(), set()
    for mode in ("off", "fixed", "gated"):
        checksums = (out / f"build-{mode}.sha256").read_text().splitlines()
        rtl_hashes.add(checksums[0].split()[0])
        kernel_hashes.add(checksums[1].split()[0])
        by_mode[mode] = dict(extract(p.read_text()) for p in out.glob(f"gpu-{mode}-*.log"))
    assert len(rtl_hashes) == 3 and len(kernel_hashes) == 1, (rtl_hashes, kernel_hashes)
    expected = {("cube", 8, 8, 0), ("cone", 8, 8, 0), ("cone", 32, 24, 0), ("cone", 32, 24, 9)}
    assert all(set(records) == expected for records in by_mode.values())
    for records in by_mode.values():
        # Launch order may change shader work and cycle count, but not the image.
        assert records["cone", 32, 24, 0][1] == records["cone", 32, 24, 9][1]
    fields = "scene width height row_stride instrs image_sha256 off_cycles fixed_cycles gated_cycles gated_vs_fixed_speedup".split()
    with (out / "comparisons.csv").open("w", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fields)
        writer.writeheader()
        for key in sorted(expected):
            off, fixed, gated = (by_mode[m][key] for m in ("off", "fixed", "gated"))
            assert off[:2] == fixed[:2] == gated[:2]
            writer.writerow(dict(zip(fields, [*key, *off, fixed[2], gated[2], f"{fixed[2]/gated[2]:.8f}"])))


if __name__ == "__main__":
    main()
