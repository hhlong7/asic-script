"""Find out how far a run got by looking at the steps LibreLane finished.

LibreLane writes one numbered folder per step, with a state_out.json when the
step succeeds. The exit code is not enough: it is 2 both for a finished layout
that misses timing and for a crash in the middle.
"""
import json
import re
from pathlib import Path

LAST_STEP = "misc-reportmanufacturability"
SCREEN_STEP = "openroad-staprepnr"
SIGNOFF_STA = "openroad-stapostpnr"

# The steps that time every corner, latest first. The checks LibreLane makes
# during layout are left out: they update only the typical corner, so the other
# corners would still show pre-layout numbers.
STA_STAGES = [(SIGNOFF_STA, "post-layout"), (SCREEN_STEP, "pre-layout")]


def flow_dir(run_dir):
    return Path(run_dir) / "runs" / "flow"


def finished_steps(run_dir):
    """Finished step folders in the order they ran."""
    steps = []
    for path in flow_dir(run_dir).glob("*-*"):
        match = re.match(r"(\d+)-", path.name)
        if match and (path / "state_out.json").is_file():
            steps.append((int(match.group(1)), path))
    return [path for _, path in sorted(steps)]


def find_step(steps, name):
    """The latest finished step with this name (LibreLane adds -1, -2 to repeats)."""
    pattern = re.compile(rf"\d+-{re.escape(name)}(-\d+)?$")
    return next((path for path in reversed(steps) if pattern.match(path.name)), None)


def is_complete(run_dir):
    return find_step(finished_steps(run_dir), LAST_STEP) is not None


def is_screened(run_dir):
    return find_step(finished_steps(run_dir), SCREEN_STEP) is not None


def timing_step(steps):
    """The step to read timing from, and what to call its numbers."""
    for name, label in STA_STAGES:
        step = find_step(steps, name)
        if step:
            return step, label
    return None, ""


def read_state(step):
    return json.loads((step / "state_out.json").read_text())


def read_status(run_dir):
    path = Path(run_dir) / "status.json"
    return json.loads(path.read_text()) if path.is_file() else {}


def failure_reason(run_dir):
    """LibreLane's own error text, on one line."""
    path = flow_dir(run_dir) / "error.log"
    text = path.read_text(errors="replace") if path.is_file() else ""
    if not text.strip():
        console = Path(run_dir) / "console.log"
        lines = console.read_text(errors="replace").splitlines() if console.is_file() else []
        text = " ".join(line for line in lines if "[E]" in line)
    return " ".join(text.split())[:300]
