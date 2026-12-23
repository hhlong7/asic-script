import json
import shutil
from pathlib import Path

from framework import results
from framework.runner import decide, librelane_command
from framework.matrix import Run

SAMPLES = Path(__file__).parent / "samples"


def test_finished_and_failed_runs_are_skipped():
    assert decide(SAMPLES / "pass", screen=False, retry_failed=False) == "skip"
    # A timing miss is a result, so --retry-failed must not repeat it.
    assert decide(SAMPLES / "slow", screen=False, retry_failed=True) == "skip"
    assert decide(SAMPLES / "crash", screen=False, retry_failed=False) == "skip"
    assert decide(SAMPLES / "crash", screen=False, retry_failed=True) == "run"


def test_new_and_interrupted_runs_start_over(tmp_path):
    assert decide(tmp_path, screen=False, retry_failed=False) == "run"
    shutil.copytree(SAMPLES / "crash", tmp_path / "run")
    (tmp_path / "run" / "status.json").write_text(json.dumps({"status": "running"}))
    assert decide(tmp_path / "run", screen=False, retry_failed=False) == "run"


def test_screened_run_continues_into_layout(tmp_path):
    shutil.copytree(SAMPLES / "crash", tmp_path / "run")
    (tmp_path / "run" / "status.json").write_text(json.dumps({"status": "screened"}))
    assert decide(tmp_path / "run", screen=True, retry_failed=False) == "skip"
    assert decide(tmp_path / "run", screen=False, retry_failed=False) == "layout"


def test_command_for_each_action():
    run = Run("id", {}, {}, ["OpenROAD.STAMidPNR"])
    tools = {"pdk": "sky130A", "scl": "sky130_fd_sc_hd"}
    full = librelane_command(run, tools, 2, "run", screen=False)
    assert "--overwrite" in full and "--to" not in full and "OpenROAD.STAMidPNR" in full
    resume = librelane_command(run, tools, 2, "layout", screen=False)
    assert "--from" in resume and "--overwrite" not in resume


def test_steps_sort_by_number_not_name(tmp_path):
    for name in ("100-openroad-stapostpnr", "12-openroad-staprepnr", "9-yosys-synthesis"):
        step = tmp_path / "runs" / "flow" / name
        step.mkdir(parents=True)
        (step / "state_out.json").write_text("{}")
    steps = results.finished_steps(tmp_path)
    assert [step.name.split("-")[0] for step in steps] == ["9", "12", "100"]
    assert results.timing_step(steps)[1] == "post-layout"
