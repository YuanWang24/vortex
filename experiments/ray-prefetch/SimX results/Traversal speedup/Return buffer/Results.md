# Which prefetched node should the return buffer evict?

We varied the replacement policy of the 32-line buffer in the deck's early-hint design. A line holds 64 bytes, so all three policies have 2 KiB of data. We kept the hints, demand priority, one-prefetch budget, 16-candidate queue, 256 B RT cache and 800 MT/s memory fixed. The occupancy gate was off.

* **FIFO** evicts the oldest inserted line.
* **Bounded second chance** marks a buffered line when a ray uses it. On a full-buffer fill, if the oldest line is marked, it returns to the back with its mark cleared, and the next oldest line is evicted. This checks at most one bit and adds one reuse bit per line.
* **Least recently used (LRU)** moves a hit to the most-recent position and evicts the least recently used line on a fill. SimX represents recency as logical ordering. These experiments charge no additional clock cycles for maintaining the replacement metadata. Physical area, timing and energy remain open.

| Same-image throughput relative to FIFO | Second chance | LRU |
|---|---:|---:|
| Standard view, eight scenes × two orders, geometric mean | −0.053% | −0.096% |
| 64 × 48 close-up cone, dispersed | −4.196% | −4.703% |
| 96 × 72 close-up cone, dispersed | +0.194% | −0.313% |
| 96 × 72 close-up crossed screen, dispersed | −0.098% | −0.046% |

On the 64 × 48 dispersed cone, second chance raised the number of buffered demand hits from 50,128 to 50,566 while kernel time rose from 2,053,260 to 2,143,187 cycles. LRU took 2,154,584 cycles. A hit count weights every hit equally, while the time saved depends on which ray needed a line and when. The original FIFO had the best geometric-mean throughput on the standard suite.

All 72 renders across the 24 matched settings produced byte-identical CPU-reference images. All three variants retired identical GPU instruction counts and agreed on ray hits and misses within each setting. The 22 FIFO controls with previously archived counterparts reproduced those measurements. The two 96 × 72 crossed-screen launch orders had fresh FIFO controls. Speedup divides FIFO kernel cycles by candidate kernel cycles for the same fixed image. [All comparisons and counters](comparisons.csv)

## Reproduction

Apply the [early-hint and camera patches](../Lookahead/README.md) to the final project checkout, then apply [second-chance.patch](second-chance.patch) and [lru.patch](lru.patch) in that order. Rebuild SimX and the RV32 raycast with the original 800 MT/s configuration. Start with the same clean environment as the early-hint study. The driver selects exactly one policy per process and preserves the original scenes and camera settings.

```sh
bash run.sh "$repo" "$build" "$out"
python3 compare.py "$out"
```

Each output folder contains raw counters, frame hashes, and the original simulator logs. The suffixes `0`, `1`, and `2` identify FIFO, second chance, and LRU respectively.
