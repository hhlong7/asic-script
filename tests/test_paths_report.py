from framework.paths import find_by_corner, fmax_estimate, group, module_of
from framework.report import fmax_rows, pareto_front


def test_module_names():
    assert module_of("datapath.y[1]") == "datapath"
    assert module_of("core.lsu.queue.valid[3]", depth=2) == "core.lsu"
    assert module_of("done") == "(top level)"
    assert module_of("port:a[0]") == "(chip pins)"


def test_corner_wildcards():
    assert find_by_corner({"nom_*": 1, "max_*": 2}, "max_ss_100C_1v60") == 2
    assert find_by_corner({"*_tt_025C_1v80": 1, "*_ss_100C_1v60": 2}, "max_ss_100C_1v60") == 2


def test_grouping_keeps_the_worst_path():
    base = {"run_id": "r", "corner": "c", "check": "setup", "pins": 4}
    rows = group([
        {**base, "slack": 0.5, "start": "a.x", "end": "b.y"},
        {**base, "slack": -0.2, "start": "a.z", "end": "b.y"},
        {**base, "slack": 0.1, "start": "a.x", "end": "a.x"},
    ])
    assert [(r["to_module"], r["paths"], r["worst_slack"], r["violating"]) for r in rows] == \
        [("b", 2, -0.2, 1), ("a", 1, 0.1, 0)]
    assert rows[0]["worst_start"] == "a.z"


def test_fmax_estimate_scales_input_and_output_delays():
    # Register to register: 10 ns with 2 ns to spare runs at 8 ns.
    assert fmax_estimate([("reg2reg", 2)], 10, 20) == 125
    # Input to output has 6 of the 10 ns. 3 ns to spare leaves 3 ns of logic: 5 ns.
    assert fmax_estimate([("in2out", 3)], 10, 20) == 200
    assert fmax_estimate([("in2out", 3), ("reg2reg", 2)], 10, 20) == 125
    assert fmax_estimate([], 10, 20) is None


def test_pareto_front_drops_beaten_points():
    assert pareto_front([(100, 5), (200, 9), (150, 10), (100, 6), (200, 8)]) == [(100, 5), (200, 8)]
    assert pareto_front([]) == []


def test_fmax_keeps_met_and_estimated_apart():
    row = {"timing_stage": "post-layout", "FP_CORE_UTIL": "40"}
    table = fmax_rows([
        {**row, "passed": True, "clock_mhz": "100", "fmax_est_mhz": "160"},
        {**row, "passed": False, "clock_mhz": "200", "fmax_est_mhz": "170"},
        {**row, "passed": False, "clock_mhz": "300", "fmax_est_mhz": "900",
         "timing_stage": "pre-layout"},
    ], ["CLOCK_PERIOD", "FP_CORE_UTIL"])
    assert table == {"40% util": {"met": 100.0, "estimate": 170.0}}
