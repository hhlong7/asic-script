"""Get the worst timing paths of each finished run and group them by module."""
import csv
import fnmatch
import hashlib
import json
import subprocess
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from framework import results
from framework.matrix import REPO
from framework.runner import docker_command


def find_by_corner(mapping, corner):
    """LibreLane keys libraries and wire data by wildcard, such as 'max_*'."""
    for pattern, value in mapping.items():
        if fnmatch.fnmatch(corner, pattern):
            return value
    raise KeyError(f"nothing for corner {corner} in {list(mapping)}")


def corners_of(folder):
    settings = json.loads((results.flow_dir(folder) / "resolved.json").read_text())
    return settings["STA_CORNERS"]


def script_version():
    """Part of the saved file's name, so editing the Tcl script makes a new query."""
    return hashlib.sha256((REPO / "tcl" / "worst_paths.tcl").read_bytes()).hexdigest()[:8]


def query(folder, corner, count, toolchain):
    """Run OpenSTA for one run and corner. Reuses an earlier answer if there is one."""
    folder = Path(folder)
    out = folder / "paths" / f"{corner}.{count}.{script_version()}.tsv"
    if not out.is_file():
        settings = json.loads((results.flow_dir(folder) / "resolved.json").read_text())
        state = results.read_state(results.finished_steps(folder)[-1])
        libs = list(find_by_corner(settings["LIB"], corner))
        libs += [str(lib) for lib in settings.get("EXTRA_LIBS") or []]
        out.parent.mkdir(exist_ok=True)
        partial = out.with_suffix(".partial")
        env = {
            "STA_LIBS": " ".join(libs),
            "STA_NETLIST": state["nl"],
            "STA_TOP": settings["DESIGN_NAME"],
            "STA_SDC": state["sdc"],
            "STA_SPEF": find_by_corner(state["spef"], corner),
            "STA_COUNT": count,
            "STA_OUT": f"/run_dir/paths/{partial.name}",
        }
        command = docker_command(folder, toolchain, f"sweep-sta-{folder.name}-{corner}",
                                 ["sta", "-no_splash", "-exit", "/tcl/worst_paths.tcl"], env)
        done = subprocess.run(command, capture_output=True, text=True)
        text = done.stdout + done.stderr
        if done.returncode != 0 or "Error" in text or not partial.is_file():
            raise RuntimeError(f"OpenSTA failed for {folder.name} at {corner}:\n{text[-1000:]}")
        partial.rename(out)
    with open(out) as handle:
        return [{"run_id": folder.name, "corner": corner, **row, "slack": float(row["slack"]),
                 "pins": int(row["pins"])} for row in csv.DictReader(handle, delimiter="\t")]


def fmax_estimate(kinds, period, io_percent):
    """The clock (MHz) at which the worst setup slack would be zero.

    LibreLane gives inputs and outputs a percentage of the period each. A path
    from an input to an output at 20% has only 60% of the period for logic, so
    its slack changes by 0.6 ns for each ns of period.
    """
    share = io_percent / 100
    ports = {"in2out": 2, "in2reg": 1, "reg2out": 1, "reg2reg": 0}
    periods = [period - slack / (1 - share * ports[kind]) for kind, slack in kinds]
    return round(1000 / max(periods), 2) if periods else None


def estimates(found, folders):
    """One row per run: the estimate over every corner."""
    rows = []
    for folder in folders:
        settings = json.loads((results.flow_dir(folder) / "resolved.json").read_text())
        # A custom SDC sets its own delays, so treat them as fixed.
        custom = settings.get("SIGNOFF_SDC_FILE") or settings.get("PNR_SDC_FILE")
        io_percent = 0 if custom else float(settings["IO_DELAY_CONSTRAINT"])
        kinds = [(path["check"], path["slack"]) for path in found
                 if path["run_id"] == folder.name and path["check"] not in ("setup", "hold")]
        rows.append({"run_id": folder.name, "fmax_est_mhz": fmax_estimate(
            kinds, float(settings["CLOCK_PERIOD"]), io_percent)})
    return rows


def query_all(folders, count, toolchain, jobs):
    tasks = [(folder, corner) for folder in folders for corner in corners_of(folder)]
    with ThreadPoolExecutor(jobs) as pool:
        found = pool.map(lambda task: query(*task, count, toolchain), tasks)
        return [path for paths in found for path in paths]


def module_of(name, depth=1):
    """datapath.y[1] -> datapath. Names without a module are in the top level."""
    if name.startswith("port:"):
        return "(chip pins)"
    parts = name.replace("\\", "").split(".")[:-1]
    return ".".join(parts[:depth]) or "(top level)"


def group(paths, depth=1):
    """One row per run, corner, check and pair of modules, worst first."""
    groups = defaultdict(list)
    for path in paths:
        if path["check"] not in ("setup", "hold"):
            continue
        key = (path["run_id"], path["corner"], path["check"],
               module_of(path["start"], depth), module_of(path["end"], depth))
        groups[key].append(path)
    rows = []
    for (run_id, corner, check, start, end), members in groups.items():
        worst = min(members, key=lambda path: path["slack"])
        rows.append({
            "run_id": run_id, "corner": corner, "check": check,
            "from_module": start, "to_module": end, "paths": len(members),
            "worst_slack": worst["slack"],
            "violating": sum(path["slack"] < 0 for path in members),
            "worst_start": worst["start"], "worst_end": worst["end"],
        })
    return sorted(rows, key=lambda row: (row["run_id"], row["corner"], row["check"],
                                         row["worst_slack"]))


def write_rows(rows, path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="") as handle:
        writer = csv.DictWriter(handle, list(rows[0]) if rows else ["run_id"], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
