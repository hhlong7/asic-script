// Runs the original OTTER and otter_core side by side on the same program and
// compares their buses and program counters every cycle.
`timescale 1ns / 1ps
module otter_core_tb;
    logic clk = 0, rst = 1;
    logic [31:0] io_in = 0;
    logic wr_a, wr_b;
    logic [31:0] out_a, addr_a, out_b, addr_b, irdata, drdata;
    logic irden, drden, dwe, dsign;
    logic [13:0] iaddr;
    logic [1:0] dsize;
    int cycles = 0, errors = 0, stores = 0, io_writes = 0, failures = 0;
    logic [13:0] highest = 0;

    OTTER original (.RST(rst), .CLK(clk), .IOBUS_IN(io_in), .IOBUS_WR(wr_a),
                    .IOBUS_OUT(out_a), .IOBUS_ADDR(addr_a));

    otter_core core (.CLK(clk), .RST(rst), .IMEM_RDEN(irden), .IMEM_ADDR(iaddr),
                     .IMEM_RDATA(irdata), .DMEM_RDEN(drden), .DMEM_WE(dwe),
                     .IOBUS_ADDR(addr_b), .IOBUS_OUT(out_b), .DMEM_SIZE(dsize),
                     .DMEM_SIGN(dsign), .DMEM_RDATA(drdata));
    Memory memory (.MEM_CLK(clk), .MEM_RDEN1(irden), .MEM_RDEN2(drden), .MEM_WE2(dwe),
                   .MEM_ADDR1(iaddr), .MEM_ADDR2(addr_b), .MEM_DIN2(out_b), .MEM_SIZE(dsize),
                   .MEM_SIGN(dsign), .IO_IN(io_in), .IO_WR(wr_b), .MEM_DOUT1(irdata),
                   .MEM_DOUT2(drdata));

    always #5 clk = ~clk;
    initial begin repeat (3) @(posedge clk); #1 rst = 0; end

    // Switches 0 to 2 pause the program, so keep them off and vary the rest.
    always @(negedge clk) if (!rst) begin
        cycles++;
        io_in = {$urandom} & 32'hFFFF_FFF8;
        stores += 32'(dwe);
        io_writes += 32'(wr_b);
        // The program shows -1 on the display when one of its tests fails.
        failures += 32'(wr_b && addr_b == 32'h1100_0040 && out_b == 32'hFFFF_FFFF);
        if (iaddr > highest) highest = iaddr;
        if (original.pc_out !== core.pc_out || wr_a !== wr_b || out_a !== out_b
            || addr_a !== addr_b || original.ir !== core.ir) begin
            errors++;
            if (errors < 5) $display("mismatch at cycle %0d, pc %h / %h", cycles,
                                     original.pc_out, core.pc_out);
        end
        if (cycles == 200000) begin
            $display("%s: %0d cycles, %0d stores, %0d IO writes, %0d program failures, highest word %0d, final pc %h, %0d mismatches",
                     errors == 0 && failures == 0 && stores > 100 ? "PASS" : "FAIL", cycles, stores, io_writes, failures, highest,
                     core.pc_out, errors);
            $finish;
        end
    end
endmodule
