module gcd_tb;
    logic clk = 0, rst = 1, start = 0, done;
    logic [15:0] a, b, result;
    int errors = 0;
    gcd dut (.*);
    always #5 clk = ~clk;

    task automatic check(input logic [15:0] in_a, in_b, expected);
        @(negedge clk) a = in_a; b = in_b; start = 1;
        @(negedge clk) start = 0;
        wait (done);
        if (result !== expected) begin
            errors++;
            $display("FAIL gcd(%0d, %0d) = %0d, expected %0d", in_a, in_b, result, expected);
        end
    endtask

    initial begin
        repeat (2) @(negedge clk);
        rst = 0;
        check(48, 36, 12);
        check(17, 5, 1);
        check(0, 9, 9);
        check(65535, 255, 255);
        if (errors == 0) $display("PASS");
        $finish;
    end
    initial begin #100000 $display("FAIL timeout"); $finish; end
endmodule
