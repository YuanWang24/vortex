"""Generate an isolated extension of the original benchmark and build it in WSL."""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise RuntimeError(f"Expected one original code block: {old}")
    return text.replace(old, new)


def source_variant(text):
    text = replace_once(text, "argc != 5", "argc != 7")
    text = replace_once(text, "CACHE_BYTES LINE_INTERVAL", "CACHE_BYTES LINE_INTERVAL STREAM_LINES RELEASE_PERIOD")
    text = replace_once(text, "  const auto tris =", """  const uint64_t stream_lines = std::stoull(argv[5]);
  const uint64_t release_period = std::stoull(argv[6]);
  if (!release_period) throw std::runtime_error("invalid stream release period");
  const auto tris =""")
    text = replace_once(text, "  while (checked < kRays) {", """  // Streaming reads model distinct, cold 64-byte lines from an independent client.
  // Arrival i occurs at i * release_period. Delayed arrivals in its FIFO accumulate.
  uint64_t stream_sent = 0, stream_returned = 0;
  uint64_t ray_done = 0, stream_done = 0, contested = 0, stream_queue_cycles = 0;
  bool last_was_stream = false;
  std::deque<uint64_t> stream_response;
  while (checked < kRays || stream_returned < stream_lines) {""")
    text = replace_once(text, "    if (now >= next_line && !miss.empty()) {", """    const bool stream_ready = stream_sent < stream_lines && stream_sent * release_period <= now;
    const bool rt_ready = !miss.empty();
    if (now >= next_line && stream_ready && rt_ready) ++contested;
    if (now >= next_line && stream_ready && (!rt_ready || !last_was_stream)) {
      stream_queue_cycles += now - stream_sent * release_period;
      ++stream_sent;
      stream_response.push_back(now + kResponseLatency);
      next_line = now + interval;
      last_was_stream = true;
    } else if (now >= next_line && rt_ready) {
      last_was_stream = false;""")
    text = replace_once(text, "    auto& fill =", """    if (!stream_response.empty() && stream_response.front() <= now) {
      stream_response.pop_front();
      if (++stream_returned == stream_lines) stream_done = now;
    }
    auto& fill =""")
    text = replace_once(text, "    if (checked < kRays) {", """    if (checked == kRays && !ray_done) ray_done = now;
    if (checked < kRays || stream_returned < stream_lines) {""")
    text = replace_once(text, '  std::cout << "cycles="', '''  if (stream_sent != stream_lines || stream_returned != stream_lines ||
      !stream_response.empty() || std::max(ray_done, stream_done) != platform.cycles())
    throw std::runtime_error("completion accounting mismatch");
  std::cout << "rt_done=" << ray_done << " stream_done=" << stream_done
            << " stream_sent=" << stream_sent << " stream_returned=" << stream_returned
            << " contested=" << contested << " stream_queue_cycles=" << stream_queue_cycles
            << " ";
  std::cout << "cycles="''')
    return text


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--build", type=Path)
    args = parser.parse_args()
    build = args.build or Path(tempfile.mkdtemp(prefix="rtu-shared-port-"))
    build.mkdir(exist_ok=True, parents=True)
    repo = args.project.resolve() / "vortex"
    here = repo / "miscs" / "rtu_admission"
    (build / "bench.cpp").write_text(source_variant((here / "bench.cpp").read_text()))
    script = (here / "build.sh").read_text()
    script = replace_once(script, 'here=$(cd "$(dirname "$0")" && pwd)', 'here=$1')
    script = replace_once(script, 'root=$(cd "$here/../.." && pwd)', 'root=$2')
    script = replace_once(script, 'build=${1:?"usage: bash build.sh BUILD_DIR"}', 'build=$1')
    (build / "build.sh").write_text(script)
    subprocess.run(["bash", str(build / "build.sh"), str(build), str(repo)], check=True)
    print(build / "rtu_admission", flush=True)
    subprocess.run([os.sys.executable, str(Path(__file__).with_name("measure.py")),
                    str(build / "rtu_admission"), str(args.project.resolve())], check=True)


if __name__ == "__main__":
    main()
