"""Render the claim-led HDA optimization and VLE comparison figure from retained results."""

from __future__ import annotations

import csv
import json
from pathlib import Path
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

SCRIPT_DIR = Path(__file__).resolve().parent
ANALYSIS_DIR = SCRIPT_DIR.parent
STYLE_PATH = ANALYSIS_DIR.parents[3] / "plugin/assets/visualize/project/matplotlib/pse.mplstyle"


def load_sweep(path: Path) -> list[dict[str, float]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [{k: float(v) for k, v in row.items()} for row in csv.DictReader(handle)]


def present(analysis_dir: Path) -> tuple[Path, Path]:
    results_dir = analysis_dir / "results"
    figures_dir = analysis_dir / "figures"
    figures_dir.mkdir(parents=True, exist_ok=True)

    summary = json.loads((results_dir / "optimization_summary.json").read_text(encoding="utf-8"))
    bound = json.loads((results_dir / "bound_certification.json").read_text(encoding="utf-8"))
    sweep = load_sweep(results_dir / "flash_profile_sweep.csv")

    if STYLE_PATH.is_file():
        plt.style.use(str(STYLE_PATH))
    plt.rcParams["pdf.fonttype"] = 42
    plt.rcParams["ps.fonttype"] = 42

    t_vals = [row["flash_temperature_K"] for row in sweep]
    p_ideal = [row["ideal_profit_MUSD_per_yr"] for row in sweep]
    p_saft = [row["pcsaft_profit_MUSD_per_yr"] for row in sweep]
    pb_ideal = [row["ideal_purge_benzene_kmol_h"] for row in sweep]
    pb_saft = [row["pcsaft_purge_benzene_kmol_h"] for row in sweep]

    loc = summary["local_cw_optimum"]
    glb = summary["global_chilled_optimum"]
    loc_t = loc["decisions"]["flash_temperature_T_F_K"]
    loc_p = loc["economics_MUSD_per_yr"]["profit"]
    glb_t = glb["decisions"]["flash_temperature_T_F_K"]
    glb_p = glb["economics_MUSD_per_yr"]["profit"]
    ub_p = bound["certified_global_upper_bound_MUSD_per_yr"]

    loc_pb_id = loc["benzene_purge_kmol_h"]
    glb_pb_id = glb["benzene_purge_kmol_h"]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(7.0, 3.1), constrained_layout=True)

    # Panel (a): Profit profile, local vs global incumbent, certified UB, and PC-SAFT shift
    ax1.plot(t_vals, p_ideal, color="#0072B2", linestyle="-", marker="", linewidth=1.7, label="Ideal VLE profile")
    ax1.plot(t_vals, p_saft, color="#D55E00", linestyle="--", marker="", linewidth=1.6, label="PC-SAFT closed loop")
    ax1.axhline(ub_p, color="#222222", linestyle=":", linewidth=1.2, label="Certified upper bound")
    ax1.axvline(335.0, color="#777777", linestyle="-.", linewidth=0.9, alpha=0.7)

    ax1.plot(
        [loc_t], [loc_p],
        marker="s", markersize=6.5, markerfacecolor="white", markeredgecolor="#0072B2", markeredgewidth=1.4,
        linestyle="none", zorder=5, label="Local (CW)",
    )
    ax1.plot(
        [glb_t], [glb_p],
        marker="o", markersize=6.5, markerfacecolor="#009E73", markeredgecolor="#111111", markeredgewidth=1.0,
        linestyle="none", zorder=6, label="Global (chilled)",
    )

    ax1.annotate(
        f"Global: {glb_p:.3f}",
        xy=(glb_t, glb_p),
        xytext=(314.0, 20.97),
        fontsize=8.0,
        arrowprops={"arrowstyle": "->", "color": "#222222", "lw": 0.8},
    )
    ax1.annotate(
        f"Local: {loc_p:.3f}",
        xy=(loc_t, loc_p),
        xytext=(340.0, 20.69),
        fontsize=8.0,
        arrowprops={"arrowstyle": "->", "color": "#0072B2", "lw": 0.8},
    )
    ax1.text(336.3, 18.88, "CW: 335 K", fontsize=7.6, color="#555555", ha="left", va="bottom")

    ax1.set_title("(a) Profit, global bound, and VLE shift", fontsize=9.6, loc="left")
    ax1.set_xlabel("Flash temperature (K)")
    ax1.set_ylabel("Annualized profit (M$/yr)")
    ax1.set_xlim(307.0, 356.0)
    ax1.set_ylim(18.70, 21.18)
    ax1.legend(loc="lower left", fontsize=7.4, frameon=False, handlelength=2.0)

    # Panel (b): Benzene purge loss at 35 bar (Ideal vs PC-SAFT)
    ax2.plot(t_vals, pb_ideal, color="#0072B2", linestyle="-", marker="", linewidth=1.7, label="Ideal Raoult flash")
    ax2.plot(t_vals, pb_saft, color="#D55E00", linestyle="--", marker="", linewidth=1.6, label="PC-SAFT closed loop")
    ax2.fill_between(t_vals, pb_ideal, pb_saft, color="#D55E00", alpha=0.10)
    ax2.axvline(335.0, color="#777777", linestyle="-.", linewidth=0.9, alpha=0.7)

    ax2.plot(
        [loc_t], [loc_pb_id],
        marker="s", markersize=6.0, markerfacecolor="white", markeredgecolor="#0072B2", markeredgewidth=1.4,
        linestyle="none", zorder=5,
    )
    ax2.plot(
        [glb_t], [glb_pb_id],
        marker="o", markersize=6.0, markerfacecolor="#009E73", markeredgecolor="#111111", markeredgewidth=1.0,
        linestyle="none", zorder=6,
    )

    ax2.annotate(
        "+40% benzene purge\nunder PC-SAFT",
        xy=(loc_t, 2.328),
        xytext=(310.5, 2.82),
        fontsize=7.9,
        color="#A64400",
        linespacing=1.55,
        arrowprops={"arrowstyle": "->", "color": "#D55E00", "lw": 0.8},
    )
    ax2.text(
        336.5, 0.16,
        "PC-SAFT liquid:\n5.3 mol% $\\mathrm{H}_2+\\mathrm{CH}_4$\n(0% ideal)",
        fontsize=7.3,
        color="#333333",
        ha="left",
        va="bottom",
        linespacing=1.65,
    )

    ax2.set_title("(b) Benzene purge loss (35 bar)", fontsize=9.6, loc="left")
    ax2.set_xlabel("Flash temperature (K)")
    ax2.set_ylabel("Benzene purge loss (kmol/h)")
    ax2.set_xlim(307.0, 356.0)
    ax2.set_ylim(0.0, 4.25)
    ax2.legend(loc="upper left", fontsize=7.8, frameon=False, handlelength=2.1)

    pdf_path = figures_dir / "hda-optimization-and-vle.pdf"
    png_path = figures_dir / "hda-optimization-and-vle.png"
    fig.savefig(pdf_path)
    fig.savefig(png_path, dpi=300)
    plt.close(fig)
    return pdf_path, png_path


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ANALYSIS_DIR
    pdf_out, png_out = present(target)
    print(f"Rendered: {pdf_out} and {png_out}")
