"""Run the HDA Pyomo+Ipopt optimization, interval-AD global bound, and PC-SAFT check.

Usage:
    python3 analyses/hda-recycle-optimization/scripts/run.py [output_dir]

If ``output_dir`` is omitted, results are written to the analysis directory's
``results/`` folder. Requires Pyomo, Ipopt, and ``epcsaft`` for live replay.
"""

from __future__ import annotations

import csv
import json
import math
import os
from pathlib import Path
import shutil
import sys

SCRIPT_DIR = Path(__file__).resolve().parent
ANALYSIS_DIR = SCRIPT_DIR.parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

import pyomo
import pyomo.environ as pyo

from hda_model import (
    SPECIES_4,
    SPECIES_5,
    build_pyomo_model,
    certify_global_bound,
    evaluate_steady_state,
    h_ig_kJ_per_mol,
    load_inputs,
    nasa_lookup,
    psat_bar,
    selectivity_douglas,
    verify_kkt_second_order,
)


def find_ipopt() -> str:
    env_bin = os.environ.get("IPOPT_EXECUTABLE")
    if env_bin and Path(env_bin).is_file():
        return env_bin
    which_bin = shutil.which("ipopt")
    if which_bin:
        return which_bin
    idaes_bin = Path.home() / ".idaes" / "bin" / "ipopt"
    if idaes_bin.is_file():
        return str(idaes_bin)
    raise RuntimeError("Ipopt executable not found on PATH, IPOPT_EXECUTABLE, or ~/.idaes/bin/ipopt")


def solve_pyomo_nlp(case: dict, nasa: dict, init_decisions: dict, ipopt_exe: str, fix_tf: float | None = None) -> dict:
    model = build_pyomo_model(case, nasa, init_decisions)
    if fix_tf is not None:
        model.T_F.fix(float(fix_tf))

    opt = pyo.SolverFactory("ipopt", executable=ipopt_exe)
    tol = float(case["verification"]["ipopt_tol"])
    opt.options["tol"] = tol
    opt.options["acceptable_tol"] = tol
    opt.options["constr_viol_tol"] = tol
    opt.options["bound_relax_factor"] = 0.0
    opt.options["max_iter"] = 300
    res = opt.solve(model, tee=False)

    conv_x = float(pyo.value(model.X))
    phi_p = float(pyo.value(model.phi_p))
    temp_f = float(pyo.value(model.T_F))
    obj_val = float(pyo.value(model.profit))

    # Evaluate max primal constraint residual directly on Pyomo constraints
    max_resid = 0.0
    for con in model.component_data_objects(pyo.Constraint, active=True):
        body = float(pyo.value(con.body))
        rhs = float(pyo.value(con.lower))
        max_resid = max(max_resid, abs(body - rhs))

    state = evaluate_steady_state(case, nasa, conv_x, phi_p, temp_f)
    # Cross-check Pyomo objective against exact steady-state evaluator
    obj_diff = abs(obj_val - state["economics_MUSD_per_yr"]["profit"])
    if obj_diff > 1e-6:
        raise RuntimeError(f"Pyomo vs algebraic steady-state mismatch: {obj_diff:.3e} M$/yr")

    return {
        "termination_condition": str(res.solver.termination_condition),
        "pyomo_profit_MUSD_per_yr": obj_val,
        "max_constraint_residual": max_resid,
        "decisions": {"conversion_X": conv_x, "purge_fraction_phi_p": phi_p, "flash_temperature_T_F_K": temp_f},
        "state": state,
    }


def write_stream_csv(path: Path, state: dict) -> None:
    molar_mass = state["molar_mass_g_per_mol"]
    rows = []
    for stream_name, comp_flows in state["streams_kmol_h"].items():
        tot_mol = sum(comp_flows.values())
        tot_mass = sum(comp_flows[s] * molar_mass[s] for s in SPECIES_5)
        row = {"stream": stream_name}
        for s in SPECIES_5:
            row[f"{s}_kmol_h"] = f"{comp_flows[s]:.8f}"
        row["total_kmol_h"] = f"{tot_mol:.8f}"
        row["total_kg_h"] = f"{tot_mass:.8f}"
        rows.append(row)
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def write_csv(path: Path, rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def load_epcsaft_model(inputs_dir: Path):
    import epcsaft

    doc = json.loads((inputs_dir / "hda_pc_saft_parameters.json").read_text(encoding="utf-8"))
    params = epcsaft.Parameters.from_mapping(doc, components=list(SPECIES_4))
    tc = epcsaft.ThermochemistryPacket(inputs_dir / "nasa9_hda_species.json").select(list(SPECIES_4))
    return epcsaft.Mixture(params, thermochemistry=tc), epcsaft.__version__


def solve_pcsaft_flash(saft_model, temp_k: float, press_bar: float, feed_4: dict[str, float], x_guess=None, y_guess=None):
    from epcsaft.equilibrium import MoleFractions, Phase, Problem, solve_equilibrium

    tot = sum(feed_4[s] for s in SPECIES_4)
    z = {s: feed_4[s] / tot for s in SPECIES_4}
    xg = x_guess or {"hydrogen": 0.004, "methane": 0.048, "benzene": 0.65, "toluene": 0.298}
    yg = y_guess or {"hydrogen": 0.25, "methane": 0.73, "benzene": 0.015, "toluene": 0.005}
    prob = Problem(
        phases=[
            Phase("L", kind="liquid", composition_guess=xg),
            Phase("V", kind="vapor", composition_guess=yg),
        ],
        T=temp_k,
        P=press_bar * 1e5,
        feed=MoleFractions(z),
    )
    res = solve_equilibrium(saft_model, prob)
    if not res.success:
        raise RuntimeError(f"epcsaft flash did not converge at T={temp_k:.2f} K, P={press_bar:.2f} bar: {res.message}")
    x0, x1 = res.mole_fractions[:4], res.mole_fractions[4:]
    if x0[2] >= x1[2]:
        l_frac, v_frac, x_vec, y_vec = res.amounts[0], res.amounts[1], x0, x1
    else:
        l_frac, v_frac, x_vec, y_vec = res.amounts[1], res.amounts[0], x1, x0
    x_map = dict(zip(SPECIES_4, x_vec))
    y_map = dict(zip(SPECIES_4, y_vec))
    l_flows = {s: tot * l_frac * x_map[s] for s in SPECIES_4}
    v_flows = {s: tot * v_frac * y_map[s] for s in SPECIES_4}
    return l_frac, v_frac, x_map, y_map, l_flows, v_flows


def solve_pcsaft_closed_loop(case: dict, nasa: dict, saft_model, conv_x: float, phi_p: float, temp_f: float) -> dict:
    """Close the steady-state HDA recycle loop using PC-SAFT VLE at (T_F, P_F)."""
    r_gas, coeffs, _ = nasa_lookup(nasa)
    f_t0 = case["fresh_toluene_feed_kmol_h"]
    z_h = case["makeup_gas_mole_fraction"]["hydrogen"]
    z_m = case["makeup_gas_mole_fraction"]["methane"]
    t_r = case["reactor"]["temperature_K"]
    r_h2 = case["reactor"]["h2_to_toluene_inlet_molar_ratio"]
    v_factor = case["reactor"]["volume_sizing_factor_m3_per_kmol_h"]
    p_f = case["flash"]["pressure_bar"]
    eta_b = case["distillation"]["benzene_recovery_to_product"]
    eta_t = case["distillation"]["toluene_recovery_to_recycle"]
    q_reb_spec = case["distillation"]["reboiler_duty_kJ_per_mol_aromatics_feed"]
    hours = case["operating_hours_per_year"]

    hx = case["heat_integration"]
    t_hx = hx["fehe_outlet_reference_K"]
    fehe_frac = hx["fehe_recovery_fraction"]
    dh_vap = hx["aromatics_latent_heat_kJ_per_mol"]

    fl = case["flash"]
    t_cw_lim = fl["cooling_water_limit_K"]
    tau = fl["cooling_transition_width_K"]
    cond_frac = fl["chiller_condensation_fraction"]
    cond_half = fl["chiller_condensation_half_dT_K"]
    evap_app = fl["chiller_evaporator_approach_K"]
    sink_k = fl["chiller_condenser_sink_K"]
    min_lift = fl["chiller_min_lift_K"]
    lift_tau = fl["chiller_lift_smoothing_K"]
    eta_carnot = fl["chiller_carnot_efficiency"]

    cp_cfg = case["compressor"]
    p_ratio = cp_cfg["discharge_pressure_bar"] / cp_cfg["suction_pressure_bar"]
    gamma = cp_cfg["heat_capacity_ratio"]
    eta_comp = cp_cfg["isentropic_efficiency"]

    sel = selectivity_douglas(case, conv_x)
    seed = evaluate_steady_state(case, nasa, conv_x, phi_p, temp_f)
    r_v = {s: seed["streams_kmol_h"]["vapor_recycle"][s] for s in SPECIES_4}
    r_l = {
        "benzene": seed["streams_kmol_h"]["liquid_recycle"]["benzene"],
        "toluene": seed["streams_kmol_h"]["liquid_recycle"]["toluene"],
    }
    x_guess, y_guess = None, None
    err = math.inf
    iters = 0

    # Wegstein-accelerated tear-stream closure on the 6 recycle flows
    keys = ("rv_hydrogen", "rv_methane", "rv_benzene", "rv_toluene", "rl_benzene", "rl_toluene")

    def unpack(vec):
        return (
            {"hydrogen": vec[0], "methane": vec[1], "benzene": vec[2], "toluene": vec[3]},
            {"benzene": vec[4], "toluene": vec[5]},
        )

    def pack(rv_d, rl_d):
        return [rv_d["hydrogen"], rv_d["methane"], rv_d["benzene"], rv_d["toluene"], rl_d["benzene"], rl_d["toluene"]]

    x_cur = pack(r_v, r_l)
    x_prev, g_prev = None, None

    for it in range(1, 200):
        iters = it
        rv_d, rl_d = unpack(x_cur)
        n_in_t = f_t0 + rv_d["toluene"] + rl_d["toluene"]
        n_in_h = r_h2 * n_in_t
        f_g0 = (n_in_h - rv_d["hydrogen"]) / z_h
        n_in_m = z_m * f_g0 + rv_d["methane"]
        n_in_b = rv_d["benzene"] + rl_d["benzene"]
        xi1 = conv_x * n_in_t
        n_out = {
            "hydrogen": n_in_h - 0.5 * (1.0 + sel) * xi1,
            "methane": n_in_m + xi1,
            "benzene": n_in_b + sel * xi1,
            "toluene": (1.0 - conv_x) * n_in_t,
        }
        l_d = 0.5 * (1.0 - sel) * xi1
        l_frac, v_frac, x_map, y_map, l_flows, v_flows = solve_pcsaft_flash(
            saft_model, temp_f, p_f, n_out, x_guess, y_guess
        )
        x_guess, y_guess = x_map, y_map
        rv_new = {s: (1.0 - phi_p) * v_flows[s] for s in SPECIES_4}
        rl_new = {"benzene": (1.0 - eta_b) * l_flows["benzene"], "toluene": eta_t * l_flows["toluene"]}
        g_cur = pack(rv_new, rl_new)
        err = max(abs(g_cur[i] - x_cur[i]) for i in range(len(keys)))
        if err < 1e-8:
            x_cur = g_cur
            break
        if x_prev is None:
            x_next = g_cur
        else:
            x_next = []
            for i in range(len(keys)):
                dx = x_cur[i] - x_prev[i]
                dg = g_cur[i] - g_prev[i]
                if abs(dx) > 1e-12:
                    slope = dg / dx
                    q_w = max(-2.0, min(0.5, slope / (slope - 1.0) if abs(slope - 1.0) > 1e-9 else 0.0))
                else:
                    q_w = 0.0
                cand = (1.0 - q_w) * g_cur[i] + q_w * x_cur[i]
                x_next.append(max(1e-6, cand))
        x_prev, g_prev, x_cur = x_cur, g_cur, x_next

    if err >= 1e-6:
        raise RuntimeError(f"PC-SAFT closed-loop recycle did not converge at T_F={temp_f:.2f} K (err={err:.3e})")

    # Recompute exact final duties and economics at closed state
    rv_d, rl_d = unpack(x_cur)
    n_in_t = f_t0 + rv_d["toluene"] + rl_d["toluene"]
    n_in_h = r_h2 * n_in_t
    f_g0 = (n_in_h - rv_d["hydrogen"]) / z_h
    n_in_m = z_m * f_g0 + rv_d["methane"]
    n_in_b = rv_d["benzene"] + rl_d["benzene"]
    xi1 = conv_x * n_in_t
    n_in = {"hydrogen": n_in_h, "methane": n_in_m, "benzene": n_in_b, "toluene": n_in_t}
    n_out = {
        "hydrogen": n_in_h - 0.5 * (1.0 + sel) * xi1,
        "methane": n_in_m + xi1,
        "benzene": n_in_b + sel * xi1,
        "toluene": (1.0 - conv_x) * n_in_t,
    }
    l_d = 0.5 * (1.0 - sel) * xi1
    l_frac, v_frac, x_map, y_map, l_flows, v_flows = solve_pcsaft_flash(
        saft_model, temp_f, p_f, n_out, x_guess, y_guess
    )
    purge = {s: phi_p * v_flows[s] for s in SPECIES_4}
    d_b = eta_b * l_flows["benzene"]
    l_arom = l_flows["benzene"] + l_flows["toluene"]

    h_tr = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_r) for s in SPECIES_4}
    h_hx = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_hx) for s in SPECIES_4}
    h_tf = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, temp_f) for s in SPECIES_4}

    q_heat = (sum(n_in[s] * (h_tr[s] - h_tf[s]) for s in SPECIES_4) + (f_t0 + rl_d["benzene"] + rl_d["toluene"]) * dh_vap) / 1000.0
    q_fehe = fehe_frac * sum(n_out[s] * (h_tr[s] - h_hx[s]) for s in SPECIES_4) / 1000.0
    q_furn = q_heat - q_fehe

    dt_ref = tau * math.log1p(math.exp((t_cw_lim - temp_f) / tau))
    t_split = temp_f + dt_ref
    h_ts = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_split) for s in SPECIES_4}
    q_cool = (sum(n_out[s] * (h_tr[s] - h_tf[s]) for s in SPECIES_4) + l_arom * dh_vap) / 1000.0 - q_fehe
    q_ref = (
        sum(n_out[s] * (h_ts[s] - h_tf[s]) for s in SPECIES_4)
        + l_arom * cond_frac * (dt_ref / (dt_ref + cond_half)) * dh_vap
    ) / 1000.0
    q_cw = q_cool - q_ref

    t_evap = temp_f - evap_app
    dt_lift = lift_tau * math.log1p(math.exp((sink_k - t_evap) / lift_tau)) + min_lift
    w_ref = q_ref * (dt_lift / (eta_carnot * t_evap))
    r_v_tot = sum(rv_d.values())
    w_comp = (
        (r_v_tot * r_gas * temp_f / 1e6)
        * (gamma / (gamma - 1.0))
        * (p_ratio ** ((gamma - 1.0) / gamma) - 1.0)
        / eta_comp
    )
    q_reb = l_arom * q_reb_spec / 1000.0
    v_rx = v_factor * sum(n_in.values()) * (-math.log(1.0 - conv_x))

    econ = case["economics"]
    lhv = case["lower_heating_values_kJ_per_mol"]
    cap_cfg = econ["annualized_capital_MUSD_per_yr"]
    exp_c = cap_cfg["exponent"]
    q_eps = cap_cfg["chiller_var_eps_GJ_h"]

    # Dissolved H2 and CH4 flash off in a downstream stabilizer and receive fuel credit
    fuel_gj_h = (
        (purge["hydrogen"] + l_flows["hydrogen"]) * lhv["hydrogen"]
        + (purge["methane"] + l_flows["methane"]) * lhv["methane"]
        + purge["benzene"] * lhv["benzene"]
        + purge["toluene"] * lhv["toluene"]
        + l_d * lhv["diphenyl"]
    ) / 1000.0
    rev = (d_b * econ["benzene_price_usd_per_kmol"] + fuel_gj_h * econ["fuel_credit_usd_per_GJ"]) * hours / 1e6
    opex = (
        f_t0 * econ["toluene_price_usd_per_kmol"]
        + f_g0 * econ["makeup_gas_price_usd_per_kmol"]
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
    return {
        "profit_MUSD_per_yr": rev - opex - capex,
        "benzene_product_kmol_h": d_b,
        "benzene_vapor_kmol_h": v_flows["benzene"],
        "benzene_purge_kmol_h": purge["benzene"],
        "toluene_vapor_kmol_h": v_flows["toluene"],
        "fresh_makeup_gas_kmol_h": f_g0,
        "dissolved_h2_kmol_h": l_flows["hydrogen"],
        "dissolved_ch4_kmol_h": l_flows["methane"],
        "dissolved_light_gas_kmol_h": l_flows["hydrogen"] + l_flows["methane"],
        "dissolved_h2_mol_pct": 100.0 * x_map["hydrogen"],
        "dissolved_ch4_mol_pct": 100.0 * x_map["methane"],
        "dissolved_light_gas_mol_pct": 100.0 * (x_map["hydrogen"] + x_map["methane"]),
        "vapor_benzene_mol_pct": 100.0 * y_map["benzene"],
        "vapor_toluene_mol_pct": 100.0 * y_map["toluene"],
        "recycle_closure_err_kmol_h": err,
        "recycle_iterations": iters,
    }


def run(output_dir: Path) -> dict:
    inputs_dir = ANALYSIS_DIR / "inputs"
    results_dir = output_dir / "results"
    results_dir.mkdir(parents=True, exist_ok=True)

    case, nasa = load_inputs(inputs_dir)
    ipopt_exe = find_ipopt()

    # 1. Local NLP solve from warm cooling-water initial guess
    local_res = solve_pyomo_nlp(case, nasa, case["initial_guesses"]["warm_cooling_water_start"], ipopt_exe)
    local_kkt = verify_kkt_second_order(
        case,
        nasa,
        local_res["decisions"]["conversion_X"],
        local_res["decisions"]["purge_fraction_phi_p"],
        local_res["decisions"]["flash_temperature_T_F_K"],
    )

    # 2. Certified global bound via Mean-Value Interval AD sBB over the full 3D box
    bound_initial = certify_global_bound(case, nasa)

    # 3. Global NLP solve seeded from surviving sBB box center (and cross-checked from cold start)
    global_res = solve_pyomo_nlp(case, nasa, bound_initial["best_sbb_box_center"], ipopt_exe)
    cold_check = solve_pyomo_nlp(case, nasa, case["initial_guesses"]["cold_chilled_start"], ipopt_exe)
    if abs(global_res["pyomo_profit_MUSD_per_yr"] - cold_check["pyomo_profit_MUSD_per_yr"]) > 1e-6:
        raise RuntimeError("sBB-seeded global NLP solve disagreed with cold-start solve")

    global_kkt = verify_kkt_second_order(
        case,
        nasa,
        global_res["decisions"]["conversion_X"],
        global_res["decisions"]["purge_fraction_phi_p"],
        global_res["decisions"]["flash_temperature_T_F_K"],
    )

    # Re-certify exact gap against the Ipopt global incumbent
    bound_cert = certify_global_bound(case, nasa, incumbent_profit=global_res["pyomo_profit_MUSD_per_yr"])
    bound_cert["best_sbb_feasible_point"] = bound_initial["best_sbb_feasible_point"]
    bound_cert["incumbent_profit_MUSD_per_yr"] = global_res["pyomo_profit_MUSD_per_yr"]
    bound_cert["local_cw_profit_MUSD_per_yr"] = local_res["pyomo_profit_MUSD_per_yr"]
    bound_cert["bound_exceeds_local_optimum_MUSD_per_yr"] = (
        bound_cert["certified_global_upper_bound_MUSD_per_yr"] - local_res["pyomo_profit_MUSD_per_yr"]
    )
    bound_cert["global_minus_local_MUSD_per_yr"] = (
        global_res["pyomo_profit_MUSD_per_yr"] - local_res["pyomo_profit_MUSD_per_yr"]
    )

    # Write stream tables for both optima
    write_stream_csv(results_dir / "streams_local_cw.csv", local_res["state"])
    write_stream_csv(results_dir / "streams_global_chilled.csv", global_res["state"])

    # 4. PC-SAFT vs Ideal VLE comparison (closed-loop + single-pass) at both optima and across T_F sweep
    saft_model, epcsaft_ver = load_epcsaft_model(inputs_dir)
    vle_rows = []
    for label, res in (("local_cw", local_res), ("global_chilled", global_res)):
        dec = res["decisions"]
        st = res["state"]
        # Single-pass PC-SAFT flash at identical ideal reactor effluent feed
        rx_out_4 = {s: st["streams_kmol_h"]["reactor_effluent"][s] for s in SPECIES_4}
        _, _, x_sp, y_sp, l_sp, v_sp = solve_pcsaft_flash(
            saft_model, dec["flash_temperature_T_F_K"], case["flash"]["pressure_bar"], rx_out_4
        )
        # Closed-loop PC-SAFT recycle at identical (X, phi_p, T_F)
        cl = solve_pcsaft_closed_loop(
            case, nasa, saft_model, dec["conversion_X"], dec["purge_fraction_phi_p"], dec["flash_temperature_T_F_K"]
        )
        id_vb = st["streams_kmol_h"]["flash_vapor"]["benzene"]
        id_pb = st["streams_kmol_h"]["gas_purge"]["benzene"]
        id_prof = st["economics_MUSD_per_yr"]["profit"]
        vle_rows.append(
            {
                "operating_point": label,
                "conversion_X": f"{dec['conversion_X']:.6f}",
                "purge_fraction_phi_p": f"{dec['purge_fraction_phi_p']:.6f}",
                "flash_temperature_K": f"{dec['flash_temperature_T_F_K']:.4f}",
                "flash_pressure_bar": f"{case['flash']['pressure_bar']:.2f}",
                "ideal_profit_MUSD_per_yr": f"{id_prof:.6f}",
                "pcsaft_closed_loop_profit_MUSD_per_yr": f"{cl['profit_MUSD_per_yr']:.6f}",
                "profit_shift_MUSD_per_yr": f"{cl['profit_MUSD_per_yr'] - id_prof:.6f}",
                "ideal_vapor_benzene_kmol_h": f"{id_vb:.6f}",
                "pcsaft_single_pass_vapor_benzene_kmol_h": f"{v_sp['benzene']:.6f}",
                "pcsaft_closed_loop_vapor_benzene_kmol_h": f"{cl['benzene_vapor_kmol_h']:.6f}",
                "single_pass_vapor_benzene_increase_pct": f"{100.0 * (v_sp['benzene'] / id_vb - 1.0):.4f}",
                "ideal_purge_benzene_kmol_h": f"{id_pb:.6f}",
                "pcsaft_closed_loop_purge_benzene_kmol_h": f"{cl['benzene_purge_kmol_h']:.6f}",
                "ideal_dissolved_light_gas_mol_pct": "0.0000",
                "pcsaft_closed_loop_dissolved_h2_mol_pct": f"{cl['dissolved_h2_mol_pct']:.4f}",
                "pcsaft_closed_loop_dissolved_ch4_mol_pct": f"{cl['dissolved_ch4_mol_pct']:.4f}",
                "pcsaft_closed_loop_dissolved_light_gas_mol_pct": f"{cl['dissolved_light_gas_mol_pct']:.4f}",
                "pcsaft_closed_loop_dissolved_light_gas_kmol_h": f"{cl['dissolved_light_gas_kmol_h']:.6f}",
                "pcsaft_closed_loop_benzene_product_kmol_h": f"{cl['benzene_product_kmol_h']:.6f}",
                "pcsaft_recycle_closure_err_kmol_h": f"{cl['recycle_closure_err_kmol_h']:.3e}",
            }
        )
    write_csv(results_dir / "vle_comparison.csv", vle_rows)

    # 5. Reduced profit profile across flash temperature T_F (re-optimizing X and phi_p at each T_F)
    tf_grid = [
        309.0, 311.0, 313.0, 315.0, 318.0, 321.0, 324.0, 327.0, 329.0,
        331.0, 332.5, 333.5, 334.5, 335.5,
        round(local_res["decisions"]["flash_temperature_T_F_K"], 4),
        338.0, 340.0, 342.0, 345.0, 348.0, 351.0, 354.0,
    ]
    tf_grid = sorted(set(tf_grid))
    sweep_rows = []
    for tf in tf_grid:
        seed_dec = {"conversion_X": 0.67, "purge_fraction_phi_p": 0.062, "flash_temperature_T_F_K": tf}
        s_res = solve_pyomo_nlp(case, nasa, seed_dec, ipopt_exe, fix_tf=tf)
        d = s_res["decisions"]
        st = s_res["state"]
        cl = solve_pcsaft_closed_loop(case, nasa, saft_model, d["conversion_X"], d["purge_fraction_phi_p"], tf)
        sweep_rows.append(
            {
                "flash_temperature_K": f"{tf:.4f}",
                "opt_conversion_X": f"{d['conversion_X']:.6f}",
                "opt_purge_fraction_phi_p": f"{d['purge_fraction_phi_p']:.6f}",
                "ideal_profit_MUSD_per_yr": f"{s_res['pyomo_profit_MUSD_per_yr']:.6f}",
                "pcsaft_profit_MUSD_per_yr": f"{cl['profit_MUSD_per_yr']:.6f}",
                "ideal_purge_benzene_kmol_h": f"{st['streams_kmol_h']['gas_purge']['benzene']:.6f}",
                "pcsaft_purge_benzene_kmol_h": f"{cl['benzene_purge_kmol_h']:.6f}",
                "pcsaft_dissolved_light_gas_mol_pct": f"{cl['dissolved_light_gas_mol_pct']:.4f}",
                "chiller_duty_GJ_h": f"{st['duties_GJ_h']['Q_refrigeration']:.6f}",
                "chiller_capex_MUSD_per_yr": f"{st['economics_MUSD_per_yr']['capex_refrigeration']:.6f}",
            }
        )
    write_csv(results_dir / "flash_profile_sweep.csv", sweep_rows)

    summary = {
        "study_id": case["study_id"],
        "versions": {"pyomo": pyomo.__version__, "epcsaft": epcsaft_ver},
        "local_cw_optimum": {
            "initial_guess": case["initial_guesses"]["warm_cooling_water_start"],
            "termination_condition": local_res["termination_condition"],
            "max_constraint_residual": local_res["max_constraint_residual"],
            "decisions": local_res["decisions"],
            "selectivity": local_res["state"]["selectivity"],
            "fresh_makeup_gas_kmol_h": local_res["state"]["fresh_makeup_gas_kmol_h"],
            "benzene_product_kmol_h": local_res["state"]["streams_kmol_h"]["benzene_product"]["benzene"],
            "benzene_purge_kmol_h": local_res["state"]["streams_kmol_h"]["gas_purge"]["benzene"],
            "duties_GJ_h": local_res["state"]["duties_GJ_h"],
            "economics_MUSD_per_yr": local_res["state"]["economics_MUSD_per_yr"],
            "kkt_verification": local_kkt,
        },
        "global_chilled_optimum": {
            "initial_guess": bound_initial["best_sbb_box_center"],
            "termination_condition": global_res["termination_condition"],
            "max_constraint_residual": global_res["max_constraint_residual"],
            "decisions": global_res["decisions"],
            "selectivity": global_res["state"]["selectivity"],
            "fresh_makeup_gas_kmol_h": global_res["state"]["fresh_makeup_gas_kmol_h"],
            "benzene_product_kmol_h": global_res["state"]["streams_kmol_h"]["benzene_product"]["benzene"],
            "benzene_purge_kmol_h": global_res["state"]["streams_kmol_h"]["gas_purge"]["benzene"],
            "duties_GJ_h": global_res["state"]["duties_GJ_h"],
            "economics_MUSD_per_yr": global_res["state"]["economics_MUSD_per_yr"],
            "kkt_verification": global_kkt,
        },
        "bound_certification": bound_cert,
        "vle_comparison_headline": {
            row["operating_point"]: {
                "ideal_profit_MUSD_per_yr": float(row["ideal_profit_MUSD_per_yr"]),
                "pcsaft_closed_loop_profit_MUSD_per_yr": float(row["pcsaft_closed_loop_profit_MUSD_per_yr"]),
                "profit_shift_MUSD_per_yr": float(row["profit_shift_MUSD_per_yr"]),
                "single_pass_vapor_benzene_increase_pct": float(row["single_pass_vapor_benzene_increase_pct"]),
                "dissolved_light_gas_mol_pct": float(row["pcsaft_closed_loop_dissolved_light_gas_mol_pct"]),
            }
            for row in vle_rows
        },
    }

    (results_dir / "bound_certification.json").write_text(json.dumps(bound_cert, indent=2) + "\n", encoding="utf-8")
    (results_dir / "optimization_summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    return summary


if __name__ == "__main__":
    out = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ANALYSIS_DIR
    result = run(out)
    loc_p = result["local_cw_optimum"]["economics_MUSD_per_yr"]["profit"]
    glb_p = result["global_chilled_optimum"]["economics_MUSD_per_yr"]["profit"]
    ub = result["bound_certification"]["certified_global_upper_bound_MUSD_per_yr"]
    print(f"Local CW optimum:    {loc_p:.6f} M$/yr")
    print(f"Global chilled opt:  {glb_p:.6f} M$/yr (gain +{glb_p - loc_p:.6f} M$/yr)")
    print(f"Certified global UB: {ub:.6f} M$/yr (gap {ub - glb_p:.6f} M$/yr, {100.0*(ub-glb_p)/glb_p:.4f}%)")
