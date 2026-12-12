# Parent-derived prefetches in Vortex RTL

This experiment runs the actual SystemVerilog `VX_rtu_core` and scheduler under Verilator. The [scheduler patch](parent-hints.patch) taps the existing child-box input. Once the RT unit has received and assembled every line of an internal BVH node, it can read the child offsets before the box-test results are known. For the first two physical child slots, it offers each nonempty child's cache line to the existing 16-entry prefetch queue. Bit 31 is a leaf flag and is removed before adding the scene base. A register separates the parent decode from the queue. A simultaneous stack hint takes priority.

The scheduler changes no traversal decision. The real demand-first issue controller admits at most one speculative read at a time. The [optional 32-line FIFO](../Return%20buffer/return-buffer.patch) stores returned data and can join a demand to an in-flight read. The same hardware blocks are used across comparisons, enabled separately by compile-time flags.

| Configuration | Candidate source | Return buffer |
| --- | --- | --- |
| `stack` | Checkpoint stack scanner | Off |
| `parent` | Checkpoint scanner plus decoded parents | Off |
| `stack-buffer` | Checkpoint scanner | 32 × 64 B |
| `parent-buffer` | Checkpoint scanner plus decoded parents | 32 × 64 B |

## Measured RTL results

All 72 RTL simulations passed, with identical architectural results in all four implementations for each of the 18 settings.

For an aligned parent, a 32-cycle backing responder, and a ray intersecting all four boxes:

| Design | RT-core clocks | External demand reads | External prefetch reads | Buffered demand hits |
| --- | ---: | ---: | ---: | ---: |
| Stack hints | 969 | 10 | 2 | 0 |
| Stack and parent hints | 969 | 10 | 4 | 0 |
| Stack hints with return buffer | 837 | 6 | 2 | 4 |
| Stack and parent hints with return buffer | 706 | 2 | 4 | 8 |

The first early child read crossed the memory interface at tick 144. The first box test returned at tick 169, and the walker requested the first child at tick 205. With the same return buffer on both sides, 837/706 gives **18.56% higher throughput**. Relative to the original unbuffered stack configuration, 969/706 gives **37.25% higher throughput** in this single-ray setting. The external responder does not cache a hint by itself, which explains why parent hints alone add traffic without saving cycles.

Across the six all-hit settings, the same-buffer comparison ranged from **4.86% to 32.69% higher throughput**. Both 64-cycle all-hit cases exercised an in-flight demand join. In the twelve settings where the first two guessed children were culled, parent hints spent speculative reads and saved zero RT-core cycles. Large render speedups should be computed independently with the full GPU and actual cache hierarchy. [All paired times](comparisons.csv) · [Per-run counters](runs.csv) · [Original Verilator transcripts](rtl-logs.zip)

## What the fixture measures

The [testbench](parent_core_tb.sv) drives one ray into the unit over its normal ray interface and reads the result through its architectural window. Each configuration runs 18 cases. The parent is either line-aligned or crosses a 64-byte boundary. On a four-child parent the ray intersects all four boxes, only the last two, or none. The last two options intentionally give the predictor incorrect guesses. An external byte-accurate read responder accepts requests on four of every five cycles and returns the actual scene data after 8, 32 or 64 clock cycles. Responses respect backpressure. The backing responder itself has no cache, so line retention comes only from the tested RTL.

The checked result is the ray's hit/miss status and distance, plus its closest geometry ID on a hit. The all-hit case expects geometry 0 and distance 1. The last-two case expects geometry 2 and distance 3. A miss must write the original maximum distance 100. For each parent-enabled run the test additionally checks both exact candidate addresses and observes the first speculative read crossing the external port before the first box result. If the first child is needed, its hint must precede its scheduler demand.

Cycle counts cover acceptance of the ray to terminal result writeback. All address timing fields are clock ticks measured from the start of this fixture. `first_child0_demand=-1` means the ray never requested child zero. The test measures RT-core clocks on a micro-scene. Full-image GPU-kernel results, synthesis timing, area, and energy are different measurements. This scheduler experiment implements the parent-derived component of the early-hints simulator and uses static order. It does not implement scene-header or triangle-payload hints, post-test ranked hints, or the history predictor.

## Reproduce

Start with the team's RTU checkpoint source (including `rtu-admission.patch` if starting from the upstream base) and its configured RV32 hardware headers. Use a fresh work directory located outside the source checkout. The script copies the RTL into that directory and applies the [parent-hint patch](parent-hints.patch) and [return-buffer patch](../Return%20buffer/return-buffer.patch). Keep the sibling `Return buffer` directory alongside this one.

```sh
export VERILATOR=/path/to/verilator/bin/verilator
bash run.sh /path/to/checkpoint/source /path/to/configured/build/hw /tmp/rt-parent-study
python3 summarize.py /tmp/rt-parent-study /tmp/rt-parent-study/results
```

The checked dataset uses Verilator 5.050, RV32, BVH4, 64 B lines, one allowed speculative read, and the checkpoint's default occupancy threshold at physical capacity.
