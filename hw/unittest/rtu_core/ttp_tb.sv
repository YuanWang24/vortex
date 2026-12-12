// Standalone behavioral test of the stack scanner and cache-port admission.
module ttp_tb;
    reg clk = 0, reset = 1;
    task tick;
        #4; clk = 1; #1; clk = 0; #1;
    endtask

    reg [1:0] ctx = 0;
    reg new_walk = 0, push = 0, pop = 0;
    reg [4:0] depth_before = 0, floor_depth = 0;
    reg [7:0] pushed_line = 0;
    wire walk_valid;
    wire [7:0] walk_line;
    VX_rtu_prefetch_walk #(.LINE_W(8)) walk (
        .clk(clk), .reset(reset), .ctx(ctx), .new_walk(new_walk), .push(push),
        .pop(pop), .depth_before(depth_before), .floor_depth(floor_depth),
        .pushed_line(pushed_line), .candidate_valid(walk_valid), .candidate_line(walk_line)
    );

    reg candidate_valid = 0, demand_valid = 0, cache_ready = 0, response_fire = 0;
    reg [7:0] candidate_line = 0, demand_line = 0;
    reg [1:0] demand_tag = 0;
    reg [2:0] response_tag = 0;
    wire demand_ready, cache_valid;
    wire [7:0] cache_line;
    wire [2:0] cache_tag;
    VX_rtu_prefetch_issue #(.LINE_W(8), .BUDGET(2), .THRESHOLD(3)) issue (.*);

    task check(input logic condition, input string failure);
        if (condition !== 1'b1) begin
            $fatal(1, "%s", failure);
        end
    endtask
    task add_line(input logic [7:0] line);
        candidate_line = line; candidate_valid = 1; tick; candidate_valid = 0;
    endtask
    task check_issue(input logic [2:0] tag_id, input logic [7:0] line);
        #1;
        check(cache_valid && cache_tag == tag_id && cache_line == line, "wrong issued request");
    endtask
    task take_pop(input logic [4:0] sp, input int count);
        pop = 1; depth_before = sp; tick; pop = 0;
        for (int i = 0; i < count; ++i) begin
            tick;
            check(walk_valid && walk_line == 8'(32'(sp) - 2 - i + 100), "wrong stack candidate");
        end
        tick;
        check(!walk_valid, "unexpected extra candidate");
    endtask
    initial begin
        tick; reset = 0;
        // The first two pops see one and two entries; the third scans up to
        // sixteen and stops at the BLAS floor, excluding the current demand.
        for (int i = 0; i < 16; ++i) begin
            push = 1; depth_before = 5'(i); pushed_line = 8'(100+i); tick;
        end
        push = 0; floor_depth = 2;
        take_pop(16, 1); take_pop(15, 2); take_pop(14, 11);
        // Each context tracks its own streak. A push clears prior pop history.
        ctx = 1; floor_depth = 0; take_pop(1, 0);
        ctx = 0; push = 1; depth_before = 13; pushed_line = 113; tick; push = 0;
        take_pop(14, 1);
        new_walk = 1; tick; new_walk = 0;
        floor_depth = 4; take_pop(5, 0);

        // Backpressure retains hints. Demand has priority and cancels any
        // queued copy. A duplicate candidate consumes one FIFO position.
        add_line(40); add_line(40); add_line(41); add_line(42);
        cache_ready = 1; demand_valid = 1; demand_tag = 0; demand_line = 41;
        check_issue(0,41); tick;
        demand_tag = 1; demand_line = 80;
        check_issue(1,80); tick;
        demand_tag = 2; demand_line = 81;
        check_issue(2,81); tick; demand_valid = 0;
        #1; check(!cache_valid, "gate failed at exact threshold");
        demand_valid = 1; demand_tag = 3; demand_line = 82;
        check_issue(3,82); tick;
        #1; check(!demand_ready && !cache_valid, "physical outstanding limit exceeded");
        demand_valid = 0;
        response_fire = 1; response_tag = 0; tick;
        #1; check(!cache_valid, "gate opened at equality after response");
        response_tag = 1; tick; response_fire = 0;
        check_issue(4,40); tick;
        response_fire = 1; response_tag = 2; tick; response_fire = 0;
        check_issue(5,42); tick;
        response_fire = 1; response_tag = 3; tick; response_fire = 0;
        add_line(42); add_line(43); #1;
        check(!cache_valid, "prefetch exceeded budget or reissued in flight");
        response_fire = 1; response_tag = 5; tick; response_fire = 0;
        check_issue(5,43); tick;
        // Flush outstanding reads in a different order than issue.
        response_fire = 1; response_tag = 4; tick;
        response_tag = 5; tick; response_fire = 0;
        #1; check(!cache_valid, "unexpected duplicate prefetch");
        $display("PASS: stack lookahead, BLAS floor, per-context reset, demand priority, threshold, retry, budget, duplicate suppression, tagged returns");
        $finish;
    end
endmodule
