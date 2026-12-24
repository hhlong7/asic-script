# Sweep framework

Point it at a Verilog or SystemVerilog design and list the settings to try. It
takes every combination from RTL to GDS on SKY130, then reports what met timing
and what it cost in area and power.

It drives [LibreLane](https://github.com/librelane/librelane), which does the
synthesis, place and route, timing, DRC and LVS. This repo adds the sweep: run
tracking, resuming, one table for all runs, critical paths grouped by module,
and plots.

## Results: the OTTER core

OTTER is a small multicycle RV32I processor from a Cal Poly course (original
top level by Diego Renato Curiel). Only the core is laid out; its memory stays outside.

![Slack at each corner for the three fastest passing runs](reports/otter-speed/slack_heatmap.png)

**It passes at 28.6 MHz** (35 ns), with 0.96 ns of setup slack and 0.025 ns of
hold slack at the worst corners, no DRC errors and a clean LVS. That was the
fastest clock tried. Its slack suggests about 30 MHz, which no run has confirmed.

**Asking for more setup margin early turned a failing 40 ns run into a passing one.**
LibreLane fixes slow paths before routing, using estimated wire delays. At 40 ns
it saw nothing to fix, then the routed design missed by 3.5 ns. Telling it to aim for
4 ns to spare (`PL_RESIZER_SETUP_SLACK_MARGIN`) fixed that for 0.1% more cell area,
and 35 ns passed too.

| Setup margin asked for | Clock | Setup slack after routing | Cell area |
| --- | --- | --- | --- |
| 0.05 ns (default) | 40 ns | -3.47 ns, **fail** | 84,889 µm² |
| 4 ns | 40 ns | 0.99 ns, pass | 84,983 µm² |
| 4 ns | 35 ns | 0.96 ns, pass | 85,204 µm² |

**The default hold margin costs 12% more cell area.** At 50 ns, a hold margin of
0.1 ns added 1,031 buffers and 0.02 ns added 32. Both pass at all nine corners,
but 0.02 leaves only 0.025 ns to spare.

**The slowest path is an instruction bit in, through the register file and ALU, to
the address output**, all in one cycle. Registering that address is the first
thing to try for more speed, though it would change how the core talks to memory.

The runs also have about 400 maximum-slew and 4 maximum-capacitance warnings
each. These are not part of the pass rule here and would need fixing before
making a chip.

Full reports: [OTTER hold margin](reports/otter/report.md),
[OTTER speed](reports/otter-speed/report.md), [GCD](reports/gcd/report.md).
To reproduce them, run `uv run sweep.py all` on the matching file in `configs/`.
The OTTER files expect the core's RTL, which is not in this repo; edit the paths
to point at your copy.

## Setup

Needs Docker, [uv](https://docs.astral.sh/uv/) and about 10 GB of disk for the
tools and the SKY130 files. Developed on an Apple silicon Mac; not yet tried on
another machine.

```bash
git clone https://github.com/hhlong7/asic-script.git
cd asic-script
uv sync
uv run sweep.py setup                    # once: get LibreLane and SKY130
uv run sweep.py all configs/gcd.yaml     # smoke test, six small runs
```

Docker must be running. The report is `reports/gcd/report.md`.

Tool versions are pinned in [toolchain.yaml](toolchain.yaml). `setup` makes that
SKY130 version the active one in `~/.ciel`; set `PDK_ROOT` to use another folder.

## How to run your own design

Your design can stay in its own folder. You only add one config file here.
Simulate the design first: this flow checks that it can be built and meets
timing, not that it does the right thing.

**1. Write a config.** Save this as `configs/mycore.yaml` with your own names:

```yaml
name: mycore
design:
  top: mycore               # top module
  clock: clk                # its clock port
  sources: [~/mycore/rtl/*.sv]
flow:                       # any LibreLane setting, by its LibreLane name
  USE_SLANG: true           # the better SystemVerilog front end
  FP_CORE_UTIL: 40          # percent of the core area filled with cells
knobs:                      # every combination is run
  flow:
    CLOCK_PERIOD: [50, 40, 30]   # ns
run:
  jobs: 3                   # runs at the same time
```

**2. Preview.** Lists the runs without starting any:

```bash
uv run sweep.py run configs/mycore.yaml --dry-run
```

**3. Quick check.** Synthesis and pre-layout timing only. It finds wrong paths and
code that does not synthesize before you spend time on layout:

```bash
uv run sweep.py run configs/mycore.yaml --screen
```

**4. Run everything.** If it stops, run it again and it continues:

```bash
uv run sweep.py all configs/mycore.yaml
```

**5. Read the report and take the GDS.** `reports/mycore/report.md` lists every run
with its timing, area, power and slowest paths. Pick a run marked **pass**; its
layout is in `runs/mycore/<run id>/runs/flow/final/gds/`. A failed run can have a
GDS too, so check the result first.

`runs/` can reach several GB and is not in git. Copy out any GDS you want before
deleting it. After that, `run` starts from zero. Do not use `parse` or `paths`
until you have run the sweep again: they only see the runs that are still there.

### If something goes wrong

| Problem | Try |
| --- | --- |
| Every run fails setup | Longer clock periods |
| Every run passes | Shorter clock periods |
| Timing is fine before routing, then fails | Set `PL_RESIZER_SETUP_SLACK_MARGIN` to a bit more than the miss |
| Stuck adding hold buffers | Copy the `RSZ_CORNERS`, `CTS_CORNERS` and `PL_RESIZER_HOLD_SLACK_MARGIN` lines from [otter-speed.yaml](configs/otter-speed.yaml) |
| Huge area or very slow synthesis | Look for a memory inside the block (see below) |
| A run failed and you fixed the cause | Add `--retry-failed` |

### All config keys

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
- Max slew and max capacitance violations are in the CSV but do not fail a run.
- Run times and `timeout_minutes` count time the computer spends asleep. On a
  laptop, keep it plugged in with the lid open and start with `caffeinate -i`. The
  times in the OTTER speed report are inflated by this.

## Tests

```bash
uv run pytest
designs/otter/check.sh    # the core-only OTTER against the original
```
