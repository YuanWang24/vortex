// Per-parent child predictor. One synchronous lookup and update per clock.
// The result is held separately for each live ray context until its next lookup.
module VX_rtu_child_history #(
    parameter integer ADDRW = 32,
    parameter integer CHILD_W = 2,
    parameter integer NUM_CTX = 16,
    parameter integer CTX_W = (NUM_CTX <= 1) ? 1 : $clog2(NUM_CTX)
) (
    input wire clk, reset,
    input wire lookup,
    input wire [ADDRW-1:0] parent,
    input wire [CTX_W-1:0] context_id,
    input wire teach,
    input wire [CHILD_W-1:0] selected,
    output wire predicted_valid,
    output wire [CHILD_W-1:0] predicted
);
    wire [5:0] index = parent[7:2] ^ parent[13:8];
    reg [63:0] valid;
    reg [ADDRW-1:0] tags [64];
    reg [CHILD_W-1:0] children [64];
    reg [NUM_CTX-1:0] context_valid;
    reg [CHILD_W-1:0] context_child [NUM_CTX];

    always_ff @(posedge clk) begin
        if (reset) begin
            valid <= '0;
            context_valid <= '0;
        end else begin
            if (lookup) begin
                context_valid[context_id] <= valid[index] && (tags[index] == parent);
                context_child[context_id] <= children[index];
            end
            if (teach) begin
                valid[index] <= 1'b1;
                tags[index] <= parent;
                children[index] <= selected;
            end
        end
    end
    assign predicted_valid = context_valid[context_id];
    assign predicted = context_child[context_id];
endmodule
