"""The samples are cut-down LibreLane 3.0.19 runs of designs/gcd."""
import csv
import shutil
from pathlib import Path

import pytest

from framework import results
from framework.parse import find_problems, parse_run, write_csv

SAMPLES = Path(__file__).parent / "samples"


def test_passing_run_matches_the_raw_reports():
    row = parse_run(SAMPLES / "pass")
    assert row["passed"] and row["why_not"] == ""
    assert row["timing_stage"] == "post-layout"
    assert row["setup_ws"] == pytest.approx(3.6634762926854396)
    assert row["setup_corner"] == "max_ss_100C_1v60"
    assert row["hold_corner"] == "min_ff_n40C_1v95"
    assert row["setup_wns"] == 0 and row["setup_tns"] == 0
    assert len([key for key in row if key.startswith("setup_ws@")]) == 9
    assert row["cell_area_um2"] == pytest.approx(2099.51)   # without fill cells
    assert row["cell_count"] == 238
    assert row["fmax_est_mhz"] == pytest.approx(1000 / (10 - 3.6634763), abs=0.01)


def test_power_comes_from_the_named_corner():
    # The power__total metric holds 0.951 mW, which is the max_ff corner.
    row = parse_run(SAMPLES / "pass")
    assert row["power_mw"] == pytest.approx(0.8151211)
    assert row["power_corner"] == "nom_tt_025C_1v80"


def test_finished_layout_that_misses_timing_is_not_a_pass():
    row = parse_run(SAMPLES / "slow")
    assert row["status"] == "complete" and not row["passed"]
    assert row["setup_ws"] < 0 and row["setup_wns"] == row["setup_ws"]
    assert row["setup_tns"] <= row["setup_wns"]
    assert "setup violated" in row["why_not"]
    assert row["lvs_errors"] == 0


def test_crashed_run_keeps_its_stage_and_error():
    row = parse_run(SAMPLES / "crash")
    assert row["status"] == "failed" and not row["passed"]
    assert row["timing_stage"] == "pre-layout"
    assert "Utilization" in row["why_not"]
    assert "gds" not in row


def test_unfinished_layout_reports_pre_layout_timing(tmp_path):
    # During layout only the typical corner is updated, so those numbers are not used.
    run = tmp_path / "run"
    shutil.copytree(SAMPLES / "pass", run)
    for name in ("55-openroad-stapostpnr", "70-netgen-lvs", "76-misc-reportmanufacturability"):
        shutil.rmtree(run / "runs" / "flow" / name)
    (run / "status.json").write_text('{"status": "failed"}')
    row = parse_run(run)
    before = results.read_state(run / "runs" / "flow" / "12-openroad-staprepnr")["metrics"]
    assert row["timing_stage"] == "pre-layout"
    assert row["setup_ws"] == before["timing__setup__ws"]
    assert not row["passed"]


def good_row(**changes):
    return {"status": "complete", "timing_stage": "post-layout", "setup_ws": 1, "hold_ws": 1,
            "setup_corner": "a", "hold_corner": "b", "route_drc": 0, "magic_drc": 0,
            "klayout_drc": 0, "lvs_errors": 0, **changes}


@pytest.mark.parametrize("changes", [
    {"hold_ws": -0.001}, {"magic_drc": 1}, {"lvs_errors": 2}, {"lvs_errors": None},
    {"setup_ws": None}, {"timing_stage": "pre-layout"}, {"status": "failed"},
])
def test_any_problem_or_unknown_result_fails(changes):
    assert find_problems(good_row()) == []
    assert find_problems(good_row(**changes))


def test_csv_has_one_row_per_run(tmp_path):
    rows = [parse_run(SAMPLES / name) for name in ("pass", "slow", "crash")]
    write_csv(rows, [], tmp_path / "out.csv")
    with open(tmp_path / "out.csv") as handle:
        saved = list(csv.DictReader(handle))
    assert [row["passed"] for row in saved] == ["True", "False", "False"]
    assert float(saved[0]["setup_ws@max_ss_100C_1v60"]) == pytest.approx(3.66347629)
