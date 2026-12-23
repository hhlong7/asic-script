# Design

## Goal

Point the tool at any RTL design, list the knobs to try, and get a GDS per
configuration plus a table and plots of what met timing and what it cost.
A new design needs a new YAML file and no Python changes.

## Approach

Python starts the `librelane` command in Docker, one container per run.

| Option | Why / why not |
| --- | --- |
| **LibreLane command per run (chosen)** | Same on Mac and Linux, and any run can be repeated by hand from its folder |
| LibreLane's Python API | Finer control, but depends on LibreLane internals |
| Makefile | Weak at hashing, resuming and recording failures |

## Rules

1. **Run identity.** A run's folder name is a hash of its settings, the RTL
   contents and the tool versions. Change any of them and it is a new run.
2. **The RTL is copied into the run folder.** Editing the design during a long
   sweep cannot change a run that is already queued.
3. **Progress comes from finished steps, not the exit code.** LibreLane exits
   with 2 both when a finished layout misses timing and when placement crashes.
4. **Every timing number has a stage.** A stopped run still has pre-layout
   timing under the same metric names as a finished one.
5. **Passing** means a finished layout, no setup or hold violation at any
   corner, no DRC errors and a clean LVS.
6. **Fmax.** "Met" is the fastest clock a passing run was given. "Estimated" is
   the clock at which a finished layout's worst setup slack would be zero. It
   allows for input and output delays being a percentage of the period. The two
   are never mixed.

## Out of scope

An autotuner, tapeout, and changing a design's RTL.
