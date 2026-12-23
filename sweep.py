#!/usr/bin/env python3
"""Sweep a design through synthesis, layout and timing.

    uv run sweep.py all configs/gcd.yaml            run everything, build the report
    uv run sweep.py run configs/gcd.yaml --dry-run  show what would run
    uv run sweep.py run configs/big.yaml --screen   synthesis and pre-layout timing only
    uv run sweep.py run configs/big.yaml --best 3   layout for the best three screened runs
"""
import argparse
import subprocess
import sys
from pathlib import Path

from framework import matrix, parse, paths, report, results
from framework.runner import Runner, describe, pdk_root, run_dir


def report_dir(sweep):
    return matrix.REPO / "reports" / sweep.name


def parse_sweep(sweep):
    corner = sweep.report.get("power_corner", parse.DEFAULT_POWER_CORNER)
    return [parse.parse_run(run_dir(sweep, run), corner) for run in sweep.runs
            if (run_dir(sweep, run) / "run.json").is_file()]


def choose_best(sweep, count):
    """Screened runs that meet pre-layout setup, best mix of fast clock and small area first."""
    rows = {row["run_id"]: row for row in parse_sweep(sweep)}
    points = [(row["clock_mhz"], row["cell_area_um2"], run_id) for run_id, row in rows.items()
              if row["status"] in ("screened", "complete") and row.get("setup_ws", -1) >= 0]
    chosen = []
    while points and len(chosen) < count:   # take the Pareto front, then the next one
        front = report.pareto_front(points)[::-1]
        chosen += front
        points = [point for point in points if point not in front]
    wanted = {point[2] for point in chosen[:count]}
    return [run for run in sweep.runs if run.id in wanted]


def check_docker(toolchain):
    if subprocess.run(["docker", "info"], capture_output=True).returncode != 0:
        raise matrix.ConfigError("Docker is not running")
    pdk = pdk_root() / "ciel" / toolchain["pdk_family"] / "versions" / toolchain["pdk_hash"]
    current = pdk_root() / toolchain["pdk"]
    if not pdk.is_dir() or pdk.resolve() not in current.resolve().parents:
        raise matrix.ConfigError(
            f"{pdk_root()} does not have the pinned {toolchain['pdk']} version enabled. "
            "Run: uv run sweep.py setup")


def setup(toolchain):
    pdk_root().mkdir(parents=True, exist_ok=True)
    subprocess.run(["docker", "pull", toolchain["image"]], check=True)
    subprocess.run(["docker", "run", "--rm", "-e", "HOME=/tmp", "-v", f"{pdk_root()}:/pdk",
                    toolchain["image"], "ciel", "enable", "--pdk-root", "/pdk",
                    "--pdk-family", toolchain["pdk_family"], toolchain["pdk_hash"]], check=True)


def do_run(sweep, toolchain, args):
    runner = Runner(sweep, toolchain, args.jobs, args.screen, args.retry_failed)
    runs = choose_best(sweep, args.best) if args.best else sweep.runs
    plan = runner.plan(runs)
    counts = {action: sum(a == action for _, a in plan) for action in ("run", "layout", "skip")}
    print(f"{sweep.name}: {len(plan)} runs, {counts['run']} to start, "
          f"{counts['layout']} to continue into layout, {counts['skip']} already done; "
          f"{runner.jobs} at a time")
    if args.dry_run:
        for run, action in plan:
            print(f"  {action:<7} {run.id}  {describe(run)}")
        return
    check_docker(toolchain)
    runner.run_all(runs)


def do_parse(sweep):
    rows = parse_sweep(sweep)
    if not rows:
        raise matrix.ConfigError("no runs yet")
    target = report_dir(sweep) / "results.csv"
    parse.write_csv(rows, sweep.knob_names, target)
    print(f"{sum(bool(row['passed']) for row in rows)} of {len(rows)} runs passed; wrote {target}")


def do_paths(sweep, toolchain, args):
    folders = [run_dir(sweep, run) for run in sweep.runs if results.is_complete(run_dir(sweep, run))]
    found = paths.query_all(folders, sweep.report.get("paths_per_corner", 50), toolchain,
                            args.jobs or sweep.jobs)
    grouped = paths.group(found, sweep.report.get("module_depth", 1))
    target = report_dir(sweep) / "path_groups.csv"
    paths.write_rows(grouped, target)
    print(f"{len(found)} paths from {len(folders)} runs; wrote {target}")


def do_report(sweep, toolchain, raw_knobs):
    rtl_knobs = [k for k in sweep.knob_names if k not in (raw_knobs.get("flow") or {})]
    print(f"wrote {report.build(report_dir(sweep), sweep.name, sweep.knob_names, rtl_knobs, toolchain)}")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["setup", "run", "parse", "paths", "report", "all"])
    parser.add_argument("config", nargs="?", type=Path)
    parser.add_argument("--jobs", type=int, help="runs at a time (default: from the YAML)")
    parser.add_argument("--dry-run", action="store_true", help="show the plan and stop")
    parser.add_argument("--screen", action="store_true", help="stop after pre-layout timing")
    parser.add_argument("--best", type=int, metavar="N", help="only the best N screened runs")
    parser.add_argument("--retry-failed", action="store_true", help="run failed runs again")
    args = parser.parse_args()
    toolchain = matrix.load_toolchain()
    if args.command == "setup":
        return setup(toolchain)
    if not args.config:
        parser.error("a config file is required")
    sweep = matrix.load_sweep(args.config, toolchain)
    if args.command in ("run", "all"):
        do_run(sweep, toolchain, args)
    if args.dry_run:
        return
    if args.command in ("parse", "all"):
        do_parse(sweep)
    if args.command in ("paths", "all"):
        do_paths(sweep, toolchain, args)
    if args.command in ("report", "all"):
        raw = matrix.yaml.safe_load(args.config.read_text())
        do_report(sweep, toolchain, raw.get("knobs") or {})


if __name__ == "__main__":
    try:
        main()
    except matrix.ConfigError as error:
        sys.exit(f"error: {error}")
    except KeyboardInterrupt:
        sys.exit("stopped; run the same command to continue")
