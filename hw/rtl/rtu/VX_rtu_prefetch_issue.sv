// The cache-port input slice accepts at most one read each cycle. Demand
// gets the slot whenever it can issue. Only prefetches test THRESHOLD.
module VX_rtu_prefetch_issue #(
    parameter NUM_CTX = 4,
    parameter BUDGET = 1,
    parameter THRESHOLD = NUM_CTX,
    parameter LINE_W = 26,
    parameter CTX_W = (NUM_CTX > 1) ? $clog2(NUM_CTX) : 1
) (
    input  wire              clk,
    input  wire              reset,
    input  wire              candidate_valid,
    input  wire [LINE_W-1:0] candidate_line,
    input  wire              demand_valid,
    input  wire [LINE_W-1:0] demand_line,
    input  wire [CTX_W-1:0]  demand_tag,
    output wire              demand_ready,
    input  wire              cache_ready,
    output wire              cache_valid,
    output wire [LINE_W-1:0] cache_line,
    output wire [CTX_W:0]    cache_tag,
    input  wire              response_fire,
    input  wire [CTX_W:0]    response_tag
);
    localparam Q_DEPTH = 16;
    localparam Q_IDX_W = $clog2(Q_DEPTH);
    localparam OCC_W = $clog2(NUM_CTX + 1);
    localparam PF_IDX_W = (BUDGET > 1) ? $clog2(BUDGET) : 1;
    reg [OCC_W-1:0] occupancy;
    reg [Q_IDX_W-1:0] head, tail;
    reg [Q_IDX_W:0] queued;
    reg [Q_DEPTH-1:0] live;
    reg [LINE_W-1:0] lines [0:Q_DEPTH-1];
    reg [NUM_CTX-1:0] demand_active;
    reg [LINE_W-1:0] demand_lines [0:NUM_CTX-1];
    reg [BUDGET-1:0] pf_active;
    reg [LINE_W-1:0] pf_lines [0:BUDGET-1];
    wire room = occupancy < OCC_W'(NUM_CTX);
    wire demand_fire = demand_valid && demand_ready;
    reg duplicate;
    reg [PF_IDX_W-1:0] free_slot;

    always @(*) begin
        duplicate = demand_fire && (demand_line == candidate_line);
        for (int i = 0; i < Q_DEPTH; ++i) begin
            duplicate |= live[i] && (lines[i] == candidate_line);
        end
        for (int i = 0; i < NUM_CTX; ++i) begin
            duplicate |= demand_active[i] && (demand_lines[i] == candidate_line);
        end
        free_slot = '0;
        for (int i = BUDGET - 1; i >= 0; --i) begin
            duplicate |= pf_active[i] && (pf_lines[i] == candidate_line);
            if (!pf_active[i]) begin
                free_slot = PF_IDX_W'(i);
            end
        end
    end

    wire pf_fire = !demand_valid && cache_ready && room
                && (32'(occupancy) < THRESHOLD) && !(&pf_active)
                && (queued != 0) && live[head];
    wire retire_head = (queued != 0) && (!live[head] || pf_fire
                    || (demand_fire && lines[head] == demand_line));
    wire enqueue = candidate_valid && !duplicate
                && ((queued < (Q_IDX_W+1)'(Q_DEPTH)) || retire_head);
    assign demand_ready = cache_ready && room;
    assign cache_valid = (demand_valid && room) || pf_fire;
    assign cache_line = pf_fire ? lines[head] : demand_line;
    assign cache_tag = pf_fire ? {1'b1, CTX_W'(free_slot)} : {1'b0, demand_tag};

    always @(posedge clk) begin
        if (reset) begin
            occupancy <= '0;
            queued <= '0;
            head <= '0;
            tail <= '0;
            live <= '0;
            pf_active <= '0;
            demand_active <= '0;
        end else begin
            case ({demand_fire || pf_fire, response_fire})
                2'b10: occupancy <= occupancy + 1'b1;
                2'b01: occupancy <= occupancy - 1'b1;
                default: ;
            endcase
            case ({enqueue, retire_head})
                2'b10: queued <= queued + 1'b1;
                2'b01: queued <= queued - 1'b1;
                default: ;
            endcase
            if (response_fire) begin
                if (response_tag[CTX_W]) begin
                    pf_active[PF_IDX_W'(response_tag)] <= 1'b0;
                end else begin
                    demand_active[response_tag[CTX_W-1:0]] <= 1'b0;
                end
            end
            if (demand_fire) begin
                demand_active[demand_tag] <= 1'b1;
                demand_lines[demand_tag] <= demand_line;
                for (int i = 0; i < Q_DEPTH; ++i) begin
                    if (live[i] && (lines[i] == demand_line)) begin
                        live[i] <= 1'b0;
                    end
                end
            end
            if (pf_fire) begin
                pf_active[free_slot] <= 1'b1;
                pf_lines[free_slot] <= lines[head];
            end
            if (retire_head) begin
                head <= head + 1'b1;
                live[head] <= 1'b0;
            end
            if (enqueue) begin
                lines[tail] <= candidate_line;
                live[tail] <= 1'b1;
                tail <= tail + 1'b1;
            end
        end
    end
endmodule
