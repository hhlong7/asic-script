"""Build the plots and the Markdown summary from results.csv and path_groups.csv."""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap, TwoSlopeNorm

INK, MUTED, GRID = "#191919", "#666666", "#e4e4e4"
VIOLATION = "#b01f20"
SERIES = ["#257de0", "#f47230", "#00b894"]     # at most three on a scatter plot
SLACK_COLORS = LinearSegmentedColormap.from_list("slack", ["#dc3c3d", "#efefef", "#257de0"])
CLOCK = "CLOCK_PERIOD"

plt.rcParams.update({
    "font.family": "sans-serif", "font.size": 10, "text.color": INK,
    "axes.labelcolor": MUTED, "axes.edgecolor": GRID, "axes.titleweight": "bold",
    "axes.titlesize": 11, "axes.titlelocation": "left", "axes.spines.top": False,
    "axes.spines.right": False, "xtick.color": MUTED, "ytick.color": MUTED,
    "axes.grid": True, "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "figure.dpi": 150, "savefig.bbox": "tight",
})


def read_results(path):
    with open(path) as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["passed"] = row["passed"] == "True"
    return rows


def number(row, column):
    value = row.get(column, "")
    return float(value) if value not in ("", None) else None


def label(row, knobs):
    known = {"CLOCK_PERIOD": "{} ns", "FP_CORE_UTIL": "{}% util", "SYNTH_STRATEGY": "{}",
             "PL_RESIZER_HOLD_SLACK_MARGIN": "hold margin {}"}
    parts = [known.get(knob, knob + " {}").format(row[knob]) for knob in knobs]
    return ", ".join(parts) or "default"


def pareto_front(points):
    """Points no other point beats on both a faster clock (x) and a lower cost (y)."""
    front, best = [], float("inf")
    for point in sorted(points, key=lambda p: (-p[0], p[1])):
        if point[1] < best:
            front.append(point)
            best = point[1]
    return front[::-1]


def fmax_rows(rows, knobs):
    """Per configuration (every knob but the clock): fastest clock met, best estimate."""
    others = [knob for knob in knobs if knob != CLOCK]
    table = {}
    for row in rows:
        if row["timing_stage"] != "post-layout":
            continue
        entry = table.setdefault(label(row, others), {"met": None, "estimate": None})
        if row["passed"]:
            entry["met"] = max(entry["met"] or 0, number(row, "clock_mhz"))
        estimate = number(row, "fmax_est_mhz")
        if estimate is not None:
            entry["estimate"] = max(entry["estimate"] or 0, estimate)
    return table


def plot_pareto(rows, knobs, path):
    done = [row for row in rows if row["timing_stage"] == "post-layout"]
    # One color per configuration, or a single color if there are too many to tell apart.
    others = [knob for knob in knobs if knob != CLOCK]
    variants = list(dict.fromkeys(label(row, others) for row in done))
    if len(variants) > len(SERIES):
        others, variants = [], ["default"]
    figure, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    figure.subplots_adjust(wspace=0.28)
    for axis, column, scale, title in (
            (axes[0], "cell_area_um2", 1e-3, "Cell area (1000 µm²)"),
            (axes[1], "power_mw", 1, "Power (mW)")):
        for variant, color in zip(variants, SERIES):
            points = {True: [], False: []}
            for row in done:
                value = number(row, column)
                if value is not None and label(row, others) == variant:
                    points[row["passed"]].append((number(row, "clock_mhz"), value * scale))
            front = pareto_front(points[True])
            axis.plot(*zip(*front) if front else ([], []), color=color, linewidth=2, zorder=2)
            axis.scatter(*zip(*points[True]) if points[True] else ([], []), s=64, color=color,
                         edgecolor="white", linewidth=1.5, zorder=3,
                         label="passed" if len(variants) == 1 else f"{variant}, passed")
            axis.scatter(*zip(*points[False]) if points[False] else ([], []), s=46, marker="x",
                         color=color, linewidth=1.6, zorder=3,
                         label="failed" if len(variants) == 1 else f"{variant}, failed")
        axis.set_title(title)
        axis.set_xlabel("Target clock (MHz)")
        axis.margins(x=0.1)
        axis.set_ylim(0, 1.1 * max(number(row, column) or 0 for row in done) * scale)
    handles, labels = axes[0].get_legend_handles_labels()
    figure.legend(handles, labels, loc="upper center", ncol=len(labels), frameon=False,
                  bbox_to_anchor=(0.5, 1.06))
    figure.savefig(path)
    plt.close(figure)


def plot_fmax(table, path):
    names = list(table)[::-1]
    figure, axis = plt.subplots(figsize=(8, 1.4 + 0.42 * len(names)))
    axis.barh(names, [table[name]["met"] or 0 for name in names], height=0.5,
              color=SERIES[0], label="fastest clock that passed")
    axis.scatter([table[name]["estimate"] for name in names], names, s=60, marker="D",
                 color=SERIES[1], edgecolor="white", linewidth=1.2, zorder=3,
                 label="best estimate from slack")
    for index, name in enumerate(names):
        met = table[name]["met"]
        axis.text((met or 0) - 1 if met else 1, index, f"{met:.0f}" if met else "none passed",
                  va="center", ha="right" if met else "left", color="white" if met else MUTED,
                  fontsize=9)
    axis.set_title("Fmax per configuration, post-layout, all corners", pad=26)
    axis.set_xlabel("MHz")
    axis.grid(axis="y", visible=False)
    axis.legend(frameon=False, ncol=2, loc="lower left", bbox_to_anchor=(0, 1.0),
                borderaxespad=0.1)
    figure.savefig(path)
    plt.close(figure)


def plot_heatmap(rows, knobs, path):
    """Setup and hold slack for each run (row) at each corner (column)."""
    done = [row for row in rows if row["timing_stage"] == "post-layout"]
    corners = sorted((key.split("@")[1] for key in done[0] if key.startswith("setup_ws@")
                      and done[0][key]), key=lambda name: (name.split("_")[1:], name))
    figure, axes = plt.subplots(1, 2, figsize=(15, 1.9 + 0.32 * len(done)), sharey=True)
    figure.subplots_adjust(wspace=0.04)
    for axis, check in zip(axes, ("setup", "hold")):
        grid = [[number(row, f"{check}_ws@{corner}") for corner in corners] for row in done]
        limit = max(abs(value) for line in grid for value in line) or 1
        axis.imshow(grid, cmap=SLACK_COLORS, norm=TwoSlopeNorm(0, -limit, limit), aspect="auto")
        for y, line in enumerate(grid):
            for x, value in enumerate(line):
                axis.text(x, y, f"{value:.2f}", ha="center", va="center", fontsize=8,
                          fontweight="bold" if value < 0 else "normal",
                          color="white" if abs(value) > 0.65 * limit else VIOLATION if value < 0 else INK)
        axis.set_xticks([x - 0.5 for x in range(1, len(corners))], minor=True)
        axis.set_yticks([y - 0.5 for y in range(1, len(done))], minor=True)
        axis.grid(False)
        axis.grid(which="minor", color="white", linewidth=2)
        axis.tick_params(which="both", length=0)
        axis.set_xticks(range(len(corners)), corners, rotation=40, ha="right", fontsize=8)
        axis.set_yticks(range(len(done)), [label(row, knobs) for row in done], fontsize=8)
        axis.set_title(f"Worst {check} slack (ns); bold red is a violation")
        for spine in axis.spines.values():
            spine.set_visible(False)
    figure.savefig(path)
    plt.close(figure)


def markdown_table(header, rows):
    lines = ["| " + " | ".join(header) + " |", "|" + " --- |" * len(header)]
    return "\n".join(lines + ["| " + " | ".join(str(cell) for cell in row) + " |" for row in rows])


def build(folder, name, knobs, toolchain):
    folder = Path(folder)
    rows = read_results(folder / "results.csv")
    if (folder / "fmax_estimates.csv").is_file():
        with open(folder / "fmax_estimates.csv") as handle:
            found = {row["run_id"]: row["fmax_est_mhz"] for row in csv.DictReader(handle)}
        for row in rows:
            row["fmax_est_mhz"] = found.get(row["run_id"], "")
    done = [row for row in rows if row["timing_stage"] == "post-layout"]
    passed = [row for row in rows if row["passed"]]
    corners = sum(1 for key in rows[0] if key.startswith("setup_ws@")) if done else 0
    text = [
        f"# Sweep report: {name}", "",
        f"{len(rows)} runs: {len(passed)} passed, {len(done) - len(passed)} finished layout "
        f"but failed a check, {len(rows) - len(done)} have no finished layout.", "",
        f"A pass is a finished layout with no setup or hold violation at any of the "
        f"{corners} corners, no DRC errors and a clean LVS." if done else
        "No run has a finished layout yet, so there is nothing to plot.", "",
        f"Tools: LibreLane {toolchain['librelane_version']}, {toolchain['pdk']} "
        f"({toolchain['scl']}).", "",
    ]
    if done:
        plot_pareto(rows, knobs, folder / "pareto.png")
        table = fmax_rows(rows, knobs)
        plot_fmax(table, folder / "fmax.png")
        plot_heatmap(rows, knobs, folder / "slack_heatmap.png")
        power_corner = next((row["power_corner"] for row in done if row["power_corner"]), "?")
        text += [
            "## Cost against speed", "", "![Area and power against clock](pareto.png)", "",
            "Each line joins the passing runs that no other run beats on both speed and cost. "
            f"Power is at {power_corner} with the tool's default activity, not a real workload.", "",
            "## Fmax", "", "![Fmax per configuration](fmax.png)", "",
            markdown_table(["Configuration", "Fastest clock passed (MHz)", "Estimate (MHz)"],
                           [[key, f"{v['met']:.1f}" if v["met"] else "none", f"{v['estimate']:.1f}" if v["estimate"] else "-"]
                            for key, v in table.items()]), "",
            "The estimate is the clock at which the worst setup slack of a finished layout would "
            "be zero, taking the best run of each configuration. No run was made at that clock, "
            "and it ignores hold and DRC.", "",
            "## Slack by corner", "", "![Slack heatmap](slack_heatmap.png)", "",
        ]
    text += ["## Runs", "", markdown_table(
        ["Run", *knobs, "Result", "Setup slack (ns)", "Hold slack (ns)",
         "Timing stage", "Cell area (µm²)", "Power (mW)", "Time (s)"],
        [[f"`{row['run_id']}`", *(row[knob] for knob in knobs),
          "pass" if row["passed"] else f"**fail**: {row['why_not']}",
          _fixed(row, "setup_ws", 3), _fixed(row, "hold_ws", 3), row["timing_stage"] or "-",
          _fixed(row, "cell_area_um2", 0), _fixed(row, "power_mw", 3), _fixed(row, "runtime_s", 0)]
         for row in rows]), ""]
    text += _path_section(folder, rows, knobs)
    (folder / "report.md").write_text("\n".join(text))
    return folder / "report.md"


def _fixed(row, column, digits):
    value = number(row, column)
    return "-" if value is None else f"{value:.{digits}f}"


def _path_section(folder, rows, knobs):
    source = folder / "path_groups.csv"
    if not source.is_file():
        return []
    with open(source) as handle:
        groups = list(csv.DictReader(handle))
    lines = []
    for row in rows:
        mine = [g for g in groups if g["run_id"] == row["run_id"] and g["check"] == "setup"
                and g["corner"] == row["setup_corner"]]
        for group in mine[:3]:
            lines.append([label(row, knobs), group["corner"], group["from_module"],
                          group["to_module"], group["paths"], f"{float(group['worst_slack']):.3f}",
                          f"`{group['worst_start']}` to `{group['worst_end']}`"])
    if not lines:
        return []
    return ["## Critical paths by module", "",
            "The worst setup paths at each run's worst corner, one per endpoint, grouped by the "
            "modules they start and end in. Every corner is in `path_groups.csv`.", "",
            markdown_table(["Run", "Corner", "From", "To", "Paths", "Worst slack (ns)",
                            "Worst path"], lines), ""]
