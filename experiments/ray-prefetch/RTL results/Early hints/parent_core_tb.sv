`include "VX_define.vh"

// One ray through a real Vortex RT core. The external memory deliberately has
// no cache. Only the tested RTL can retain or forward a speculative fill.
module parent_core_tb;
    import VX_gpu_pkg::*;
    import VX_rtu_pkg::*;
    localparam LANES = `VX_CFG_NUM_THREADS;
    localparam LBITS = RTCACHE_WORD_SIZE * 8;
    localparam QDEPTH = 32;
    reg clk = 0, reset = 1;
    always #1 clk = !clk;
    VX_rtu_bus_if #(.NUM_LANES(LANES), .TAG_WIDTH(RTU_REQ_ARB1_TAG_WIDTH)) ray ();
    VX_mem_bus_if #(.DATA_SIZE(RTCACHE_WORD_SIZE), .TAG_WIDTH(RTCACHE_TAG_WIDTH)) mem ();
    VX_rtu_core #(.NUM_LANES(LANES), .TAG_WIDTH(RTU_REQ_ARB1_TAG_WIDTH),
        .CACHE_DATA_SIZE(RTCACHE_WORD_SIZE), .CACHE_TAG_WIDTH(RTCACHE_TAG_WIDTH)
    ) core (.clk(clk), .reset(reset), .rtu_bus_if(ray), .cache_bus_if(mem));

    reg [LBITS-1:0] scene [0:6];
    integer ticks=0, latency=8, layout=0, mask=15, memory_base=8;
    integer first_leaf, root_offset, start_cycle=-1, first_box=-1;
    integer demands=0, hints=0, served=0, joined=0, observed=0;
    integer hint_at [0:3], demand_at [0:3];
    integer head=0, tail=0, count=0, due[0:QDEPTH-1];
    reg [RTCACHE_TAG_WIDTH-1:0] tags [0:QDEPTH-1];
    reg [LBITS-1:0] data [0:QDEPTH-1];
    assign mem.req_ready = (ticks % 5 != 0) && count < QDEPTH;
    assign mem.rsp_valid = (count != 0) && due[head] <= ticks;
    assign mem.rsp_data.tag = tags[head];
    assign mem.rsp_data.data = data[head];
    wire req_fire=mem.req_valid && mem.req_ready;
    wire rsp_fire=mem.rsp_valid && mem.rsp_ready;
    wire scheduler_read=core.m_req_valid && core.m_req_ready;
    wire [31:0] demand_local = 32'(core.m_req_addr >> RTU_LINE_SEL_BITS)-32'(memory_base);
    wire [31:0] memory_local = 32'(mem.req_data.addr)-32'(memory_base);

    reg [31:0] hit_t=0, geom='1, prim='1;
    integer expected_geom;
    function automatic [31:0] triangle_z(input integer idx);
        case (idx)
            0: return 32'h3f800000;
            1: return 32'h40000000;
            2: return 32'h40400000;
            default: return 32'h40800000;
        endcase
    endfunction
    task automatic parent_byte(input integer off, input logic [7:0] value);
        integer addr;
        addr=root_offset+off;
        scene[addr/64][(addr%64)*8+:8]=value;
    endtask
    task automatic parent_word(input integer off, input logic [31:0] value);
        for (int b=0;b<4;b++) parent_byte(off+b,value[8*b+:8]);
    endtask
    initial begin
        void'($value$plusargs("latency=%d", latency));
        void'($value$plusargs("split=%d", layout));
        void'($value$plusargs("mask=%d", mask));
        if (latency<1 || latency>128 || layout<0 || layout>1 || mask<0 || mask>15)
            $fatal(1,"invalid fixture arguments");
        root_offset=64+16*layout; first_leaf=2+layout;
        for (int i=0;i<7;i++) scene[i]='0;
        scene[0][0+:32]=32'(root_offset);
        parent_word(0,4<<8);
        for (int i=3;i>=0;i--) begin
            hint_at[i]=-1; demand_at[i]=-1;
            parent_word(20+4*i,32'h80000000 | 32'((first_leaf+i)*64));
            for (int axis=0;axis<3;axis++) parent_byte(48+i*3+axis,8'd8);
            if ((mask & (1<<i)) == 0) begin
                // Ray misses in x; the other axes are bounded by [0,8].
                parent_byte(36+i*3,8'd40);
                parent_byte(48+i*3,8'd48);
            end
            if ((mask & (1<<i)) != 0) expected_geom=i;
            scene[first_leaf+i][0+:32]=32'h101;
            scene[first_leaf+i][32+:32]=32'(i);
            scene[first_leaf+i][64+:32]=1;
            scene[first_leaf+i][(16+12)*8+:32]=32'h41000000;
            scene[first_leaf+i][(16+24+4)*8+:32]=32'h41000000;
            for (int v=0;v<3;v++)
                scene[first_leaf+i][(16+12*v+8)*8+:32]=triangle_z(i);
            scene[first_leaf+i][52*8+:32]=1;
        end
        ray.arm_valid=0; ray.req_valid=0; ray.win_ready=1;
        ray.arm_data='0; ray.req_data='0;
        repeat (4) @(negedge clk);
        reset=0;
        ray.arm_data.mask=1; ray.arm_data.cull_mask=16'hff;
        ray.arm_data.scene_base=memory_base*64;
        ray.arm_valid=1;
        @(negedge clk);
        ray.arm_valid=0; ray.req_valid=1; ray.req_data.kind=RTU_REQ_RAY;
        for (int i=0;i<RTU_RAY_BEATS;i++) begin
            case (i)
                0,1: ray.req_data.data[0]=32'h3f800000;
                3,4: ray.req_data.data[0]=32'h3d800000;
                5: ray.req_data.data[0]=32'h3f800000;
                7: ray.req_data.data[0]=32'h42c80000;
                default: ray.req_data.data[0]='0;
            endcase
            @(negedge clk);
        end
        ray.req_valid=0;
    end

    always @(posedge clk) begin
        ticks<=ticks+1;
        if (!reset) begin
            if (ray.arm_valid && ray.arm_ready) start_cycle<=ticks;
            case ({req_fire,rsp_fire})
                2'b10:count<=count+1;
                2'b01:count<=count-1;
                default:;
            endcase
            if (req_fire) begin
                if (mem.req_data.rw || memory_local>=first_leaf+4)
                    $fatal(1,"read outside scene at line %h",mem.req_data.addr);
                tags[tail]<=mem.req_data.tag; data[tail]<=scene[memory_local];
                due[tail]<=ticks+latency; tail<=(tail+1)%QDEPTH;
                if (mem.req_data.tag.value[RTCACHE_TAG_ID_BITS-1]) begin
                    hints<=hints+1;
                    if (memory_local>=first_leaf && hint_at[memory_local-first_leaf]<0)
                        hint_at[memory_local-first_leaf]<=ticks;
                end else demands<=demands+1;
            end
            if (rsp_fire) head<=(head+1)%QDEPTH;
            if (scheduler_read && demand_local>=first_leaf && demand_local<first_leaf+4
                && demand_at[demand_local-first_leaf]<0) demand_at[demand_local-first_leaf]<=ticks;
            if (core.scheduler.box_valid_out && first_box<0) first_box<=ticks;
`ifdef VX_CFG_RTU_EARLY_HINT
            if (core.scheduler.g_ttp.parent_hint_valid) begin
                if ((32'(core.scheduler.g_ttp.parent_hint_line) != memory_base+first_leaf+observed)
                    || observed>=2) $fatal(1,"incorrect registered parent-derived line");
                observed<=observed+1;
            end
`endif
`ifdef VX_CFG_RTU_PF_BUFFER
            if (core.prefetch_buffer.hit_fire) served<=served+1;
            if (core.prefetch_buffer.join_fire) joined<=joined+1;
`endif
            if (ray.win_valid && ray.win_data.mask[0]) begin
                case (ray.win_data.slot)
                    RTU_SLOT_BITS'(`VX_RT_HIT_T): hit_t<=ray.win_data.data[0];
                    RTU_SLOT_BITS'(`VX_RT_HIT_PRIMITIVE_ID): prim<=ray.win_data.data[0];
                    RTU_SLOT_BITS'(`VX_RT_HIT_GEOMETRY_INDEX): geom<=ray.win_data.data[0] & `VX_RT_HIT_GEOMETRY_MASK;
                    RTU_SLOT_BITS'(RTU_STATUS_SLOT):begin
                        if (start_cycle<0 || first_box<0) $fatal(1,"missing RT activity");
                        if (mask==0) begin
                            if (ray.win_data.data[0]!=`VX_RT_STS_DONE_MISS || hit_t!=32'h42c80000)
                                $fatal(1,"expected miss, got status=%h t=%h",ray.win_data.data[0],hit_t);
                        end else if (ray.win_data.data[0]!=`VX_RT_STS_DONE_HIT || geom!=expected_geom
                                     || hit_t!=triangle_z(expected_geom))
                            $fatal(1,"wrong hit: status=%h geom=%d t=%h expected geom=%d",ray.win_data.data[0],geom,hit_t,expected_geom);
`ifdef VX_CFG_RTU_EARLY_HINT
                        if (observed!=2 || hint_at[0]<0 || hint_at[0]>=first_box)
                            $fatal(1,"initial hint did not reach the port before box results, %d %d",hint_at[0],first_box);
                        if ((mask & 1)!=0 && (demand_at[0]<0 || hint_at[0]>=demand_at[0]))
                            $fatal(1,"early child request did not lead demand");
`endif
                        $display("PASS latency=%0d split=%0d mask=%0d cycles=%0d demands=%0d prefetches=%0d hits=%0d joins=%0d parent_candidates=%0d first_hint=%0d first_box=%0d first_child0_demand=%0d status=%h geom=%0d t=%h",
                            latency,layout,mask,ticks-start_cycle,demands,hints,served,joined,observed,hint_at[0],first_box,demand_at[0],ray.win_data.data[0],geom,hit_t);
                        $finish;
                    end
                    default:;
                endcase
            end
        end
        if (ticks>15000) $fatal(1,"RT fixture timed out");
    end
endmodule
