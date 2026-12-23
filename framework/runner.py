"""Run jobs in parallel, one Docker container each, and remember the outcome."""
import json
import os
import shutil
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from functools import partial
from pathlib import Path

import yaml

from framework import results
from framework.matrix import REPO

SCREEN_UNTIL = "OpenROAD.STAPrePNR"   # synthesis and pre-layout timing
LAYOUT_FROM = "OpenROAD.Floorplan"    # the step after it


def pdk_root():
    return Path(os.environ.get("PDK_ROOT", Path.home() / ".ciel")).expanduser()


def runs_root():
    return Path(os.environ.get("SWEEP_RUNS", REPO / "runs")).expanduser().resolve()


def run_dir(sweep, run):
    return runs_root() / sweep.name / run.id


def docker_command(folder, toolchain, name, command, env=None):
    """A container that can write only to the run's folder."""
    options = ["--rm", "--name", name, "--user", f"{os.getuid()}:{os.getgid()}",
               "-e", "HOME=/tmp", "-v", f"{pdk_root()}:/pdk:ro",
               "-v", f"{REPO / 'tcl'}:/tcl:ro", "-v", f"{folder}:/run_dir", "-w", "/run_dir"]
    for key, value in (env or {}).items():
        options += ["-e", f"{key}={value}"]
    return ["docker", "run", *options, toolchain["image"], *command]


def decide(folder, screen, retry_failed):
    """What to do with a run: 'skip', 'run', or 'layout' (continue after screening)."""
    if results.is_complete(folder):
        return "skip"
    status = results.read_status(folder).get("status")
    if status in ("failed", "timeout") and not retry_failed:
        return "skip"
    if results.is_screened(folder) and status == "screened":
        return "skip" if screen else "layout"
    return "run"


def librelane_command(run, toolchain, threads, action, screen):
    command = ["librelane", "--manual-pdk", "--pdk-root", "/pdk",
               "--pdk", toolchain["pdk"], "--scl", toolchain["scl"],
               "--run-tag", "flow", "--hide-progress-bar", "--condensed", "-j", str(threads)]
    if action == "layout":
        command += ["--from", LAYOUT_FROM]
    else:
        command += ["--overwrite"]
    if screen:
        command += ["--to", SCREEN_UNTIL]
    for step in run.skip_steps:
        command += ["--skip", step]
    return command + ["config.yaml"]


class Runner:
    def __init__(self, sweep, toolchain, jobs=None, screen=False, retry_failed=False, log=None):
        self.sweep = sweep
        self.toolchain = toolchain
        self.jobs = jobs or sweep.jobs
        self.screen = screen
        self.retry_failed = retry_failed
        self.log = log or partial(print, flush=True)
        self.threads = max(1, (os.cpu_count() or 1) // self.jobs)
        self.stopping = threading.Event()
        self.active = set()

    def plan(self, runs=None):
        return [(run, decide(run_dir(self.sweep, run), self.screen, self.retry_failed))
                for run in (self.sweep.runs if runs is None else runs)]

    def run_all(self, runs=None):
        """Run everything that still needs it. A failed run does not stop the others."""
        todo = [(run, action) for run, action in self.plan(runs) if action != "skip"]
        for run, action in todo:
            if action == "run":
                self._prepare(run)
        with ThreadPoolExecutor(self.jobs) as pool:
            futures = [pool.submit(self._run_one, run, action) for run, action in todo]
            try:
                return [future.result() for future in futures]
            except KeyboardInterrupt:
                self.stopping.set()
                for future in futures:
                    future.cancel()
                for name in list(self.active):
                    subprocess.run(["docker", "kill", name], capture_output=True)
                raise

    def _prepare(self, run):
        """Write the RTL copy and config into the run's folder."""
        folder = run_dir(self.sweep, run)
        folder.mkdir(parents=True, exist_ok=True)
        for name in ("src", "include", "files"):
            shutil.rmtree(folder / name, ignore_errors=True)
        for name, content in self.sweep.files.items():
            path = folder / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
        (folder / "config.yaml").write_text(yaml.safe_dump(run.config, sort_keys=False))
        (folder / "run.json").write_text(json.dumps(
            {"id": run.id, "knobs": run.knobs, "toolchain": self.toolchain,
             "skip_steps": run.skip_steps}, indent=2))
        (folder / "status.json").unlink(missing_ok=True)

    def _run_one(self, run, action):
        if self.stopping.is_set():
            return None
        folder = run_dir(self.sweep, run)
        name = f"sweep-{self.sweep.name}-{run.id}"
        command = docker_command(folder, self.toolchain, name, librelane_command(
            run, self.toolchain, self.threads, action, self.screen))
        self.log(f"start  {run.id}  {describe(run)}")
        started = time.time()
        self._write_status(folder, "running", started)
        timed_out = False
        self.active.add(name)
        try:
            with open(folder / "console.log", "a") as console:
                code = subprocess.run(command, stdout=console, stderr=subprocess.STDOUT,
                                      timeout=self.sweep.timeout_minutes * 60).returncode
        except subprocess.TimeoutExpired:
            # Stopping the docker client does not stop the container.
            subprocess.run(["docker", "kill", name], capture_output=True)
            timed_out, code = True, None
        finally:
            self.active.discard(name)

        if self.stopping.is_set():
            status = "interrupted"
        elif timed_out:
            status = "timeout"
        elif results.is_complete(folder):
            status = "complete"
        elif self.screen and code == 0 and results.is_screened(folder):
            status = "screened"
        else:
            status = "failed"
        self._write_status(folder, status, started, code)
        reason = results.failure_reason(folder) if status == "failed" else ""
        self.log(f"{status:<8} {run.id}  {time.time() - started:.0f} s  {describe(run)}"
                 + (f"\n         {reason}" if reason else ""))
        return status

    @staticmethod
    def _write_status(folder, status, started, code=None):
        (folder / "status.json").write_text(json.dumps({
            "status": status,
            "exit_code": code,
            "started": datetime.fromtimestamp(started).isoformat(timespec="seconds"),
            "wall_seconds": None if status == "running" else round(time.time() - started, 1),
        }, indent=2))


def describe(run):
    return ", ".join(f"{key}={value}" for key, value in run.knobs.items()) or "(no knobs)"
