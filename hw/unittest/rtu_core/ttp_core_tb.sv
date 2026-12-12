`include "VX_define.vh"

// Exercise real stack pushes/pops, memory traffic and architectural hit
// writeback in the full RT unit. The responder returns scene bytes at a fixed
// latency; this fixture checks correctness, not cache performance.
module ttp_core_tb;
    import VX_gpu_pkg::*;
    import VX_rtu_pkg::*;
    localparam LANES = `VX_CFG_NUM_THREADS;
    localparam LATENCY = 8;
    localparam LINE_BITS = RTCACHE_WORD_SIZE * 8;
    reg clk = 0, reset = 1;
    always #1 clk = !clk;
    VX_rtu_bus_if #(.NUM_LANES(LANES), .TAG_WIDTH(RTU_REQ_ARB1_TAG_WIDTH)) ray ();
    VX_mem_bus_if #(.DATA_SIZE(RTCACHE_WORD_SIZE), .TAG_WIDTH(RTCACHE_TAG_WIDTH)) mem ();
    VX_rtu_core #(
        .NUM_LANES(LANES), .TAG_WIDTH(RTU_REQ_ARB1_TAG_WIDTH),
        .CACHE_DATA_SIZE(RTCACHE_WORD_SIZE), .CACHE_TAG_WIDTH(RTCACHE_TAG_WIDTH)
    ) core (.clk(clk), .reset(reset), .rtu_bus_if(ray), .cache_bus_if(mem));

    reg [LINE_BITS-1:0] scene [0:5];
    reg [LATENCY-1:0] valid_pipe;
    reg [RTCACHE_TAG_WIDTH-1:0] tags [0:LATENCY-1];
    reg [LINE_BITS-1:0] data [0:LATENCY-1];
    integer ticks = 0, demands = 0, prefetches = 0;
    reg [31:0] hit_t = 0, geom = '1;
    assign mem.req_ready = (ticks % 5 != 0);
    assign mem.rsp_valid = valid_pipe[LATENCY-1];
    assign mem.rsp_data.tag = tags[LATENCY-1];
    assign mem.rsp_data.data = data[LATENCY-1];
    always @(posedge clk) begin
        ticks <= ticks + 1;
        if (reset) begin
            valid_pipe <= '0;
        end else begin
            valid_pipe <= {valid_pipe[LATENCY-2:0], mem.req_valid && mem.req_ready};
            for (int i = 1; i < LATENCY; ++i) begin
                tags[i] <= tags[i-1];
                data[i] <= data[i-1];
            end
            if (mem.req_valid && mem.req_ready) begin
                if (mem.req_data.rw || (32'(mem.req_data.addr) >= 6)) begin
                    $fatal(1,"read outside fixture, addr=%h",mem.req_data.addr);
                end
                tags[0] <= mem.req_data.tag;
                data[0] <= scene[mem.req_data.addr[2:0]];
            `ifdef VX_CFG_RTU_TTP_ENABLE
                if (mem.req_data.tag.value[RTCACHE_TAG_ID_BITS-1]) begin
                    prefetches <= prefetches + 1;
                end else begin
                    demands <= demands + 1;
                end
            `else
                demands <= demands + 1;
            `endif
            end
            if (mem.rsp_valid && !mem.rsp_ready) begin
                $fatal(1,"test responder requires a consumed response");
            end
            if (ray.win_valid && ray.win_data.mask[0]) begin
                case (ray.win_data.slot)
                    RTU_SLOT_BITS'(`VX_RT_HIT_T): hit_t <= ray.win_data.data[0];
                    RTU_SLOT_BITS'(`VX_RT_HIT_GEOMETRY_INDEX): geom <= ray.win_data.data[0] & `VX_RT_HIT_GEOMETRY_MASK;
                    RTU_SLOT_BITS'(RTU_STATUS_SLOT): begin
                        if (ray.win_data.data[0] != `VX_RT_STS_DONE_HIT
                            || hit_t != 32'h3f800000 || geom != 0) begin
                            $fatal(1,"wrong closest hit: status=%h t=%h geom=%d",ray.win_data.data[0],hit_t,geom);
                        end
                    `ifdef VX_CFG_RTU_TTP_ENABLE
                        if ((`VX_CFG_RTU_TTP_THRESHOLD > 0) && prefetches == 0) begin
                            $fatal(1,"no speculative reads observed");
                        end
                    `endif
                        $display("PASS full RT core: closest geometry=0, t=1.0, demand reads=%0d, prefetch reads=%0d",demands,prefetches);
                        $finish;
                    end
                    default: ;
                endcase
            end
        end
        if (ticks > 10000) begin
            $fatal(1,"ray timed out: demands=%0d prefetches=%0d",demands,prefetches);
        end
    end

    initial begin
        for (int i = 0; i < 6; ++i) begin
            scene[i] = '0;
        end
        scene[0][0+:32] = 64;
        scene[1][0+:32] = 4 << 8;
        for (int i = 0; i < 4; ++i) begin
            // All four boxes cover the ray, and all four triangles intersect.
            // The triangles share their XY coordinates. Leaf zero is closest.
            scene[1][(20+4*i)*8+:32] = 32'h80000000 | ((2+i)*64);
            for (int axis = 0; axis < 3; ++axis) begin
                scene[1][(48+3*i+axis)*8+:8] = 8'd8;
            end
            scene[i+2][0+:32] = 32'h101;
            scene[i+2][32+:32] = 32'(i);
            scene[i+2][64+:32] = 1;
            scene[i+2][(16+12)*8+:32] = 32'h41000000;
            scene[i+2][(16+24+4)*8+:32] = 32'h41000000;
            for (int v = 0; v < 3; ++v) begin
                case (i)
                    0: scene[i+2][(16+12*v+8)*8+:32] = 32'h3f800000;
                    1: scene[i+2][(16+12*v+8)*8+:32] = 32'h40000000;
                    2: scene[i+2][(16+12*v+8)*8+:32] = 32'h40400000;
                    3: scene[i+2][(16+12*v+8)*8+:32] = 32'h40800000;
                endcase
            end
            scene[i+2][52*8+:32] = 1;
        end
        ray.arm_valid = 0; ray.req_valid = 0; ray.win_ready = 1;
        ray.arm_data = '0; ray.req_data = '0;
        repeat (4) @(negedge clk);
        reset = 0;
        ray.arm_data.mask = 1; ray.arm_data.cull_mask = 16'hff;
        ray.arm_valid = 1;
        @(negedge clk);
        ray.arm_valid = 0;
        ray.req_valid = 1; ray.req_data.kind = RTU_REQ_RAY;
        for (int i = 0; i < RTU_RAY_BEATS; ++i) begin
            case (i)
                0,1: ray.req_data.data[0] = 32'h3f800000; // origin (1,1,0)
                3,4: ray.req_data.data[0] = 32'h3d800000; // direction (1/16,1/16,1)
                5: ray.req_data.data[0] = 32'h3f800000;
                7: ray.req_data.data[0] = 32'h42c80000; // tmax=100
                default: ray.req_data.data[0] = '0;
            endcase
            @(negedge clk);
        end
        ray.req_valid = 0;
    end
endmodule
