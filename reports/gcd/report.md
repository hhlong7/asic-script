# Sweep report: gcd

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
| WIDTH 8 | 100.0 | 179.4 |
| WIDTH 16 | 100.0 | 151.1 |

The estimate is the clock at which the worst setup slack of a finished layout would be zero, taking the best run of each configuration. No run was made at that clock, and it ignores hold and DRC.

## Slack by corner

![Slack heatmap](slack_heatmap.png)

## Runs

| Run | CLOCK_PERIOD | WIDTH | Result | Setup slack (ns) | Hold slack (ns) | Timing stage | Cell area (µm²) | Power (mW) | Time (s) |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `9a36245a78eb` | 10 | 8 | pass | 3.663 | 0.110 | post-layout | 2100 | 0.815 | 80 |
| `6fd07dd94993` | 10 | 16 | pass | 1.028 | 0.114 | post-layout | 4332 | 1.849 | 89 |
| `db3ab72aa30d` | 6 | 8 | **fail**: setup violated by 0.031 ns at max_ss_100C_1v60 | -0.031 | 0.111 | post-layout | 2141 | 1.414 | 80 |
| `1a518eb7e716` | 6 | 16 | **fail**: setup violated by 0.620 ns at max_ss_100C_1v60 | -0.620 | 0.115 | post-layout | 4556 | 3.406 | 98 |
| `ce6d9727f44f` | 4 | 8 | **fail**: setup violated by 1.573 ns at max_ss_100C_1v60 | -1.573 | 0.113 | post-layout | 2312 | 2.405 | 84 |
| `9e5f3d03807c` | 4 | 16 | **fail**: setup violated by 2.619 ns at max_ss_100C_1v60 | -2.619 | 0.113 | post-layout | 4611 | 5.160 | 100 |

## Critical paths by module

The worst setup paths at each run's worst corner, one per endpoint, grouped by the modules they start and end in. Every corner is in `path_groups.csv`.

| Run | Corner | From | To | Paths | Worst slack (ns) | Worst path |
| --- | --- | --- | --- | --- | --- | --- |
| 10 ns, WIDTH 8 | max_ss_100C_1v60 | datapath | datapath | 16 | 3.663 | `datapath.y[1]` to `datapath.y[7]` |
| 10 ns, WIDTH 8 | max_ss_100C_1v60 | datapath | (chip pins) | 8 | 4.858 | `datapath.y[7]` to `port:result[7]` |
| 10 ns, WIDTH 8 | max_ss_100C_1v60 | (chip pins) | (top level) | 1 | 5.366 | `port:start` to `done` |
| 10 ns, WIDTH 16 | max_ss_100C_1v60 | datapath | datapath | 32 | 1.028 | `datapath.y[1]` to `datapath.x[0]` |
| 10 ns, WIDTH 16 | max_ss_100C_1v60 | (chip pins) | control | 1 | 4.159 | `port:start` to `control.busy` |
| 10 ns, WIDTH 16 | max_ss_100C_1v60 | (chip pins) | (top level) | 1 | 4.260 | `port:start` to `done` |
| 6 ns, WIDTH 8 | max_ss_100C_1v60 | datapath | datapath | 16 | -0.031 | `datapath.x[0]` to `datapath.y[7]` |
| 6 ns, WIDTH 8 | max_ss_100C_1v60 | datapath | (top level) | 1 | 1.375 | `datapath.y[1]` to `done` |
| 6 ns, WIDTH 8 | max_ss_100C_1v60 | datapath | (chip pins) | 8 | 1.482 | `datapath.y[1]` to `port:result[1]` |
| 6 ns, WIDTH 16 | max_ss_100C_1v60 | datapath | datapath | 32 | -0.620 | `datapath.y[6]` to `datapath.x[0]` |
| 6 ns, WIDTH 16 | max_ss_100C_1v60 | datapath | (top level) | 1 | 0.617 | `datapath.y[6]` to `done` |
| 6 ns, WIDTH 16 | max_ss_100C_1v60 | datapath | control | 1 | 0.688 | `datapath.y[6]` to `control.busy` |
| 4 ns, WIDTH 8 | max_ss_100C_1v60 | datapath | datapath | 16 | -1.573 | `datapath.y[1]` to `datapath.x[7]` |
| 4 ns, WIDTH 8 | max_ss_100C_1v60 | datapath | (top level) | 1 | -0.512 | `datapath.y[1]` to `done` |
| 4 ns, WIDTH 8 | max_ss_100C_1v60 | datapath | control | 1 | -0.271 | `datapath.y[1]` to `control.busy` |
| 4 ns, WIDTH 16 | max_ss_100C_1v60 | datapath | datapath | 32 | -2.619 | `datapath.y[2]` to `datapath.y[5]` |
| 4 ns, WIDTH 16 | max_ss_100C_1v60 | datapath | (top level) | 1 | -0.763 | `datapath.x[4]` to `done` |
| 4 ns, WIDTH 16 | max_ss_100C_1v60 | (chip pins) | control | 1 | -0.721 | `port:start` to `control.busy` |
