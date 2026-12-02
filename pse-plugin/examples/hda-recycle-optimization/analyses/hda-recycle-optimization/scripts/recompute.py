"""Independent pure-stdlib recomputation and certification of HDA results.

Reads only the retained inputs (``inputs/``) and retained numerical tables
(``results/``), without importing Pyomo, Ipopt, NumPy, or ``epcsaft``.
Independently checks:
  1. Overall plant mass, carbon atom, and hydrogen atom balances from raw streams.
  2. Unit-by-unit species balances (Mixer M101, Reactor R101 with Douglas
     selectivity stoichiometry, Flash F101, Splitter S101, Distillation D101).
  3. Recycle loop closure, H2:toluene inlet ratio, and Raoult's-law K-values.
  4. NASA-9 ideal-gas duties and annualized profit economics.
  5. Second-order KKT curvature (strictly negative reduced Hessian eigenvalues).
  6. Outward-rounded Mean-Value Interval AD spatial branch-and-bound global
     upper bound over the full declared operating box.
  7. Materiality of the ideal-VLE vs. PC-SAFT discrepancy at 35 bar.
"""

from __future__ import annotations

import csv
import json
import math
from pathlib import Path
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
ANALYSIS_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from hda_model import (
    SPECIES_4,
    SPECIES_5,
    certify_global_bound,
    h_ig_kJ_per_mol,
    load_inputs,
    nasa_lookup,
    psat_bar,
    selectivity_douglas,
    verify_kkt_second_order,
)

# Carbon and hydrogen atom counts per molecule
C_ATOMS = {"hydrogen": 0, "methane": 1, "benzene": 6, "toluene": 7, "diphenyl": 12}
H_ATOMS = {"hydrogen": 2, "methane": 4, "benzene": 6, "toluene": 8, "diphenyl": 10}


def read_streams(path: Path) -> dict[str, dict[str, float]]:
    table: dict[str, dict[str, float]] = {}
    with path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            name = row["stream"]
            table[name] = {s: float(row[f"{s}_kmol_h"]) for s in SPECIES_5}
            table[name]["total_kmol_h"] = float(row["total_kmol_h"])
            table[name]["total_kg_h"] = float(row["total_kg_h"])
    return table


def audit_stream_table(case: dict, nasa: dict, streams: dict[str, dict[str, float]], record: dict) -> dict:
    """Recompute every balance, VLE ratio, duty, and profit from raw streams alone."""
    r_gas, coeffs, molar_mass = nasa_lookup(nasa)
    dec = record["decisions"]
    conv_x = float(dec["conversion_X"])
    phi_p = float(dec["purge_fraction_phi_p"])
    temp_f = float(dec["flash_temperature_T_F_K"])

    # Reporting-scale tolerances (half reporting increment for displayed values, tighter for raw balances)
    flow_tol = 1e-4  # kmol/h
    mass_tol = 1e-2  # kg/h
    profit_tol = 0.5 * float(case["verification"]["reporting_increments"]["profit_MUSD_per_yr"])

    f_tol = streams["fresh_toluene"]
    f_gas = streams["fresh_makeup_gas"]
    r_vap = streams["vapor_recycle"]
    r_liq = streams["liquid_recycle"]
    rx_in = streams["reactor_inlet"]
    rx_out = streams["reactor_effluent"]
    f_vap = streams["flash_vapor"]
    f_liq = streams["flash_liquid"]
    purge = streams["gas_purge"]
    prod = streams["benzene_product"]
    bot = streams["heavy_bottoms"]

    # 1. Stream totals consistency
    max_stream_tot_err = 0.0
    max_stream_mass_err = 0.0
    for sname, row in streams.items():
        mol_sum = sum(row[s] for s in SPECIES_5)
        mass_sum = sum(row[s] * molar_mass[s] for s in SPECIES_5)
        max_stream_tot_err = max(max_stream_tot_err, abs(mol_sum - row["total_kmol_h"]))
        max_stream_mass_err = max(max_stream_mass_err, abs(mass_sum - row["total_kg_h"]))
    assert max_stream_tot_err < flow_tol, f"Stream molar sum error: {max_stream_tot_err}"
    assert max_stream_mass_err < mass_tol, f"Stream mass sum error: {max_stream_mass_err}"

    # 2. Overall plant mass, C-atom, and H-atom balances
    in_mass = f_tol["total_kg_h"] + f_gas["total_kg_h"]
    out_mass = purge["total_kg_h"] + prod["total_kg_h"] + bot["total_kg_h"]
    mass_closure_kg_h = abs(in_mass - out_mass)
    assert mass_closure_kg_h < mass_tol, f"Overall mass imbalance: {mass_closure_kg_h} kg/h"

    c_in = sum((f_tol[s] + f_gas[s]) * C_ATOMS[s] for s in SPECIES_5)
    c_out = sum((purge[s] + prod[s] + bot[s]) * C_ATOMS[s] for s in SPECIES_5)
    h_in = sum((f_tol[s] + f_gas[s]) * H_ATOMS[s] for s in SPECIES_5)
    h_out = sum((purge[s] + prod[s] + bot[s]) * H_ATOMS[s] for s in SPECIES_5)
    assert abs(c_in - c_out) < flow_tol, f"Carbon balance error: {abs(c_in - c_out)}"
    assert abs(h_in - h_out) < flow_tol, f"Hydrogen balance error: {abs(h_in - h_out)}"

    # 3. Mixer M101 species balance + feed composition + H2:toluene ratio
    assert abs(f_tol["toluene"] - case["fresh_toluene_feed_kmol_h"]) < flow_tol
    z_h = case["makeup_gas_mole_fraction"]["hydrogen"]
    z_m = case["makeup_gas_mole_fraction"]["methane"]
    assert abs(f_gas["hydrogen"] - z_h * f_gas["total_kmol_h"]) < flow_tol
    assert abs(f_gas["methane"] - z_m * f_gas["total_kmol_h"]) < flow_tol
    max_mix_err = max(abs(rx_in[s] - (f_tol[s] + f_gas[s] + r_vap[s] + r_liq[s])) for s in SPECIES_5)
    assert max_mix_err < flow_tol, f"Mixer M101 error: {max_mix_err}"

    h2_ratio = rx_in["hydrogen"] / rx_in["toluene"]
    assert abs(h2_ratio - case["reactor"]["h2_to_toluene_inlet_molar_ratio"]) < 1e-5, f"H2:toluene ratio {h2_ratio}"

    # 4. Reactor R101 stoichiometry (main HDA + Douglas diphenyl side reaction)
    sel = selectivity_douglas(case, conv_x)
    xi1 = conv_x * rx_in["toluene"]
    xi2 = 0.5 * (1.0 - sel) * xi1
    expected_rx_out = {
        "hydrogen": rx_in["hydrogen"] - xi1 + xi2,
        "methane": rx_in["methane"] + xi1,
        "benzene": rx_in["benzene"] + xi1 - 2.0 * xi2,
        "toluene": rx_in["toluene"] - xi1,
        "diphenyl": rx_in["diphenyl"] + xi2,
    }
    max_rx_err = max(abs(rx_out[s] - expected_rx_out[s]) for s in SPECIES_5)
    assert max_rx_err < flow_tol, f"Reactor R101 stoichiometry error: {max_rx_err}"

    # 5. Flash F101 species balance & ideal Raoult's-law K-value check
    max_flash_err = max(abs(rx_out[s] - (f_vap[s] + f_liq[s])) for s in SPECIES_5)
    assert max_flash_err < flow_tol, f"Flash F101 balance error: {max_flash_err}"
    assert abs(f_liq["hydrogen"]) < 1e-9 and abs(f_liq["methane"]) < 1e-9 and abs(f_vap["diphenyl"]) < 1e-9

    p_f = case["flash"]["pressure_bar"]
    k_b_expected = psat_bar(case, "benzene", temp_f) / p_f
    k_t_expected = psat_bar(case, "toluene", temp_f) / p_f
    k_b_obs = (f_vap["benzene"] / f_vap["total_kmol_h"]) / (f_liq["benzene"] / f_liq["total_kmol_h"])
    k_t_obs = (f_vap["toluene"] / f_vap["total_kmol_h"]) / (f_liq["toluene"] / f_liq["total_kmol_h"])
    assert abs(k_b_obs - k_b_expected) < 1e-7, f"Flash K_benzene mismatch: {k_b_obs} vs {k_b_expected}"
    assert abs(k_t_obs - k_t_expected) < 1e-7, f"Flash K_toluene mismatch: {k_t_obs} vs {k_t_expected}"

    # 6. Splitter S101 & Distillation D101 balances
    max_split_err = max(
        max(abs(purge[s] - phi_p * f_vap[s]), abs(r_vap[s] - (1.0 - phi_p) * f_vap[s])) for s in SPECIES_5
    )
    assert max_split_err < flow_tol, f"Splitter S101 error: {max_split_err}"

    eta_b = case["distillation"]["benzene_recovery_to_product"]
    eta_t = case["distillation"]["toluene_recovery_to_recycle"]
    max_dist_err = max(
        abs(prod["benzene"] - eta_b * f_liq["benzene"]),
        abs(r_liq["benzene"] - (1.0 - eta_b) * f_liq["benzene"]),
        abs(r_liq["toluene"] - eta_t * f_liq["toluene"]),
        abs(prod["toluene"] - (1.0 - eta_t) * f_liq["toluene"]),
        abs(bot["diphenyl"] - f_liq["diphenyl"]),
        max(abs(f_liq[s] - (prod[s] + r_liq[s] + bot[s])) for s in SPECIES_5),
    )
    assert max_dist_err < flow_tol, f"Distillation D101 error: {max_dist_err}"

    # 7. Independent NASA-9 energy duties and annualized economics from raw streams
    t_r = case["reactor"]["temperature_K"]
    hx = case["heat_integration"]
    t_hx = hx["fehe_outlet_reference_K"]
    fehe_frac = hx["fehe_recovery_fraction"]
    dh_vap = hx["aromatics_latent_heat_kJ_per_mol"]
    fl = case["flash"]
    cp_cfg = case["compressor"]
    hours = case["operating_hours_per_year"]

    h_tr = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_r) for s in SPECIES_4}
    h_hx = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_hx) for s in SPECIES_4}
    h_tf = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, temp_f) for s in SPECIES_4}

    q_heat = (
        sum(rx_in[s] * (h_tr[s] - h_tf[s]) for s in SPECIES_4)
        + (f_tol["toluene"] + r_liq["benzene"] + r_liq["toluene"]) * dh_vap
    ) / 1000.0
    q_fehe = fehe_frac * sum(rx_out[s] * (h_tr[s] - h_hx[s]) for s in SPECIES_4) / 1000.0
    q_furn = q_heat - q_fehe

    tau = fl["cooling_transition_width_K"]
    dt_ref = tau * math.log1p(math.exp((fl["cooling_water_limit_K"] - temp_f) / tau))
    t_split = temp_f + dt_ref
    h_ts = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_split) for s in SPECIES_4}
    l_arom = f_liq["benzene"] + f_liq["toluene"]
    q_cool = (sum(rx_out[s] * (h_tr[s] - h_tf[s]) for s in SPECIES_4) + l_arom * dh_vap) / 1000.0 - q_fehe
    q_ref = (
        sum(rx_out[s] * (h_ts[s] - h_tf[s]) for s in SPECIES_4)
        + l_arom * fl["chiller_condensation_fraction"] * (dt_ref / (dt_ref + fl["chiller_condensation_half_dT_K"])) * dh_vap
    ) / 1000.0
    q_cw = q_cool - q_ref

    t_evap = temp_f - fl["chiller_evaporator_approach_K"]
    lift_tau = fl["chiller_lift_smoothing_K"]
    dt_lift = lift_tau * math.log1p(math.exp((fl["chiller_condenser_sink_K"] - t_evap) / lift_tau)) + fl["chiller_min_lift_K"]
    w_ref = q_ref * (dt_lift / (fl["chiller_carnot_efficiency"] * t_evap))

    gamma = cp_cfg["heat_capacity_ratio"]
    p_ratio = cp_cfg["discharge_pressure_bar"] / cp_cfg["suction_pressure_bar"]
    w_comp = (
        (sum(r_vap[s] for s in SPECIES_4) * r_gas * temp_f / 1e6)
        * (gamma / (gamma - 1.0))
        * (p_ratio ** ((gamma - 1.0) / gamma) - 1.0)
        / cp_cfg["isentropic_efficiency"]
    )
    q_reb = l_arom * case["distillation"]["reboiler_duty_kJ_per_mol_aromatics_feed"] / 1000.0
    v_rx = case["reactor"]["volume_sizing_factor_m3_per_kmol_h"] * sum(rx_in[s] for s in SPECIES_4) * (-math.log(1.0 - conv_x))

    econ = case["economics"]
    lhv = case["lower_heating_values_kJ_per_mol"]
    cap_cfg = econ["annualized_capital_MUSD_per_yr"]
    exp_c = cap_cfg["exponent"]
    q_eps = cap_cfg["chiller_var_eps_GJ_h"]

    fuel_gj_h = (sum(purge[s] * lhv[s] for s in SPECIES_4) + bot["diphenyl"] * lhv["diphenyl"]) / 1000.0
    rev = (prod["benzene"] * econ["benzene_price_usd_per_kmol"] + fuel_gj_h * econ["fuel_credit_usd_per_GJ"]) * hours / 1e6
    opex = (
        f_tol["toluene"] * econ["toluene_price_usd_per_kmol"]
        + f_gas["total_kmol_h"] * econ["makeup_gas_price_usd_per_kmol"]
        + q_furn * econ["furnace_fuel_usd_per_GJ"]
        + q_reb * econ["reboiler_steam_usd_per_GJ"]
        + q_cw * econ["cooling_water_usd_per_GJ"]
        + (w_comp + w_ref) * econ["electricity_usd_per_GJ"]
    ) * hours / 1e6
    cap_ref = (
        cap_cfg["chiller_base_MUSD_per_yr"] * (q_ref / (q_ref + cap_cfg["chiller_half_duty_GJ_h"]))
        + cap_cfg["chiller_var_coeff"] * ((q_ref + q_eps) ** exp_c - q_eps**exp_c)
    )
    capex = (
        cap_cfg["reactor_coeff"] * (v_rx**exp_c)
        + cap_cfg["compressor_coeff"] * (w_comp**exp_c)
        + cap_cfg["distillation_coeff"] * (l_arom**exp_c)
        + cap_cfg["fehe_coeff"] * (q_fehe**exp_c)
        + cap_ref
    )
    profit = rev - opex - capex
    reported_profit = float(record["economics_MUSD_per_yr"]["profit"])
    assert abs(profit - reported_profit) < profit_tol, f"Profit mismatch: {profit:.6f} vs {reported_profit:.6f}"

    # 8. Independent second-order KKT curvature check
    kkt = verify_kkt_second_order(case, nasa, conv_x, phi_p, temp_f)
    assert kkt["strict_second_order_local_max"], f"KKT second-order check failed: {kkt}"

    return {
        "mass_closure_kg_h": mass_closure_kg_h,
        "carbon_closure_kmol_h": abs(c_in - c_out),
        "hydrogen_closure_kmol_h": abs(h_in - h_out),
        "max_unit_species_error_kmol_h": max(max_mix_err, max_rx_err, max_flash_err, max_split_err, max_dist_err),
        "recomputed_profit_MUSD_per_yr": profit,
        "profit_diff_MUSD_per_yr": abs(profit - reported_profit),
        "kkt_strict_local_max": kkt["strict_second_order_local_max"],
        "reduced_hessian_eigs": kkt["free_reduced_hessian_eigenvalues"],
    }


def recompute_all(analysis_dir: Path) -> dict:
    inputs_dir = ANALYSIS_DIR / "inputs"
    results_dir = analysis_dir / "results"
    case, nasa = load_inputs(inputs_dir)
    summary = json.loads((results_dir / "optimization_summary.json").read_text(encoding="utf-8"))
    bound_saved = json.loads((results_dir / "bound_certification.json").read_text(encoding="utf-8"))

    local_streams = read_streams(results_dir / "streams_local_cw.csv")
    global_streams = read_streams(results_dir / "streams_global_chilled.csv")

    local_audit = audit_stream_table(case, nasa, local_streams, summary["local_cw_optimum"])
    global_audit = audit_stream_table(case, nasa, global_streams, summary["global_chilled_optimum"])

    local_profit = local_audit["recomputed_profit_MUSD_per_yr"]
    global_profit = global_audit["recomputed_profit_MUSD_per_yr"]
    gain = global_profit - local_profit

    # Independent outward-rounded interval-AD spatial branch-and-bound certification
    bound_recomp = certify_global_bound(case, nasa, incumbent_profit=global_profit)
    ub = bound_recomp["certified_global_upper_bound_MUSD_per_yr"]
    gap = ub - global_profit
    target_gap = float(case["verification"]["sbb_target_gap_MUSD_per_yr"])

    assert ub > local_profit, f"Certified UB {ub:.6f} does not exceed local optimum {local_profit:.6f}"
    assert global_profit > local_profit + 0.05, f"Global optimum {global_profit:.6f} does not materially beat local {local_profit:.6f}"
    assert global_profit <= ub + 1e-12, f"Global incumbent {global_profit:.6f} exceeds certified UB {ub:.6f}"
    assert gap <= target_gap, f"Certified gap {gap:.6f} exceeds target {target_gap:.6f}"
    assert abs(ub - float(bound_saved["certified_global_upper_bound_MUSD_per_yr"])) < 1e-4, "Saved vs recomputed UB mismatch"

    # Check PC-SAFT vs Ideal VLE comparison table
    with (results_dir / "vle_comparison.csv").open(newline="", encoding="utf-8") as handle:
        vle_rows = {row["operating_point"]: row for row in csv.DictReader(handle)}
    assert set(vle_rows) == {"local_cw", "global_chilled"}

    profit_inc = float(case["verification"]["reporting_increments"]["profit_MUSD_per_yr"])
    for key in ("local_cw", "global_chilled"):
        row = vle_rows[key]
        shift = abs(float(row["profit_shift_MUSD_per_yr"]))
        vap_inc = float(row["single_pass_vapor_benzene_increase_pct"])
        dissolved = float(row["pcsaft_closed_loop_dissolved_light_gas_mol_pct"])
        assert shift > 50.0 * profit_inc, f"{key}: ideal vs PC-SAFT profit shift {shift} not material"
        assert vap_inc > 25.0, f"{key}: vapor benzene enhancement {vap_inc}% unexpectedly small"
        assert dissolved > 2.0, f"{key}: dissolved light gas {dissolved} mol% unexpectedly small"

    return {
        "local_cw_audit": local_audit,
        "global_chilled_audit": global_audit,
        "local_profit_MUSD_per_yr": local_profit,
        "global_profit_MUSD_per_yr": global_profit,
        "global_minus_local_MUSD_per_yr": gain,
        "certified_global_upper_bound_MUSD_per_yr": ub,
        "certified_gap_MUSD_per_yr": gap,
        "certified_gap_pct": 100.0 * gap / global_profit,
        "sbb_splits": bound_recomp["splits"],
        "vle_profit_shift_local_cw_MUSD_per_yr": float(vle_rows["local_cw"]["profit_shift_MUSD_per_yr"]),
        "vle_profit_shift_global_chilled_MUSD_per_yr": float(vle_rows["global_chilled"]["profit_shift_MUSD_per_yr"]),
        "all_checks_passed": True,
    }


if __name__ == "__main__":
    target = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ANALYSIS_DIR
    report = recompute_all(target)
    print(json.dumps(report, indent=2))
