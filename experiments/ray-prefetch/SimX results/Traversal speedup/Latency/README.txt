Memory-latency sensitivity of the original stack-driven prefetcher

Run python3 component_latency.py in Linux with the same host C++17 compiler
and Python with TOML support used by the original project. The driver builds
the existing RTU and RT cache, varying only the fixed backing-memory response
latency in the component harness. It leaves the project code unchanged and
writes runs.csv plus logs.zip next to the driver.

The 144 runs combine two generated scenes, three sets of 256 rays, minimum
line-acceptance intervals of 1 and 16 cycles, response latencies of 80, 160
and 320 cycles, and four policies. These are prefetch off, fixed B=1,
fixed B=2 and gated B=1/T=1. The cache holds 256 bytes. All 36,864 ray
intersections passed the per-ray hit/miss, distance and primitive checks.
The 48 original 80-cycle rows independently matched the published component
cycle, traffic, hit and miss counts for their configurations.

The largest speedup versus off was 117,302 / 111,595 = 1.0511x for fixed B=1
on the layered scene with independently varied ray directions, a 16-cycle
line acceptance interval and 160-cycle response latency. The largest gate
speedup versus fixed B=1 was 75,557 / 75,428 = 1.0017x. These durations
measure completion of the ray batch in the component simulator. The complete
GPU raycast application is evaluated separately.
