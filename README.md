# Sweep framework

Point it at a Verilog or SystemVerilog design and list the settings to try. It
takes every combination from RTL to GDS on SKY130, then reports what met timing
and what it cost in area and power.

It drives [LibreLane](https://github.com/librelane/librelane), which does the
synthesis, place and route, timing, DRC and LVS. This repo adds the sweep: run
tracking, resuming, one table for all runs, critical paths grouped by module,
and plots.

<!-- RESULTS -->

## Setup

Needs Docker, [uv](https://docs.astral.sh/uv/) and about 10 GB of disk for the
tools and the SKY130 files.

```bash
uv sync
uv run sweep.py setup                    # once: get LibreLane and SKY130
uv run sweep.py all configs/gcd.yaml     # smoke test, six small runs
```

The report is `reports/gcd/report.md`. Each run's layout is in
`runs/gcd/<run id>/runs/flow/final/gds/`.

Tool versions are pinned in [toolchain.yaml](toolchain.yaml). `setup` makes that
SKY130 version the active one in `~/.ciel`; set `PDK_ROOT` to use another folder.

## Run your own design

Copy a file from `configs/` and edit it. Nothing else changes.

```yaml
name: mycore
design:
  top: mycore               # top module
  clock: clk                # its clock port
  sources: [~/mycore/rtl/*.sv]
flow:                       # any LibreLane setting, by its LibreLane name
  USE_SLANG: true           # the better SystemVerilog front end
knobs:                      # every combination is run
  flow:
    CLOCK_PERIOD: [20, 15]  # ns
    FP_CORE_UTIL: [30, 50]  # percent of the core area filled with cells
```

| Key | Meaning |
| --- | --- |
| `design.sources`, `filelist`, `exclude` | RTL files, wildcards allowed; paths are relative to the YAML file. List packages before the files that use them |
| `design.include_dirs` | Folders for `` `include `` |
| `design.parameters`, `defines` | Fixed top-level parameters and `` `define `` values |
| `design.extra_files` | Files a setting needs, such as an SDC; refer to one as `dir::files/<name>` |
| `knobs.flow`, `parameters`, `defines` | What to sweep |
| `run.jobs`, `timeout_minutes`, `skip_steps` | Runs at a time, limit per run, LibreLane steps to leave out |
| `report.power_corner`, `module_depth`, `paths_per_corner` | Corner for power, how many hierarchy levels to group paths by, paths to read |

A parameter sweep reaches the top module's parameters only. For a constant in a
package, wrap it in `` `ifndef `` and sweep it under `defines`.

**Before a first run, look for memories.** A large array becomes flip-flops: 64 KB
is about 524,000 of them. Keep it outside the block, as
[otter_core.sv](designs/otter/otter_core.sv) does.

## Commands

| Command | What it does |
| --- | --- |
| `all` | `run`, `parse`, `paths` and `report` in order |
| `run --dry-run` | Show what would run |
| `run --screen` | Synthesis and pre-layout timing only |
| `run --best N` | Take the best N screened runs through layout |
| `run --retry-failed` | Run failed runs again |

Finished and failed runs are skipped, so the same command continues a stopped
sweep. For a big design, use `--screen`, then `--best`.

## How it works

| File | Job |
| --- | --- |
| [matrix.py](framework/matrix.py) | Reads the YAML, makes the combinations, hashes each one into a run id |
| [runner.py](framework/runner.py) | Runs jobs in parallel, one container each |
| [results.py](framework/results.py) | Works out how far a run got |
| [parse.py](framework/parse.py) | Turns a run's reports into one CSV row and decides pass or fail |
| [paths.py](framework/paths.py), [worst_paths.tcl](tcl/worst_paths.tcl) | Asks OpenSTA for the worst paths and groups them by module |
| [report.py](framework/report.py) | Plots and summary |

The reasons behind the choices are in [docs/design.md](docs/design.md).

- **A pass** is a finished layout with no setup or hold violation at any corner,
  no DRC errors and a clean LVS.
- **The nine corners** combine three cell conditions (`ss_100C_1v60` slow,
  `tt_025C_1v80` typical, `ff_n40C_1v95` fast) with three wire models (`min`,
  `nom`, `max`).

## Limitations

- Power uses the tool's default switching activity, not a real program.
- Inputs and outputs each get 20% of the clock period, LibreLane's default. That
  is a guess about what surrounds the block.
- The fmax estimate comes from one run's slack. Sweep the clock to confirm it.
- Speed is clock frequency only. A knob that changes instructions per cycle
  needs that measured separately.
- Paths are grouped by where they start and end. Synthesis removes the names of
  the logic in between.
- One clock per design, and SKY130 only.

## Tests

```bash
uv run pytest
designs/otter/check.sh    # the core-only OTTER against the original
```
