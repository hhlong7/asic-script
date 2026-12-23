// Subtracts the smaller number from the larger until one of them is zero.
module gcd_datapath #(
    parameter int WIDTH = 16
) (
    input  logic             clk,
    input  logic             load,
    input  logic             step,
    input  logic [WIDTH-1:0] a,
    input  logic [WIDTH-1:0] b,
    output logic [WIDTH-1:0] result,
    output logic             finished
);
    logic [WIDTH-1:0] x, y;

    assign finished = (x == 0) || (y == 0);
    assign result   = x | y;  // one of them is zero when finished

    always_ff @(posedge clk) begin
        if (load) begin
            x <= a;
            y <= b;
        end else if (step) begin
            if (x >= y) x <= x - y;
            else        y <= y - x;
        end
    end
endmodule
