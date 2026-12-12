module return_buffer_tb;
    localparam LINE_W = 26;
    localparam DATA_W = 512;
    localparam TAG_W = 2;
    logic clk, reset, req_valid, req_ready, issue_demand_valid, issue_demand_ready;
    logic [LINE_W-1:0] req_line, candidate_line, pf_issue_line;
    logic [TAG_W-1:0] req_tag, cache_demand_tag, rsp_tag;
    logic [DATA_W-1:0] pf_return_data, cache_demand_data, rsp_data;
    logic candidate_saved, pf_issue_fire, pf_return_fire, cache_demand_valid;
    logic cache_demand_ready, rsp_valid, rsp_ready;
    int checks, served, holds, cycles;

    VX_rtu_prefetch_buffer #(.LINE_W(LINE_W), .DATA_W(DATA_W), .TAG_W(TAG_W)) dut (.*);

    // Every byte position contributes to an observable 512-bit comparison.
    function automatic logic [511:0] payload(input int line_number);
        logic [511:0] value;
        for (int b = 0; b < 64; ++b)
            value[8*b+:8] = 8'((line_number * 73 + b * 17) ^ (line_number >> 3) ^ b);
        return value;
    endfunction

    task automatic verify(input logic condition, input string description);
        checks++;
        if (condition !== 1'b1)
            $fatal(1, "cycle %0d: %s", cycles, description);
    endtask
    task automatic tick;
        #2; clk = 1; #2; clk = 0; #1; cycles++;
    endtask
    task automatic idle;
        req_valid = 0; req_line = '0; req_tag = '0;
        pf_issue_fire = 0; pf_issue_line = '0; pf_return_fire = 0; pf_return_data = '0;
        cache_demand_valid = 0; cache_demand_tag = '0; cache_demand_data = '0;
        candidate_line = '0; rsp_ready = 1; issue_demand_ready = 1;
    endtask
    task automatic clear_buffer;
        idle(); reset = 1; tick(); reset = 0; #1;
        verify(!rsp_valid, "reset cleared any pending reply");
    endtask
    task automatic issue_pf(input int line_number);
        idle(); pf_issue_fire = 1; pf_issue_line = LINE_W'(line_number); tick(); idle();
    endtask
    task automatic inject_fill(input int line_number);
        idle(); pf_return_fire = 1; pf_return_data = payload(line_number); tick(); idle();
    endtask
    task automatic fill_line(input int line_number);
        issue_pf(line_number); inject_fill(line_number);
    endtask
    task automatic demand(input int line_number, input int tag);
        req_valid = 1; req_line = LINE_W'(line_number); req_tag = TAG_W'(tag);
    endtask
    task automatic expect_reply(input int line_number, input int tag);
        #1; verify(rsp_valid && rsp_tag == TAG_W'(tag) && rsp_data == payload(line_number),
                   "all 64 bytes and context tag match");
        served++;
    endtask
    task automatic probe(input int line_number, input logic expected);
        candidate_line = LINE_W'(line_number); #1;
        verify(candidate_saved == expected, "candidate residency filter matches FIFO contents");
    endtask
    task automatic expect_hit(input int line_number, input int tag);
        idle(); demand(line_number, tag); issue_demand_ready = 0; #1;
        verify(req_ready && !issue_demand_valid && dut.hit_fire, "hit generates no cache demand");
        tick(); idle(); expect_reply(line_number, tag); tick(); idle();
    endtask

    initial begin
        clk = 0; clear_buffer();
        // Ordinary miss and response pass through with unchanged ready/valid timing.
        demand(100, 3); issue_demand_ready = 0; #1;
        verify(!req_ready && issue_demand_valid, "cold miss obeys issue backpressure");
        issue_demand_ready = 1; #1; verify(req_ready && issue_demand_valid, "cold miss issues");
        tick(); idle(); cache_demand_valid = 1; cache_demand_data = payload(100); cache_demand_tag = 3;
        expect_reply(100, 3); tick(); idle(); probe(100, 0);

        // Capacity is exactly 32 lines; hits and duplicate fills leave insertion order intact.
        for (int i = 0; i < 32; ++i) fill_line(i);
        for (int i = 0; i < 32; ++i) begin probe(i, 1); expect_hit(i, i % 4); end
        fill_line(15);
        issue_pf(32); idle(); pf_return_fire = 1; pf_return_data = payload(32);
        demand(0, 2); #1; verify(dut.hit_fire && dut.fill_new, "lookup races FIFO eviction");
        tick(); idle(); expect_reply(0, 2); tick(); idle();
        probe(0, 0);
        for (int i = 1; i <= 32; ++i) probe(i, 1);
        for (int i = 33; i < 257; ++i) begin
            fill_line(i); probe(i - 32, 0); probe(i - 31, 1); probe(i, 1);
            if (i % 8 == 0) expect_hit(i - 17, i % 4);
        end

        clear_buffer(); issue_pf(301); demand(301, 1); #1;
        verify(dut.join_fire && !issue_demand_valid, "first context joins speculative request");
        tick(); idle(); demand(310, 3); #1;
        verify(req_ready && issue_demand_valid, "unrelated demand can issue while join waits");
        tick(); idle(); demand(301, 2); #1;
        verify(!req_ready && !issue_demand_valid, "second identical demand waits without reissuing");
        pf_return_fire = 1; pf_return_data = payload(301); tick();
        pf_return_fire = 0; #1; expect_reply(301, 1);
        verify(dut.hit_fire && req_ready, "waiting second context now hits resident line");
        tick(); idle(); expect_reply(301, 2); tick(); idle();

        issue_pf(302); demand(302, 3); pf_return_fire = 1; pf_return_data = payload(302);
        #1; verify(dut.join_fire && !issue_demand_valid, "same-cycle return/demand overlap");
        tick(); idle(); rsp_ready = 0;
        repeat (3) begin expect_reply(302, 3); tick(); holds++; end
        rsp_ready = 1; expect_reply(302, 3); tick(); idle();

        // A new local response cannot replace an external response stalled at the output.
        fill_line(303); cache_demand_valid = 1; cache_demand_tag = 1;
        cache_demand_data = payload(888); rsp_ready = 0; demand(303, 2);
        #1; expect_reply(888, 1); verify(!cache_demand_ready && dut.hit_fire, "stalled external, local hit");
        tick(); req_valid = 0;
        repeat (3) begin expect_reply(888, 1); tick(); holds++; end
        rsp_ready = 1; #1; expect_reply(888, 1); verify(cache_demand_ready, "external grant retained");
        tick(); idle(); expect_reply(303, 2); tick(); idle();

        // Conversely a held local result must block external demand responses.
        demand(303, 0); tick(); idle(); rsp_ready = 0; cache_demand_valid = 1;
        cache_demand_tag = 1; cache_demand_data = payload(889);
        #1; expect_reply(303, 0); verify(!cache_demand_ready, "held local response owns output");
        tick(); rsp_ready = 1; expect_reply(303, 0); tick(); expect_reply(889, 1); tick(); idle();

        // Reset forgets the complete previous scene and the waiting prefetch context.
        issue_pf(304); demand(304, 3); tick(); clear_buffer(); probe(303, 0);
        inject_fill(304); probe(304, 0); #1;
        verify(!rsp_valid, "stray prefetch return after reset cannot satisfy a stale context");
        // Same line address can now legitimately name different read-only data.
        issue_pf(303); pf_return_fire = 1; pf_return_data = payload(399);
        tick(); idle(); demand(303, 2); tick(); idle(); expect_reply(399, 2);
        tick(); idle();
        $display("PASS return buffer: %0d assertions, %0d full-line response observations, %0d stalled cycles checked, %0d clocks", checks, served, holds, cycles);
        $finish;
    end
endmodule
