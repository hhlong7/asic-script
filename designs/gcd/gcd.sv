// Smoke-test design: greatest common divisor by repeated subtraction.
// Raise start with a and b valid. done goes high when result is ready and
// stays high until the next start.
module gcd #(
    parameter int WIDTH = 16
) (
    input  logic             clk,
    input  logic             rst,
    input  logic             start,
    input  logic [WIDTH-1:0] a,
    input  logic [WIDTH-1:0] b,
    output logic [WIDTH-1:0] result,
    output logic             done
);
    logic load, step, finished;

    gcd_control control (
        .clk(clk), .rst(rst), .start(start), .finished(finished),
        .load(load), .step(step), .done(done)
    );

    gcd_datapath #(.WIDTH(WIDTH)) datapath (
        .clk(clk), .load(load), .step(step), .a(a), .b(b),
        .result(result), .finished(finished)
    );
endmodule
