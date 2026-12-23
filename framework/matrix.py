"""Read a sweep YAML file and expand its knobs into runs.

A run is one combination of knob values. Its id is a hash of everything that
can change the result: settings, RTL contents and tool versions.
"""
import glob
import hashlib
import itertools
import json
from dataclasses import dataclass, field
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent

# Where a knob's value goes: a LibreLane setting, a parameter of the top module,
# or a Verilog `define.
KNOB_GROUPS = ("flow", "parameters", "defines")

# Set from the design section, so a flow setting must not replace them.
RESERVED = {"DESIGN_NAME", "CLOCK_PORT", "VERILOG_FILES", "VERILOG_DEFINES",
            "VERILOG_INCLUDE_DIRS", "SYNTH_PARAMETERS"}

SECTIONS = {
    "": {"name", "design", "flow", "knobs", "run", "report"},
    "design": {"top", "clock", "sources", "filelist", "exclude", "include_dirs",
               "extra_files", "parameters", "defines"},
    "knobs": set(KNOB_GROUPS),
    "run": {"jobs", "timeout_minutes", "skip_steps"},
    "report": {"power_corner", "module_depth", "paths_per_corner"},
}


class ConfigError(Exception):
    """The sweep YAML has a mistake the user can fix."""


@dataclass
class Run:
    id: str
    knobs: dict          # knob name -> value, for the table
    config: dict         # the LibreLane config file
    skip_steps: list


@dataclass
class Sweep:
    name: str
    files: dict          # path inside the run folder -> file contents
    runs: list
    jobs: int
    timeout_minutes: float
    report: dict = field(default_factory=dict)
    knob_names: list = field(default_factory=list)


def load_toolchain(path=REPO / "toolchain.yaml"):
    return yaml.safe_load(Path(path).read_text())


def load_sweep(path, toolchain=None):
    path = Path(path).resolve()
    if not path.is_file():
        raise ConfigError(f"no such file: {path}")
    raw = yaml.safe_load(path.read_text()) or {}
    toolchain = toolchain or load_toolchain()
    _check_keys(raw)

    design = raw["design"]
    files, sources, include_dirs = _read_design_files(design, path.parent)
    base_flow = raw.get("flow") or {}
    knobs = _list_knobs(raw.get("knobs") or {})
    run_options = raw.get("run") or {}
    skip_steps = sorted(run_options.get("skip_steps") or [])

    runs = []
    for values in itertools.product(*(choices for _, _, choices in knobs)):
        chosen = {"flow": dict(base_flow),
                  "parameters": dict(design.get("parameters") or {}),
                  "defines": dict(design.get("defines") or {})}
        for (group, key, _), value in zip(knobs, values):
            chosen[group][key] = value
        config = _librelane_config(design, chosen, sources, include_dirs)
        runs.append(Run(
            id=run_id(config, files, toolchain, skip_steps),
            knobs={key: value for (_, key, _), value in zip(knobs, values)},
            config=config,
            skip_steps=skip_steps,
        ))

    if len({run.id for run in runs}) != len(runs):
        raise ConfigError("two runs are identical: a knob lists the same value twice")
    return Sweep(
        name=raw["name"],
        files=files,
        runs=runs,
        jobs=int(run_options.get("jobs", 1)),
        timeout_minutes=float(run_options.get("timeout_minutes", 240)),
        report=raw.get("report") or {},
        knob_names=[key for _, key, _ in knobs],
    )


def run_id(config, files, toolchain, skip_steps):
    digest = hashlib.sha256()
    settings = {"config": config, "toolchain": toolchain, "skip_steps": skip_steps}
    digest.update(json.dumps(settings, sort_keys=True).encode())
    for name in sorted(files):
        digest.update(name.encode())
        digest.update(hashlib.sha256(files[name]).digest())
    return digest.hexdigest()[:12]


def _check_keys(raw):
    for section, allowed in SECTIONS.items():
        block = raw if section == "" else raw.get(section) or {}
        if not isinstance(block, dict):
            raise ConfigError(f"'{section}' must be a set of key: value lines")
        unknown = set(block) - allowed
        if unknown:
            where = f" in '{section}'" if section else ""
            raise ConfigError(f"unknown key{where}: {', '.join(sorted(map(str, unknown)))}")
    if not raw.get("name") or not raw.get("design"):
        raise ConfigError("'name' and 'design' are required")
    if not str(raw["name"]).replace("-", "").replace("_", "").isalnum():
        raise ConfigError("'name' is a folder name: use letters, digits, - and _")
    for key in ("top", "clock"):
        if not raw["design"].get(key):
            raise ConfigError(f"design.{key} is required")
    knobs = raw.get("knobs") or {}
    settings = set(raw.get("flow") or {}) | set(knobs.get("flow") or {})
    if settings & RESERVED:
        raise ConfigError(f"set these in 'design', not 'flow': {', '.join(sorted(settings & RESERVED))}")
    if "CLOCK_PERIOD" not in settings:
        raise ConfigError("CLOCK_PERIOD (in ns) is required, in 'flow' or 'knobs.flow'")


def _list_knobs(knobs):
    result = []
    for group in KNOB_GROUPS:
        for key, choices in (knobs.get(group) or {}).items():
            if not isinstance(choices, list) or not choices:
                raise ConfigError(f"knobs.{group}.{key} must be a list of values")
            if key in [name for _, name, _ in result]:
                raise ConfigError(f"knob {key} is listed in two groups")
            result.append((group, key, [_plain_number(value) for value in choices]))
    return result


def _plain_number(value):
    """10.0 and 10 are the same setting, so give them the same hash."""
    if isinstance(value, float) and value.is_integer():
        return int(value)
    return value


def _librelane_config(design, chosen, sources, include_dirs):
    # "dir::" is LibreLane's prefix for a path relative to the config file.
    config = {key: _plain_number(value) for key, value in chosen["flow"].items()}
    config["DESIGN_NAME"] = design["top"]
    config["CLOCK_PORT"] = design["clock"]
    config["VERILOG_FILES"] = [f"dir::{name}" for name in sources]
    if include_dirs:
        config["VERILOG_INCLUDE_DIRS"] = [f"dir::{name}" for name in include_dirs]
    if chosen["parameters"]:
        config["SYNTH_PARAMETERS"] = [f"{k}={v}" for k, v in chosen["parameters"].items()]
    if chosen["defines"]:
        # `NAME: true` means a define with no value.
        config["VERILOG_DEFINES"] = [k if v is True else f"{k}={v}"
                                     for k, v in chosen["defines"].items() if v is not False]
    return config


def _read_design_files(design, base):
    """Read every design file once. The hash and the copies use these bytes."""
    paths = _expand(design.get("sources") or [], base)
    if design.get("filelist"):
        paths += _read_filelist(_locate(design["filelist"], base))
    excluded = set(_expand(design.get("exclude") or [], base))
    paths = [p for p in dict.fromkeys(paths) if p not in excluded]
    if not paths:
        raise ConfigError("design.sources matched no files")

    files, sources, include_dirs = {}, [], []
    for index, path in enumerate(paths):
        name = f"src/{index:03d}/{path.name}"   # numbered: two files may share a name
        files[name] = path.read_bytes()
        sources.append(name)
    for index, folder in enumerate(design.get("include_dirs") or []):
        folder = _locate(folder, base)
        name = f"include/{index}"
        include_dirs.append(name)
        for path in sorted(p for p in folder.rglob("*") if p.suffix in {".v", ".sv", ".vh", ".svh"}):
            files[f"{name}/{path.relative_to(folder)}"] = path.read_bytes()
    for path in _expand(design.get("extra_files") or [], base):
        if f"files/{path.name}" in files:
            raise ConfigError(f"two extra_files are named {path.name}")
        files[f"files/{path.name}"] = path.read_bytes()
    return files, sources, include_dirs


def _locate(name, base):
    path = (base / Path(name).expanduser()).resolve()
    if not path.exists():
        raise ConfigError(f"no such file or folder: {path}")
    return path


def _expand(patterns, base):
    paths = []
    for pattern in patterns:
        full = str(base / Path(pattern).expanduser())
        matches = sorted(glob.glob(full, recursive=True))
        if not matches:
            raise ConfigError(f"nothing matches: {full}")
        paths += [Path(match).resolve() for match in matches]
    return paths


def _read_filelist(path):
    """Read a .f file: one source per line, relative to the file's folder."""
    paths = []
    for line in path.read_text().splitlines():
        line = line.split("//")[0].split("#")[0].strip()
        if not line:
            continue
        if line.startswith(("+", "-")):
            raise ConfigError(f"{path.name}: options are not supported in a filelist ({line})")
        paths.append(_locate(line, path.parent))
    return paths
