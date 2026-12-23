// Two states: idle (waiting for start) and busy (subtracting).
module gcd_control (
    input  logic clk,
    input  logic rst,
    input  logic start,
    input  logic finished,
    output logic load,
    output logic step,
    output logic done
);
    logic busy;

    assign load = start && !busy;
    assign step = busy && !finished;

    always_ff @(posedge clk) begin
        if (rst) begin
            busy <= 1'b0;
            done <= 1'b0;
        end else if (load) begin
            busy <= 1'b1;
            done <= 1'b0;
        end else if (busy && finished) begin
            busy <= 1'b0;
            done <= 1'b1;
        end
    end
endmodule
