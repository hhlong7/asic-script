# Sweep report: otter

6 runs: 2 passed, 4 finished layout but failed a check, 0 have no finished layout.

A pass is a finished layout with no setup or hold violation at any of the 9 corners, no DRC errors and a clean LVS.

Tools: LibreLane 3.0.19, sky130A (sky130_fd_sc_hd).

## Cost against speed

![Area and power against clock](pareto.png)

Each line joins the passing runs that no other run beats on both speed and cost. Power is at nom_tt_025C_1v80 with the tool's default activity, not a real workload.

## Fmax

![Fmax per configuration](fmax.png)

| Configuration | Fastest clock passed (MHz) | Estimate (MHz) |
| --- | --- | --- |
| hold margin 0.02 | 20.0 | 29.1 |
| hold margin 0.1 | 20.0 | 29.0 |

The estimate is the clock at which the worst setup slack of a finished layout would be zero, taking the best run of each configuration. No run was made at that clock, and it ignores hold and DRC.

## Slack by corner

![Slack heatmap](slack_heatmap.png)

## Runs

| Run | PL_RESIZER_HOLD_SLACK_MARGIN | CLOCK_PERIOD | Result | Setup slack (ns) | Hold slack (ns) | Timing stage | Cell area (µm²) | Power (mW) | Time (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `0d63aec053ba` | 0.02 | 50 | pass | 2.533 | 0.025 | post-layout | 84889 | 1.865 | 630 |
| `2ab329f14dc6` | 0.02 | 40 | **fail**: setup violated by 3.467 ns at max_ss_100C_1v60 | -3.467 | 0.025 | post-layout | 84889 | 2.332 | 636 |
| `fb6a1c6137c7` | 0.02 | 30 | **fail**: setup violated by 2.581 ns at max_ss_100C_1v60 | -2.581 | 0.025 | post-layout | 84841 | 3.137 | 713 |
| `02bdfe1e5c48` | 0.1 | 50 | pass | 2.055 | 0.119 | post-layout | 94911 | 1.897 | 763 |
| `45a2ffc56446` | 0.1 | 40 | **fail**: setup violated by 3.945 ns at max_ss_100C_1v60 | -3.945 | 0.119 | post-layout | 94911 | 2.371 | 770 |
| `4565f3fe398b` | 0.1 | 30 | **fail**: setup violated by 2.665 ns at max_ss_100C_1v60 | -2.665 | 0.118 | post-layout | 94846 | 3.164 | 796 |

## Critical paths by module

The worst setup paths at each run's worst corner, one per endpoint, grouped by the modules they start and end in. Every corner is in `path_groups.csv`.

| Run | Corner | From | To | Paths | Worst slack (ns) | Worst path |
| --- | --- | --- | --- | --- | --- | --- |
| hold margin 0.02, 50 ns | max_ss_100C_1v60 | (chip pins) | (chip pins) | 32 | 2.533 | `port:IMEM_RDATA[22]` to `port:IOBUS_ADDR[30]` |
| hold margin 0.02, 50 ns | max_ss_100C_1v60 | (chip pins) | OTTER_REG_FILE | 18 | 12.126 | `port:IMEM_RDATA[22]` to `OTTER_REG_FILE.ram[30][30]` |
| hold margin 0.02, 40 ns | max_ss_100C_1v60 | (chip pins) | (chip pins) | 32 | -3.467 | `port:IMEM_RDATA[22]` to `port:IOBUS_ADDR[30]` |
| hold margin 0.02, 40 ns | max_ss_100C_1v60 | (chip pins) | OTTER_REG_FILE | 18 | 4.126 | `port:IMEM_RDATA[22]` to `OTTER_REG_FILE.ram[30][30]` |
| hold margin 0.02, 30 ns | max_ss_100C_1v60 | (chip pins) | (chip pins) | 32 | -2.581 | `port:IMEM_RDATA[23]` to `port:IOBUS_ADDR[0]` |
| hold margin 0.02, 30 ns | max_ss_100C_1v60 | (chip pins) | OTTER_ALU_MUXB | 18 | -0.012 | `port:IMEM_RDATA[15]` to `OTTER_ALU_MUXB.THREE[22]` |
| hold margin 0.1, 50 ns | max_ss_100C_1v60 | (chip pins) | (chip pins) | 32 | 2.055 | `port:IMEM_RDATA[22]` to `port:IOBUS_ADDR[30]` |
| hold margin 0.1, 50 ns | max_ss_100C_1v60 | (chip pins) | OTTER_REG_FILE | 18 | 11.664 | `port:IMEM_RDATA[22]` to `OTTER_REG_FILE.ram[30][30]` |
| hold margin 0.1, 40 ns | max_ss_100C_1v60 | (chip pins) | (chip pins) | 32 | -3.945 | `port:IMEM_RDATA[22]` to `port:IOBUS_ADDR[30]` |
| hold margin 0.1, 40 ns | max_ss_100C_1v60 | (chip pins) | OTTER_REG_FILE | 18 | 3.664 | `port:IMEM_RDATA[22]` to `OTTER_REG_FILE.ram[30][30]` |
| hold margin 0.1, 30 ns | max_ss_100C_1v60 | (chip pins) | (chip pins) | 32 | -2.665 | `port:IMEM_RDATA[23]` to `port:IOBUS_ADDR[0]` |
| hold margin 0.1, 30 ns | max_ss_100C_1v60 | (chip pins) | OTTER_ALU_MUXB | 18 | -0.108 | `port:IMEM_RDATA[23]` to `OTTER_ALU_MUXB.THREE[22]` |
