# Prefetch return buffer in RTL

This study implements the 2 KiB return buffer and forwarding part of the SimX design as synthesizable SystemVerilog. It preserves the existing Vortex RT core's external request and response protocols. With `VX_CFG_RTU_TTP_ENABLE`, budget one and `VX_CFG_RTU_PF_BUFFER` enabled, the interposer stores prefetched data in 32 valid-tagged, 64-byte lines. Ordinary demand misses still go to the RT cache. On a buffer hit, it returns the full line to the scheduler with the original demand context tag. A demand for the one outstanding prefetch can wait for that response. A second same-line demand stalls until it can use the newly filled entry. Each hit or joined return uses a registered local response. The CPU-side simulator uses its own cycle model, so timing must be measured on each implementation.

Admission into the 32 lines follows FIFO order. A duplicate fill and an ordinary demand response both leave the queue unchanged. The module ignores new candidates already present in the buffer. An ordinary cache demand response can pass straight through when the local response port is free. The output arbiter holds the data and tag steady while its consumer stalls and prevents a returned prefetch without a waiting demand from completing a ray.

## Directed verification

Verilator 5.050 completed 893 assertions over 673 testbench clocks. Coverage included checking all 64 returned bytes and their context tag, hitting each of the 32 entries, reading the FIFO victim on the clock it was evicted, repeated wraparound, duplicate fills, two contexts requesting one pending line, joining on the exact clock the data arrived, simultaneous local and cache-response traffic, back-pressure and reset. A pending, late prefetch response arriving just after reset was discarded. [Run log](verification.log) · [Testbench](return_buffer_tb.sv)

With Verilator and a C++ compiler on Linux or WSL, run `bash run.sh` from this directory. Set `VERILATOR` to the installed executable if necessary. The launcher builds in a new temporary directory. The logged clocks characterize the testbench, not GPU performance.

## Applying the RT-core integration

Apply [return-buffer.patch](return-buffer.patch) from the root of the course Vortex checkout containing the original stack-prefetch and admission RTL. The patch adds [the module](VX_rtu_prefetch_buffer.sv) and selects it in `hw/rtl/rtu/VX_rtu_core.sv`. Build with `-DVX_CFG_RTU_TTP_ENABLE -DVX_CFG_RTU_TTP_BUDGET=1 -DVX_CFG_RTU_PF_BUFFER`. The budget assertion excludes multiple in-flight prefetches. Speculative address generation, response tagging and the RT cache retain their existing interfaces. The parent-decode early-hint generator can be applied independently.

The model assumes an immutable read-only scene and a single address space per RT-core reset epoch. Hardware reset invalidates all entries. A system that reuses addresses for new scene data must drain outstanding traffic and invalidate or reset the buffer at the update boundary. There is no snoop path or per-kernel invalidation input in this experiment. The 2 KiB figure counts payload data; tags, the response register and control bits add storage. Circuit frequency, area, power and FPGA implementation remain unmeasured here.
