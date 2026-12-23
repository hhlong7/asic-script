#!/bin/bash
# Check otter_core.sv against the original OTTER.sv with Verilator.
#   designs/otter/check.sh [folder with OTTER233]
set -euo pipefail
otter=${1:-$HOME/Documents/Sophomore/OTTER233}
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

rtl=()
for name in OTTER otter_memory_v1_07 PC PC_MUX PC_REG REG_FILE FourMux TwoMux ALU BAG BCG \
            CU_DCDR CU_FSM ImmediateGenerator; do
    rtl+=("$otter/$name.sv")
done
cp "$otter/Test_All.mem" "$work/performance.mem"   # the name the memory module loads
verilator --binary --timing -Wno-fatal -Wno-lint -Wno-style --Mdir "$work/obj" \
    --top-module otter_core_tb "$here/otter_core.sv" "$here/otter_core_tb.sv" "${rtl[@]}" \
    > "$work/build.log" 2>&1 || { tail -20 "$work/build.log"; exit 1; }
cd "$work" && ./obj/Votter_core_tb
