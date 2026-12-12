// A second read path follows the remaining short-stack entries without
// stealing a RAM cycle from traversal. A busy scanner can drop a hint.
module VX_rtu_prefetch_walk #(
    parameter NUM_CTX = 4,
    parameter DEPTH = 16,
    parameter LINE_W = 26,
    parameter CTX_W = (NUM_CTX > 1) ? $clog2(NUM_CTX) : 1,
    parameter SP_W = $clog2(DEPTH + 1),
    parameter IDX_W = (DEPTH > 1) ? $clog2(DEPTH) : 1
) (
    input  wire              clk,
    input  wire              reset,
    input  wire [CTX_W-1:0]  ctx,
    input  wire              new_walk,
    input  wire              push,
    input  wire              pop,
    input  wire [SP_W-1:0]   depth_before,
    input  wire [SP_W-1:0]   floor_depth,
    input  wire [LINE_W-1:0] pushed_line,
    output reg               candidate_valid,
    output reg  [LINE_W-1:0] candidate_line
);
    reg [LINE_W-1:0] stack_lines [0:NUM_CTX*(1<<IDX_W)-1];
    reg [1:0] streak [0:NUM_CTX-1];
    reg [CTX_W-1:0] scan_ctx;
    reg [IDX_W-1:0] scan_index;
    reg [SP_W-1:0] remaining;

    wire [SP_W-1:0] above_floor = depth_before - floor_depth;
    wire [SP_W-1:0] available = above_floor - 1'b1;
    wire [4:0] lookahead = (streak[ctx] == 0) ? 5'd1
                         : (streak[ctx] == 1) ? 5'd2 : 5'd16;
    wire invalidate = (scan_ctx == ctx) && (new_walk || push || pop);
    wire can_start = (remaining == 0) || invalidate || (remaining == 1);

    always @(posedge clk) begin
        if (push) begin
            stack_lines[{ctx, IDX_W'(depth_before)}] <= pushed_line;
        end
        if (reset) begin
            remaining <= '0;
            candidate_valid <= 1'b0;
            for (int i = 0; i < NUM_CTX; ++i) begin
                streak[i] <= '0;
            end
        end else begin
            candidate_valid <= (remaining != 0) && !invalidate;
            if (remaining != 0) begin
                candidate_line <= stack_lines[{scan_ctx, scan_index}];
                remaining <= invalidate ? '0 : remaining - 1'b1;
                scan_index <= scan_index - 1'b1;
            end
            if (new_walk || push) begin
                streak[ctx] <= '0;
            end else if (pop) begin
                if (streak[ctx] != 2'd3) begin
                    streak[ctx] <= streak[ctx] + 1'b1;
                end
                if (can_start && (above_floor > 1)) begin
                    scan_ctx <= ctx;
                    scan_index <= IDX_W'(depth_before - SP_W'(2));
                    remaining <= (32'(available) < 32'(lookahead))
                               ? available : SP_W'(lookahead);
                end
            end
        end
    end
endmodule
