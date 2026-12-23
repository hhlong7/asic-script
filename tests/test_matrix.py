import pytest
import yaml

from framework.matrix import ConfigError, load_sweep

TOOLS = {"image": "test", "pdk": "sky130A"}


def write(tmp_path, **changes):
    (tmp_path / "a.sv").write_text("module a; endmodule")
    raw = {
        "name": "demo",
        "design": {"top": "a", "clock": "clk", "sources": ["a.sv"]},
        "flow": {"FP_CORE_UTIL": 40},
        "knobs": {"flow": {"CLOCK_PERIOD": [10, 5]}, "parameters": {"W": [8, 16, 32]}},
    }
    raw.update(changes)
    path = tmp_path / "sweep.yaml"
    path.write_text(yaml.safe_dump(raw))
    return path


def ids(path, tools=TOOLS):
    return [run.id for run in load_sweep(path, tools).runs]


def test_every_combination_is_a_run(tmp_path):
    sweep = load_sweep(write(tmp_path), TOOLS)
    assert len(sweep.runs) == 6
    assert len({run.id for run in sweep.runs}) == 6
    assert sweep.runs[1].knobs == {"CLOCK_PERIOD": 10, "W": 16}
    assert sweep.runs[1].config["SYNTH_PARAMETERS"] == ["W=16"]
    assert sweep.runs[1].config["FP_CORE_UTIL"] == 40


def test_ids_are_stable_and_ignore_run_options(tmp_path):
    first = ids(write(tmp_path))
    assert ids(write(tmp_path)) == first
    assert ids(write(tmp_path, run={"jobs": 7, "timeout_minutes": 5})) == first


def test_ids_change_with_rtl_tools_and_settings(tmp_path):
    path = write(tmp_path)
    first = ids(path)
    assert not set(first) & set(ids(path, {**TOOLS, "image": "newer"}))
    assert not set(first) & set(ids(write(tmp_path, flow={"FP_CORE_UTIL": 41})))
    path = write(tmp_path)
    (tmp_path / "a.sv").write_text("module a; /* edited */ endmodule")
    assert not set(first) & set(ids(path))


def test_ids_change_with_an_included_header(tmp_path):
    (tmp_path / "inc").mkdir()
    (tmp_path / "inc" / "x.svh").write_text("`define X 1")
    design = {"top": "a", "clock": "clk", "sources": ["a.sv"], "include_dirs": ["inc"]}
    path = write(tmp_path, design=design)
    first = ids(path)
    (tmp_path / "inc" / "x.svh").write_text("`define X 2")
    assert not set(first) & set(ids(path))


def test_ids_do_not_depend_on_where_the_design_lives(tmp_path):
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    assert ids(write(tmp_path / "one")) == ids(write(tmp_path / "two"))


def test_whole_number_floats_match_integers(tmp_path):
    assert ids(write(tmp_path, knobs={"flow": {"CLOCK_PERIOD": [10.0]}})) == \
        ids(write(tmp_path, knobs={"flow": {"CLOCK_PERIOD": [10]}}))


def test_filelist_and_defines(tmp_path):
    path = write(tmp_path,
                 design={"top": "a", "clock": "clk", "filelist": "rtl.f",
                         "defines": {"ASIC": True, "OFF": False}},
                 knobs={"defines": {"ROB_SIZE": [8, 16]}},
                 flow={"CLOCK_PERIOD": 10})
    (tmp_path / "rtl.f").write_text("// comment\na.sv  // trailing\n\n")
    sweep = load_sweep(path, TOOLS)
    assert sweep.runs[0].config["VERILOG_FILES"] == ["dir::src/000/a.sv"]
    assert sweep.runs[1].config["VERILOG_DEFINES"] == ["ASIC", "ROB_SIZE=16"]


@pytest.mark.parametrize("changes, message", [
    ({"knbos": {}}, "unknown key"),
    ({"knobs": {"flow": {"CLOCK_PERIOD": 10}}}, "list of values"),
    ({"knobs": {}}, "CLOCK_PERIOD"),
    ({"flow": {"DESIGN_NAME": "b"}}, "set these in 'design'"),
    ({"design": {"top": "a", "clock": "clk", "sources": ["missing.sv"]}}, "nothing matches"),
    ({"design": {"top": "a", "sources": ["a.sv"]}}, "design.clock"),
    ({"knobs": {"flow": {"CLOCK_PERIOD": [10, 10]}}}, "same value twice"),
    ({"name": "../x"}, "folder name"),
])
def test_mistakes_are_reported(tmp_path, changes, message):
    with pytest.raises(ConfigError, match=message):
        load_sweep(write(tmp_path, **changes), TOOLS)
