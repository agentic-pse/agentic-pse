"""Compare solver traces with independent checks from the retained rescue study."""

import csv
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle

ANALYSIS_DIR = Path(__file__).resolve().parents[1]
BLUE, ORANGE, GREEN, PURPLE = "#0072B2", "#D55E00", "#009E73", "#CC79A7"
INK, MUTED = "#152D40", "#43596B"


def read_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def log_axis(ax, label, limits, powers):
    ax.set_yscale("log")
    ax.set_ylim(*limits)
    ax.set_yticks([10.0**p for p in powers])
    ax.set_ylabel(label, labelpad=6)
    ax.set_axisbelow(True)
    ax.grid(axis="y", color="#DFE6EA", linewidth=0.65)
    ax.spines[["right", "top", "left"]].set_visible(False)
    ax.spines["bottom"].set_color("#A9B8C2")
    ax.tick_params(length=0, pad=6)
    ax.minorticks_off()


def scientific(value, digits=2):
    mantissa, exponent = f"{value:.{digits - 1}e}".split("e")
    return rf"${mantissa} \times 10^{{{int(exponent)}}}$"


def conditioning(ax, rows):
    log_axis(ax, "Scaled Jacobian condition number\n(final iterate)", (1e4, 1e19), [4, 8, 12, 16])
    for power, label in [(12, "Ill-conditioned screen"), (8, "S4 acceptance limit")]:
        limit = 10**power
        ax.axhline(limit, color=MUTED, ls="--", lw=1)
        ax.annotate(
            label + rf" ($10^{{{power}}}$)",
            (0, limit),
            xytext=(-15, 5),
            textcoords="offset points",
            color=MUTED,
            fontsize=9,
        )
    ax.text(
        0,
        3e15,
        f"DOF = {rows[0]['dof']}\n(unsolved)",
        ha="center",
        va="center",
        fontsize=9,
    )
    values = [float(row["condition_number"]) for row in rows[1:]]
    ax.scatter(range(1, len(rows)), values, s=65, color=BLUE, zorder=3)
    ratio = values[0] / values[-1]
    ax.text(
        2.75,
        1e15,
        f"S1 to S4   {scientific(ratio)}-fold drop",
        ha="center",
        va="center",
        weight="bold",
    )
    for i, value in enumerate(values, 1):
        ax.annotate(
            scientific(value),
            (i, value),
            ha="center",
            xytext=(0, 10 if i in (1, 2) else -16),
            textcoords="offset points",
            fontsize=9,
        )


def traces(ax, rows, trace):
    log_axis(ax, "Ipopt primal infeasibility", (1e-11, 1e9), range(-9, 9, 4))
    # Expand the first four iterations while preserving the full restoration history.
    ax.set_xscale("symlog", linthresh=5)
    ax.set_xlim(-0.3, 108)
    ticks = [0, 1, 2, 3, 4, 5, 10, 20, 50, 100]
    ax.set_xticks(ticks, labels=ticks)
    ax.set_xlabel("Iteration (log scale after 5)", labelpad=6)
    for row, color, marker in zip(rows[1:], [ORANGE, PURPLE, BLUE, GREEN], "osD^"):
        stage = row["stage"]
        points = [p for p in trace if p["stage"] == stage]
        x = [int(p["iteration"]) for p in points]
        y = [float(p["inf_pr"]) for p in points]
        count = int(row["restoration_iters"])
        label = (
            f"{stage}   {count} in restoration"
            if count
            else f"{stage}   {scientific(y[-1], 3 if stage == 'S3' else 2)} at step {x[-1]}"
        )
        ax.plot(
            x,
            y,
            color=color,
            lw=1.5,
            marker=marker,
            ms=7 if stage == "S1" else 5,
            markevery=[i for i, p in enumerate(points) if p["restoration"] == "0"],
            label=label,
        )
        restoring = [i for i, p in enumerate(points) if p["restoration"] == "1"]
        ax.scatter(
            [x[i] for i in restoring],
            [y[i] for i in restoring],
            marker=marker,
            s=11,
            facecolor="white",
            edgecolor=color,
            lw=0.85,
            zorder=3,
        )
    ax.legend(
        loc="lower right",
        frameon=True,
        fontsize=9,
        labelspacing=0.7,
        facecolor="white",
        framealpha=1,
        edgecolor="none",
    )
    ax.text(
        0.02,
        0.11,
        "Filled   normal\nOpen   restoration",
        transform=ax.transAxes,
        color=MUTED,
        fontsize=9,
        linespacing=1.5,
    )


def balances(ax, rows):
    log_axis(ax, "Relative boundary residual", (1e-17, 1e2), range(-15, 1, 3))
    for offset, name, color, marker in [
        (-0.15, "Benzene", BLUE, "o"),
        (0, "Toluene", GREEN, "s"),
        (0.15, "Energy", ORANGE, "^"),
    ]:
        values = [float(r[name.lower() + "_residual"]) for r in rows]
        ax.scatter(
            [i + offset for i in range(len(rows))],
            values,
            color=color,
            marker=marker,
            label=name,
            s=52,
        )
    ax.axhline(1e-6, color=MUTED, ls="--", lw=1)
    ax.text(-0.25, 2.5e-6, "Closure limit  $10^{-6}$", color=MUTED, fontsize=9)
    ax.legend(loc="lower left", frameon=False, fontsize=9)
    s3 = rows[3]
    ax.text(
        3.15,
        5e-5,
        f"S3  {s3['termination'].capitalize()} exit, failed closure",
        ha="center",
        va="center",
        fontsize=9,
        weight="bold",
    )
    ax.text(
        3.6,
        1e-15,
        "S4 reaches\nmachine precision",
        ha="right",
        va="center",
        fontsize=9,
    )


def checklist(ax, rows):
    ax.set_axis_off()
    columns = [
        ("physical_exit", "Physical\nexit"),
        ("cold_start", "Cold\nstart"),
        ("tight_tolerance", "Tight tol.\n(÷100)"),
        ("balance_closure", "Balance\nclosure"),
        ("verdict", "Verdict"),
    ]
    styles = {
        "pass": ("#D9F2EA", "#005940"),
        "fail": ("#FCE6D6", "#8D3900"),
        "not_run": ("#EDF1F4", MUTED),
        "failed": ("#FCE6D6", "#8D3900"),
        "converged": ("#00684F", "white"),
    }
    ax.set(xlim=(-0.55, 5.6), ylim=(5.65, -1.55))
    for i, row in enumerate(rows):
        ax.text(-0.32, i, row["stage"], ha="center", va="center", weight="bold")
    for j, (key, title) in enumerate(columns):
        width = 1.6 if key == "verdict" else 1
        center = j + width / 2
        ax.text(center, -1, title, ha="center", va="center", fontsize=9, weight="bold")
        for i, row in enumerate(rows):
            status = row[key]
            fill, text = styles[status]
            ax.add_patch(Rectangle((j + 0.025, i - 0.45), width - 0.05, 0.9, fc=fill))
            ax.text(
                center,
                i,
                "N/R" if status == "not_run" else status.upper(),
                ha="center",
                va="center",
                fontsize=8.6,
                weight="bold",
                color=text,
            )
    ax.text(-0.5, 5.18, "N/R = not run", fontsize=9, color=MUTED)


def present(analysis_dir: Path) -> Path:
    results = analysis_dir / "results"
    rows = read_rows(results / "stage_summary.csv")
    trace = read_rows(results / "ipopt_trace.csv")
    fig, ((a, b), (c, d)) = plt.subplots(2, 2, figsize=(12, 8.2))
    fig.subplots_adjust(
        left=0.08, right=0.975, bottom=0.065, top=0.91, wspace=0.24, hspace=0.48
    )
    for ax, title in zip(
        (a, b, c, d),
        [
            "A   Jacobian conditioning",
            "B   Ipopt feasibility and restoration",
            "C   Boundary balance closure",
            "D   Convergence checks",
        ],
    ):
        ax.set_title(title, loc="left", fontsize=13, weight="bold", pad=15, color=INK)
    for ax in (a, c):
        ax.set_xticks(range(len(rows)), labels=[r["stage"] for r in rows])
        ax.set_xlim(-0.5, len(rows) - 0.5)
    conditioning(a, rows)
    traces(b, rows, trace)
    balances(c, rows)
    checklist(d, rows)
    output = analysis_dir / "figures/convergence-rescue.png"
    output.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(output, dpi=300, facecolor="white")
    plt.close(fig)
    return output


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ANALYSIS_DIR
    print(f"Rendered: {present(target)}")
