"""Turn each run's reports into one CSV row."""
import csv
import json
import re
from pathlib import Path

from framework import results

DEFAULT_POWER_CORNER = "nom_tt_025C_1v80"
CHECKS = {   # column -> LibreLane metric; all must be 0 for a run to pass
    "route_drc": "route__drc_errors",
    "magic_drc": "magic__drc_error__count",
    "klayout_drc": "klayout__drc_error__count",
    "lvs_errors": "design__lvs_error__count",
}
WARNINGS = {
    "antenna_violations": "route__antenna_violation__count",
    "max_slew_violations": "design__max_slew_violation__count",
    "max_cap_violations": "design__max_cap_violation__count",
}
FIXED_COLUMNS = [
    "status", "passed", "why_not", "timing_stage", "clock_mhz", "fmax_est_mhz",
    "setup_ws", "setup_wns", "setup_tns", "setup_corner",
    "hold_ws", "hold_wns", "hold_tns", "hold_corner",
    "cell_area_um2", "die_area_um2", "cell_count", "power_mw", "power_corner",
    *CHECKS, *WARNINGS, "runtime_s", "last_step", "gds",
]


def parse_run(folder, power_corner=DEFAULT_POWER_CORNER):
    folder = Path(folder)
    info = json.loads((folder / "run.json").read_text())
    row = {"run_id": info["id"], **info["knobs"]}
    status = results.read_status(folder).get("status", "not run")
    steps = results.finished_steps(folder)
    row["status"] = "complete" if results.is_complete(folder) else status
    if not steps:
        row.update(passed=False, why_not=results.failure_reason(folder) or row["status"])
        return row

    state = results.read_state(steps[-1])
    metrics = state["metrics"]
    timing_step, stage = results.timing_step(steps)
    row["timing_stage"] = stage
    row["last_step"] = steps[-1].name
    row["runtime_s"] = round(sum(_step_seconds(step) for step in steps), 1)
    period = _read_period(folder)
    row["clock_mhz"] = round(1000 / period, 2)
    if timing_step:
        _add_timing(row, results.read_state(timing_step)["metrics"])
    if "setup_ws" in row:
        row["fmax_est_mhz"] = round(1000 / (period - row["setup_ws"]), 2)

    row["cell_area_um2"] = metrics.get("design__instance__area__stdcell",
                                       metrics.get("design__instance__area"))
    row["cell_count"] = metrics.get("design__instance__count__stdcell",
                                    metrics.get("design__instance__count"))
    row["die_area_um2"] = metrics.get("design__die__area")
    for column, metric in {**CHECKS, **WARNINGS}.items():
        row[column] = metrics.get(metric)
    _add_power(row, steps, power_corner)
    if row["status"] == "complete" and state.get("gds"):
        row["gds"] = str(on_host(state["gds"], folder))

    problems = find_problems(row)
    row["passed"] = not problems
    row["why_not"] = "; ".join(problems)
    if row["status"] in ("failed", "timeout"):
        row["why_not"] = results.failure_reason(folder) or row["why_not"]
    return row


def find_problems(row):
    """Every reason this run is not a pass. An unknown result is a reason too."""
    if row["status"] != "complete":
        return [f"layout not finished ({row['status']})"]
    if row["timing_stage"] != "post-layout":
        return ["no post-layout timing"]
    problems = []
    for check in ("setup", "hold"):
        slack = row.get(f"{check}_ws")
        if slack is None:
            problems.append(f"{check} not reported")
        elif slack < 0:
            problems.append(f"{check} violated by {-slack:.3f} ns at {row[f'{check}_corner']}")
    for column in CHECKS:
        if row[column] is None:
            problems.append(f"{column} not reported")
        elif row[column] > 0:
            problems.append(f"{column} = {row[column]}")
    return problems


def on_host(path, folder):
    """Turn a path from inside the container into one on this machine."""
    return Path(folder) / Path(path).relative_to("/run_dir")


def _add_timing(row, metrics):
    for check in ("setup", "hold"):
        slacks = {}
        for kind in ("ws", "wns", "tns"):
            prefix = f"timing__{check}__{kind}__corner:"
            for key, value in metrics.items():
                if key.startswith(prefix):
                    corner = key[len(prefix):]
                    row[f"{check}_{kind}@{corner}"] = value
                    if kind == "ws":
                        slacks[corner] = value
        if slacks:
            worst = min(slacks, key=slacks.get)
            row[f"{check}_ws"] = slacks[worst]
            row[f"{check}_corner"] = worst
            row[f"{check}_wns"] = min(0, slacks[worst])
            row[f"{check}_tns"] = min(
                value for key, value in row.items() if key.startswith(f"{check}_tns@"))


def _add_power(row, steps, corner):
    """Read power from one named corner.

    The power__total metric does not say which corner it is; on a finished run
    it is a fast, high-voltage one.
    """
    step = results.find_step(steps, results.SIGNOFF_STA)
    report = step / corner / "power.rpt" if step else None
    if report and report.is_file():
        row["power_mw"] = read_power_mw(report.read_text())
        row["power_corner"] = corner


def read_power_mw(text):
    """The Total line lists internal, switching, leakage and total power in watts."""
    match = re.search(r"^Total\s+\S+\s+\S+\s+\S+\s+(\S+)", text, re.MULTILINE)
    return round(float(match.group(1)) * 1000, 6) if match else None


def _step_seconds(step):
    path = step / "runtime.txt"
    if not path.is_file():
        return 0.0
    hours, minutes, seconds = path.read_text().strip().split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(seconds)


def _read_period(folder):
    match = re.search(r"^CLOCK_PERIOD: *(\S+)", (folder / "config.yaml").read_text(), re.MULTILINE)
    return float(match.group(1))


def write_csv(rows, knob_names, path):
    corners = sorted({key for row in rows for key in row if "@" in key})
    columns = ["run_id", *knob_names, *FIXED_COLUMNS, *corners]
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, columns, restval="", lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
