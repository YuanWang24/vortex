module history_unit_tb;
    logic clk, reset, lookup, teach, predicted_valid;
    logic [31:0] parent;
    logic [1:0] context_id, selected, predicted;
    VX_rtu_child_history #(.NUM_CTX(4)) dut (.*);
    int clocks, checks;

    task automatic tick;
        #2; clk = 1; #2; clk = 0; #1; clocks++;
    endtask
    task automatic check(input int ctx, input logic hit, input int guess);
        context_id = 2'(ctx); #1; checks++;
        if (predicted_valid !== hit || (hit && predicted !== 2'(guess)))
            $fatal(1,"cycle=%0d ctx=%0d parent=%h expected valid=%b child=%0d got %b %0d",
                   clocks, ctx, parent, hit, guess, predicted_valid, predicted);
    endtask
    task automatic operation(input logic rd, input logic wr, input logic [31:0] address,
                             input int ctx, input int choice);
        lookup=rd; teach=wr; parent=address; context_id=2'(ctx); selected=2'(choice);
        tick(); lookup=0; teach=0;
    endtask
    localparam A = 32'h10000, B = 32'h14000, C = 32'h10010; // B aliases A's table index; C shares A's 64B line.
    initial begin
        clk=0; reset=1; lookup=0; teach=0; parent=0; context_id=0; selected=0;
        tick(); reset=0;
        for (int i=0; i<4; ++i) check(i,0,0);
        operation(1,0,A,0,0); check(0,0,0);
        operation(0,1,A,2,3); check(2,0,0); check(0,0,0); // Training alone never changes a held choice.
        operation(1,0,A,0,0); check(0,1,3);
        operation(1,0,C,1,0); check(1,0,0); check(0,1,3);
        operation(0,1,C,1,2); operation(1,0,C,1,0); check(1,1,2);
        operation(1,1,A,2,1); check(2,1,3); // Synchronous read-before-write.
        operation(1,0,A,3,0); check(3,1,1); check(2,1,3); check(0,1,3);
        operation(1,1,B,3,2); check(3,0,0); // Tag mismatch returns cold even as B replaces A.
        operation(1,0,A,0,0); check(0,0,0); check(1,1,2); check(2,1,3);
        operation(1,0,B,0,0); check(0,1,2);
        operation(1,0,C,3,0); check(3,1,2); // Distinct parent in same line survives A/B collision.
        // Exercise every table row and every child position, including valid child 0.
        for (int i=0; i<64; i++)
            operation(0,1,32'h20000 + 4*i,0,i%4);
        for (int i=0; i<64; i++) begin
            operation(1,0,32'h20000 + 4*i,i%4,0); check(i%4,1,i%4);
        end
        reset=1; lookup=1; teach=1; parent=A; selected=3; tick(); reset=0; lookup=0; teach=0;
        for (int i=0; i<4; i++) check(i,0,0);
        operation(1,0,A,1,0); check(1,0,0);
        for (int i=0; i<64; i++) begin
            operation(1,0,32'h20000 + 4*i,i%4,0); check(i%4,0,0);
        end
        $display("PASS child history unit: %0d checks over %0d clocks; all 64 rows, all four child slots, four context latches, tag collisions and read-before-write", checks, clocks);
        $finish;
    end
endmodule
