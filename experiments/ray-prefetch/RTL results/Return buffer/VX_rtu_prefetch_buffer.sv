// One outstanding prefetch, 32 x 64-byte FIFO. The scene is read-only in a reset epoch.
// Addresses at these ports identify entire cache lines, in the same units as the RT cache.
module VX_rtu_prefetch_buffer #(
    parameter LINE_W = 26,
    parameter DATA_W = 512,
    parameter TAG_W = 2
) (
    input  wire                 clk,
    input  wire                 reset,
    input  wire                 req_valid,
    input  wire [LINE_W-1:0]    req_line,
    input  wire [TAG_W-1:0]     req_tag,
    output wire                 req_ready,
    output wire                 issue_demand_valid,
    input  wire                 issue_demand_ready,
    input  wire [LINE_W-1:0]    candidate_line,
    output reg                  candidate_saved,

    input  wire                 pf_issue_fire,
    input  wire [LINE_W-1:0]    pf_issue_line,
    input  wire                 pf_return_fire,
    input  wire [DATA_W-1:0]    pf_return_data,
    input  wire                 cache_demand_valid,
    input  wire [TAG_W-1:0]     cache_demand_tag,
    input  wire [DATA_W-1:0]    cache_demand_data,
    output wire                 cache_demand_ready,
    output wire                 rsp_valid,
    output wire [TAG_W-1:0]     rsp_tag,
    output wire [DATA_W-1:0]    rsp_data,
    input  wire                 rsp_ready
);
    localparam ENTRIES = 32;
    localparam INDEX_W = $clog2(ENTRIES);
    reg [ENTRIES-1:0] valid;
    reg [LINE_W-1:0] tags [0:ENTRIES-1];
    reg [DATA_W-1:0] lines [0:ENTRIES-1];
    reg [INDEX_W-1:0] victim;
    reg inflight, joined;
    reg [LINE_W-1:0] flight_line;
    reg [TAG_W-1:0] joined_tag;

    reg local_valid, external_locked;
    reg [TAG_W-1:0] local_tag;
    reg [DATA_W-1:0] local_data;
    reg hit, already_saved;
    reg [INDEX_W-1:0] hit_index;
    always @(*) begin
        candidate_saved = 1'b0;
        hit = 1'b0;
        hit_index = '0;
        already_saved = 1'b0;
        for (int i = 0; i < ENTRIES; ++i) begin
            if (valid[i] && tags[i] == req_line) begin
                hit = 1'b1;
                hit_index = INDEX_W'(i);
            end
            candidate_saved |= valid[i] && tags[i] == candidate_line;
            already_saved |= valid[i] && tags[i] == flight_line;
        end
    end

    // A previously stalled external response retains its grant. This also keeps
    // returned data and context tag stable under output back-pressure.
    wire select_local = local_valid && !external_locked;
    assign cache_demand_ready = !select_local && rsp_ready;
    assign rsp_valid = select_local || cache_demand_valid;
    assign rsp_tag = select_local ? local_tag : cache_demand_tag;
    assign rsp_data = select_local ? local_data : cache_demand_data;

    wire flight_match = inflight && flight_line == req_line;
    wire use_local = hit || flight_match;
    // A joined demand reserves a local response slot until its prefetch returns.
    // Other misses can still use the ordinary demand path, with their own context tags.
    wire local_space = !joined && (!local_valid || (select_local && rsp_ready));
    assign req_ready = use_local ? local_space : issue_demand_ready;
    assign issue_demand_valid = req_valid && !use_local;
    wire hit_fire = req_valid && req_ready && hit;
    wire join_fire = req_valid && req_ready && !hit && flight_match;
    wire fill_new = pf_return_fire && inflight && !already_saved;

    always @(posedge clk) begin
        if (reset) begin
            valid <= '0;
            victim <= '0;
            inflight <= 1'b0;
            joined <= 1'b0;
            local_valid <= 1'b0;
            external_locked <= 1'b0;
        end else begin
            external_locked <= !select_local && cache_demand_valid && !rsp_ready;
            if (select_local && rsp_ready)
                local_valid <= 1'b0;
            if (pf_return_fire)
                inflight <= 1'b0;
            if (pf_issue_fire) begin
                inflight <= 1'b1;
                flight_line <= pf_issue_line;
            end
            if (fill_new) begin
                valid[victim] <= 1'b1;
                tags[victim] <= flight_line;
                lines[victim] <= pf_return_data;
                victim <= victim + 1'b1;
            end
            if (join_fire) begin
                joined <= 1'b1;
                joined_tag <= req_tag;
            end
            if (pf_return_fire && inflight && (joined || join_fire)) begin
                local_valid <= 1'b1;
                local_tag <= joined ? joined_tag : req_tag;
                local_data <= pf_return_data;
                joined <= 1'b0;
            end else if (hit_fire) begin
                local_valid <= 1'b1;
                local_tag <= req_tag;
                local_data <= lines[hit_index];
            end
        end
    end
endmodule
