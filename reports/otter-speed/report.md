# Sweep report: otter-speed

3 runs: 3 passed, 0 finished layout but failed a check, 0 have no finished layout.

A pass is a finished layout with no setup or hold violation at any of the 9 corners, no DRC errors and a clean LVS.

Tools: LibreLane 3.0.19, sky130A (sky130_fd_sc_hd).

## Cost against speed

![Area and power against clock](pareto.png)

Each line joins the passing runs that no other run beats on both speed and cost. Power is at nom_tt_025C_1v80 with the tool's default activity, not a real workload.

## Fmax

![Fmax per configuration](fmax.png)

| Configuration | Fastest clock passed (MHz) | Estimate (MHz) |
| --- | --- | --- |
| default | 28.6 | 29.9 |

The estimate is the clock at which the worst setup slack of a finished layout would be zero, taking the best run of each configuration. No run was made at that clock, and it ignores hold and DRC.

## Slack by corner

![Slack heatmap](slack_heatmap.png)

## Runs

| Run | CLOCK_PERIOD | Result | Setup slack (ns) | Hold slack (ns) | Timing stage | Cell area (µm²) | Power (mW) | Time (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `3381da7f750c` | 40 | pass | 0.990 | 0.025 | post-layout | 84983 | 2.352 | 3640 |
| `4cebefd1d6d5` | 37 | pass | 0.980 | 0.026 | post-layout | 85074 | 2.548 | 4144 |
| `75d96b9cbed6` | 35 | pass | 0.955 | 0.025 | post-layout | 85204 | 2.696 | 4190 |

## Critical paths by module

The worst setup paths at each run's worst corner, one per endpoint, grouped by the modules they start and end in. Every corner is in `path_groups.csv`.

| Run | Corner | From | To | Paths | Worst slack (ns) | Worst path |
| --- | --- | --- | --- | --- | --- | --- |
| 40 ns | max_ss_100C_1v60 | (chip pins) | (chip pins) | 32 | 0.990 | `port:IMEM_RDATA[24]` to `port:IOBUS_ADDR[30]` |
| 40 ns | max_ss_100C_1v60 | (chip pins) | OTTER_ALU_MUXB | 11 | 6.492 | `port:IMEM_RDATA[17]` to `OTTER_ALU_MUXB.THREE[22]` |
| 40 ns | max_ss_100C_1v60 | (chip pins) | OTTER_REG_FILE | 7 | 7.105 | `port:IMEM_RDATA[20]` to `OTTER_REG_FILE.ram[25][4]` |
| 37 ns | max_ss_100C_1v60 | (chip pins) | (chip pins) | 32 | 0.980 | `port:IMEM_RDATA[24]` to `port:IOBUS_ADDR[30]` |
| 37 ns | max_ss_100C_1v60 | (chip pins) | OTTER_ALU_MUXB | 18 | 5.003 | `port:IMEM_RDATA[17]` to `OTTER_ALU_MUXB.THREE[22]` |
| 35 ns | max_ss_100C_1v60 | (chip pins) | (chip pins) | 32 | 0.955 | `port:IMEM_RDATA[19]` to `port:IOBUS_ADDR[31]` |
| 35 ns | max_ss_100C_1v60 | (chip pins) | OTTER_ALU_MUXB | 18 | 3.476 | `port:IMEM_RDATA[17]` to `OTTER_ALU_MUXB.THREE[22]` |
