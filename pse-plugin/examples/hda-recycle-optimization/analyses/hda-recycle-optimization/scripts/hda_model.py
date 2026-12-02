"""Shared HDA flowsheet physics, Pyomo NLP builder, and interval-AD global bounder.

All algebraic, thermodynamic, KKT, and interval-arithmetic routines use only the
Python standard library. Pyomo is imported lazily inside ``build_pyomo_model`` so
offline verification runs without optional optimization packages.
"""

from __future__ import annotations

import heapq
import json
import math
from pathlib import Path
import time

SPECIES_4 = ("hydrogen", "methane", "benzene", "toluene")
SPECIES_5 = ("hydrogen", "methane", "benzene", "toluene", "diphenyl")


def load_inputs(inputs_dir: Path) -> tuple[dict, dict]:
    case = json.loads((inputs_dir / "case.json").read_text(encoding="utf-8"))
    nasa = json.loads((inputs_dir / "nasa9_hda_species.json").read_text(encoding="utf-8"))
    return case, nasa


def nasa_lookup(nasa: dict) -> tuple[float, dict[str, list[float]], dict[str, float]]:
    """Return (R_J_per_mol_K, low-T interval coefficients, molar masses g/mol)."""
    r_gas = float(nasa["gas_constant_J_per_mol_K"])
    coeffs: dict[str, list[float]] = {}
    molar_mass: dict[str, float] = {}
    for entry in nasa["species"]:
        sid = entry["species_id"]
        coeffs[sid] = [float(v) for v in entry["intervals"][0]["coefficients"]]
        molar_mass[sid] = float(entry["molar_mass_g_per_mol"])
    molar_mass["diphenyl"] = 2.0 * molar_mass["benzene"] - molar_mass["hydrogen"]
    return r_gas, coeffs, molar_mass


def h_ig_kJ_per_mol(coeffs: list[float], r_gas: float, temp_k: float) -> float:
    a1, a2, a3, a4, a5, a6, a7, b1, _ = coeffs
    h_rt = (
        -a1 * temp_k ** (-2)
        + a2 * math.log(temp_k) / temp_k
        + a3
        + a4 * temp_k / 2.0
        + a5 * temp_k**2 / 3.0
        + a6 * temp_k**3 / 4.0
        + a7 * temp_k**4 / 5.0
        + b1 / temp_k
    )
    return h_rt * r_gas * temp_k / 1000.0


def cp_ig_kJ_per_mol_K(coeffs: list[float], r_gas: float, temp_k: float) -> float:
    a1, a2, a3, a4, a5, a6, a7, _, _ = coeffs
    cp_r = (
        a1 * temp_k ** (-2)
        + a2 * temp_k ** (-1)
        + a3
        + a4 * temp_k
        + a5 * temp_k**2
        + a6 * temp_k**3
        + a7 * temp_k**4
    )
    return cp_r * r_gas / 1000.0


def psat_bar(case: dict, species: str, temp_k: float) -> float:
    ant = case["antoine_willingham_1945"]
    sp = ant[species]
    t_c = temp_k - ant["K_to_degC_offset"]
    lo, hi = sp["temperature_range_degC"]
    if not (lo <= t_c <= hi):
        raise ValueError(f"{species}: {t_c:.3f} degC outside Willingham range [{lo}, {hi}]")
    mmhg = 10.0 ** (sp["A"] - sp["B"] / (t_c + sp["C"]))
    return mmhg * ant["mmHg_to_bar"]


def selectivity_douglas(case: dict, conv_x: float) -> float:
    s_cfg = case["reactor"]["selectivity_douglas_1988"]
    return 1.0 - s_cfg["coefficient"] / ((1.0 - conv_x) ** s_cfg["exponent"])


def evaluate_steady_state(case: dict, nasa: dict, conv_x: float, phi_p: float, temp_f: float) -> dict:
    """Solve the exact steady-state ideal-VLE HDA flowsheet for given (X, phi_p, T_F)."""
    r_gas, coeffs, molar_mass = nasa_lookup(nasa)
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
    k_b = psat_bar(case, "benzene", temp_f) / p_f
    k_t = psat_bar(case, "toluene", temp_f) / p_f

    vh_pt = r_h2 - 0.5 * (1.0 + sel) * conv_x
    fg_pt = (r_h2 - (1.0 - phi_p) * vh_pt) / z_h
    vm_pt = (z_m * fg_pt + conv_x) / phi_p
    vlight_pt = vh_pt + vm_pt
    ld_pt = 0.5 * (1.0 - sel) * conv_x

    def g_res(u_val: float) -> float:
        lb = (sel * conv_x) / (eta_b + phi_p * k_b * u_val)
        lt = (1.0 - conv_x) / (1.0 + k_t * u_val)
        return u_val * (lb * (1.0 - k_b) + lt * (1.0 - k_t) + ld_pt) - vlight_pt

    lo, hi = 0.0, 10.0
    while g_res(hi) < 0.0:
        hi *= 2.0
    for _ in range(90):
        mid = 0.5 * (lo + hi)
        if g_res(mid) < 0.0:
            lo = mid
        else:
            hi = mid
    u_ratio = 0.5 * (lo + hi)

    lb_pt = (sel * conv_x) / (eta_b + phi_p * k_b * u_ratio)
    lt_pt = (1.0 - conv_x) / (1.0 + k_t * u_ratio)
    vb_pt = u_ratio * k_b * lb_pt
    vt_pt = u_ratio * k_t * lt_pt
    n_in_t = f_t0 / (conv_x + phi_p * vt_pt + (1.0 - eta_t) * lt_pt)

    f_g0 = fg_pt * n_in_t
    v_flow = {
        "hydrogen": vh_pt * n_in_t,
        "methane": vm_pt * n_in_t,
        "benzene": vb_pt * n_in_t,
        "toluene": vt_pt * n_in_t,
        "diphenyl": 0.0,
    }
    l_flow = {
        "hydrogen": 0.0,
        "methane": 0.0,
        "benzene": lb_pt * n_in_t,
        "toluene": lt_pt * n_in_t,
        "diphenyl": ld_pt * n_in_t,
    }
    purge = {s: phi_p * v_flow[s] for s in SPECIES_5}
    r_vap = {s: (1.0 - phi_p) * v_flow[s] for s in SPECIES_5}
    dist_prod = {
        "hydrogen": 0.0,
        "methane": 0.0,
        "benzene": eta_b * l_flow["benzene"],
        "toluene": (1.0 - eta_t) * l_flow["toluene"],
        "diphenyl": 0.0,
    }
    r_liq = {
        "hydrogen": 0.0,
        "methane": 0.0,
        "benzene": (1.0 - eta_b) * l_flow["benzene"],
        "toluene": eta_t * l_flow["toluene"],
        "diphenyl": 0.0,
    }
    bottoms = {
        "hydrogen": 0.0,
        "methane": 0.0,
        "benzene": 0.0,
        "toluene": 0.0,
        "diphenyl": l_flow["diphenyl"],
    }
    fresh_tol = {s: (f_t0 if s == "toluene" else 0.0) for s in SPECIES_5}
    fresh_gas = {
        "hydrogen": z_h * f_g0,
        "methane": z_m * f_g0,
        "benzene": 0.0,
        "toluene": 0.0,
        "diphenyl": 0.0,
    }
    rx_in = {s: fresh_tol[s] + fresh_gas[s] + r_vap[s] + r_liq[s] for s in SPECIES_5}
    rx_out = {s: v_flow[s] + l_flow[s] for s in SPECIES_5}

    h_tr = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_r) for s in SPECIES_4}
    h_hx = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_hx) for s in SPECIES_4}
    h_tf = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, temp_f) for s in SPECIES_4}

    q_heat = (
        sum(rx_in[s] * (h_tr[s] - h_tf[s]) for s in SPECIES_4)
        + (f_t0 + r_liq["benzene"] + r_liq["toluene"]) * dh_vap
    ) / 1000.0
    q_fehe = fehe_frac * sum(rx_out[s] * (h_tr[s] - h_hx[s]) for s in SPECIES_4) / 1000.0
    q_furn = q_heat - q_fehe

    dt_ref = tau * math.log1p(math.exp((t_cw_lim - temp_f) / tau))
    t_split = temp_f + dt_ref
    h_ts = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_split) for s in SPECIES_4}

    l_arom = l_flow["benzene"] + l_flow["toluene"]
    q_cool = (
        sum(rx_out[s] * (h_tr[s] - h_tf[s]) for s in SPECIES_4) + l_arom * dh_vap
    ) / 1000.0 - q_fehe
    q_ref = (
        sum(rx_out[s] * (h_ts[s] - h_tf[s]) for s in SPECIES_4)
        + l_arom * cond_frac * (dt_ref / (dt_ref + cond_half)) * dh_vap
    ) / 1000.0
    q_cw = q_cool - q_ref

    t_evap = temp_f - evap_app
    dt_lift = lift_tau * math.log1p(math.exp((sink_k - t_evap) / lift_tau)) + min_lift
    w_ref = q_ref * (dt_lift / (eta_carnot * t_evap))

    r_v_tot = sum(r_vap[s] for s in SPECIES_4)
    w_comp = (
        (r_v_tot * r_gas * temp_f / 1e6)
        * (gamma / (gamma - 1.0))
        * (p_ratio ** ((gamma - 1.0) / gamma) - 1.0)
        / eta_comp
    )
    q_reb = l_arom * q_reb_spec / 1000.0
    v_rx = v_factor * sum(rx_in[s] for s in SPECIES_4) * (-math.log(1.0 - conv_x))

    econ = case["economics"]
    lhv = case["lower_heating_values_kJ_per_mol"]
    cap_cfg = econ["annualized_capital_MUSD_per_yr"]
    exp_c = cap_cfg["exponent"]

    rev_benz = dist_prod["benzene"] * econ["benzene_price_usd_per_kmol"] * hours / 1e6
    fuel_gj_h = (
        sum(purge[s] * lhv[s] for s in SPECIES_4) + bottoms["diphenyl"] * lhv["diphenyl"]
    ) / 1000.0
    rev_fuel = fuel_gj_h * econ["fuel_credit_usd_per_GJ"] * hours / 1e6

    cost_tol = f_t0 * econ["toluene_price_usd_per_kmol"] * hours / 1e6
    cost_gas = f_g0 * econ["makeup_gas_price_usd_per_kmol"] * hours / 1e6
    cost_furn = q_furn * econ["furnace_fuel_usd_per_GJ"] * hours / 1e6
    cost_reb = q_reb * econ["reboiler_steam_usd_per_GJ"] * hours / 1e6
    cost_cw = q_cw * econ["cooling_water_usd_per_GJ"] * hours / 1e6
    cost_elec_comp = w_comp * econ["electricity_usd_per_GJ"] * hours / 1e6
    cost_elec_ref = w_ref * econ["electricity_usd_per_GJ"] * hours / 1e6

    cap_rx = cap_cfg["reactor_coeff"] * (v_rx**exp_c)
    cap_comp = cap_cfg["compressor_coeff"] * (w_comp**exp_c)
    cap_col = cap_cfg["distillation_coeff"] * (l_arom**exp_c)
    cap_fehe = cap_cfg["fehe_coeff"] * (q_fehe**exp_c)
    q_eps = cap_cfg["chiller_var_eps_GJ_h"]
    cap_ref = (
        cap_cfg["chiller_base_MUSD_per_yr"] * (q_ref / (q_ref + cap_cfg["chiller_half_duty_GJ_h"]))
        + cap_cfg["chiller_var_coeff"] * ((q_ref + q_eps) ** exp_c - q_eps**exp_c)
    )

    revenue_total = rev_benz + rev_fuel
    opex_total = (
        cost_tol + cost_gas + cost_furn + cost_reb + cost_cw + cost_elec_comp + cost_elec_ref
    )
    capex_total = cap_rx + cap_comp + cap_col + cap_fehe + cap_ref
    profit = revenue_total - opex_total - capex_total

    streams = {
        "fresh_toluene": fresh_tol,
        "fresh_makeup_gas": fresh_gas,
        "vapor_recycle": r_vap,
        "liquid_recycle": r_liq,
        "reactor_inlet": rx_in,
        "reactor_effluent": rx_out,
        "flash_vapor": v_flow,
        "flash_liquid": l_flow,
        "gas_purge": purge,
        "benzene_product": dist_prod,
        "heavy_bottoms": bottoms,
    }
    return {
        "decisions": {"conversion_X": conv_x, "purge_fraction_phi_p": phi_p, "flash_temperature_T_F_K": temp_f},
        "selectivity": sel,
        "u_flash_V_over_L": u_ratio,
        "K_benzene": k_b,
        "K_toluene": k_t,
        "fresh_makeup_gas_kmol_h": f_g0,
        "reactor_volume_m3": v_rx,
        "duties_GJ_h": {
            "Q_heat_total": q_heat,
            "Q_fehe": q_fehe,
            "Q_furnace": q_furn,
            "Q_cool_total": q_cool,
            "Q_cooling_water": q_cw,
            "Q_refrigeration": q_ref,
            "W_refrigeration": w_ref,
            "W_compressor": w_comp,
            "Q_reboiler": q_reb,
            "fuel_purge_and_bottoms": fuel_gj_h,
        },
        "economics_MUSD_per_yr": {
            "profit": profit,
            "revenue_benzene": rev_benz,
            "revenue_fuel_credit": rev_fuel,
            "revenue_total": revenue_total,
            "cost_toluene": cost_tol,
            "cost_makeup_gas": cost_gas,
            "cost_furnace": cost_furn,
            "cost_reboiler": cost_reb,
            "cost_cooling_water": cost_cw,
            "cost_elec_compressor": cost_elec_comp,
            "cost_elec_refrigeration": cost_elec_ref,
            "opex_total": opex_total,
            "capex_reactor": cap_rx,
            "capex_compressor": cap_comp,
            "capex_distillation": cap_col,
            "capex_fehe": cap_fehe,
            "capex_refrigeration": cap_ref,
            "capex_total": capex_total,
        },
        "streams_kmol_h": streams,
        "molar_mass_g_per_mol": molar_mass,
    }


def _sym_eigenvalues(mat: list[list[float]]) -> list[float]:
    """Exact eigenvalues of a 2x2 or 3x3 real symmetric matrix (stdlib only)."""
    n = len(mat)
    if n == 2:
        a, b, d = mat[0][0], mat[0][1], mat[1][1]
        tr = a + d
        disc = math.sqrt(max(0.0, (a - d) ** 2 + 4.0 * b * b))
        return sorted([0.5 * (tr - disc), 0.5 * (tr + disc)])
    if n == 3:
        # Trigonometric formula for 3x3 symmetric eigenvalues (Smith 1961)
        p1 = mat[0][1] ** 2 + mat[0][2] ** 2 + mat[1][2] ** 2
        if p1 == 0.0:
            return sorted([mat[0][0], mat[1][1], mat[2][2]])
        q = (mat[0][0] + mat[1][1] + mat[2][2]) / 3.0
        p2 = (mat[0][0] - q) ** 2 + (mat[1][1] - q) ** 2 + (mat[2][2] - q) ** 2 + 2.0 * p1
        p = math.sqrt(p2 / 6.0)
        b = [[(mat[i][j] - (q if i == j else 0.0)) / p for j in range(3)] for i in range(3)]
        det_b = (
            b[0][0] * (b[1][1] * b[2][2] - b[1][2] * b[2][1])
            - b[0][1] * (b[1][0] * b[2][2] - b[1][2] * b[2][0])
            + b[0][2] * (b[1][0] * b[2][1] - b[1][1] * b[2][0])
        )
        r = max(-1.0, min(1.0, 0.5 * det_b))
        phi = math.acos(r) / 3.0
        e1 = q + 2.0 * p * math.cos(phi)
        e3 = q + 2.0 * p * math.cos(phi + 2.0 * math.pi / 3.0)
        e2 = 3.0 * q - e1 - e3
        return sorted([e1, e2, e3])
    raise ValueError(f"Unsupported matrix size {n}")


def verify_kkt_second_order(case: dict, nasa: dict, conv_x: float, phi_p: float, temp_f: float) -> dict:
    """Verify first-order KKT stationarity and second-order strict negative curvature."""
    bounds = case["decision_bounds"]
    t_lo, t_hi = bounds["flash_temperature_T_F_K"]
    u = [conv_x, phi_p, temp_f]
    steps = [1e-5, 1e-5, 1e-3]

    def f_val(vec: list[float]) -> float:
        return evaluate_steady_state(case, nasa, vec[0], vec[1], vec[2])["economics_MUSD_per_yr"]["profit"]

    f0 = f_val(u)
    t_at_lo = temp_f <= t_lo + 1e-5
    t_at_hi = temp_f >= t_hi - 1e-5
    grad = [0.0, 0.0, 0.0]
    for i in range(3):
        up = list(u)
        um = list(u)
        if i == 2 and t_at_lo:
            up[i] += steps[i]
            grad[i] = (f_val(up) - f0) / steps[i]
        elif i == 2 and t_at_hi:
            um[i] -= steps[i]
            grad[i] = (f0 - f_val(um)) / steps[i]
        else:
            up[i] += steps[i]
            um[i] -= steps[i]
            grad[i] = (f_val(up) - f_val(um)) / (2.0 * steps[i])

    free_idx = [0, 1] if (t_at_lo or t_at_hi) else [0, 1, 2]
    n_free = len(free_idx)
    hess = [[0.0] * n_free for _ in range(n_free)]
    for a, i in enumerate(free_idx):
        for b, j in enumerate(free_idx):
            if i == j:
                up = list(u)
                um = list(u)
                up[i] += steps[i]
                um[i] -= steps[i]
                hess[a][b] = (f_val(up) - 2.0 * f0 + f_val(um)) / (steps[i] ** 2)
            elif b > a:
                upp, upm, ump, umm = list(u), list(u), list(u), list(u)
                upp[i] += steps[i]; upp[j] += steps[j]
                upm[i] += steps[i]; upm[j] -= steps[j]
                ump[i] -= steps[i]; ump[j] += steps[j]
                umm[i] -= steps[i]; umm[j] -= steps[j]
                val = (f_val(upp) - f_val(upm) - f_val(ump) + f_val(umm)) / (4.0 * steps[i] * steps[j])
                hess[a][b] = val
                hess[b][a] = val

    eigs = _sym_eigenvalues(hess)
    free_grad_inf = max(abs(grad[i]) for i in free_idx)
    active_bound = None
    active_ok = True
    if t_at_lo:
        active_bound = "flash_temperature_T_F_K_lower"
        active_ok = grad[2] < 0.0
    elif t_at_hi:
        active_bound = "flash_temperature_T_F_K_upper"
        active_ok = grad[2] > 0.0

    return {
        "profit_MUSD_per_yr": f0,
        "reduced_gradient": {"dJ_dX": grad[0], "dJ_dphi_p": grad[1], "dJ_dT_F": grad[2]},
        "free_gradient_max_abs": free_grad_inf,
        "active_bound": active_bound,
        "active_multiplier_strictly_valid": active_ok,
        "free_reduced_hessian_eigenvalues": eigs,
        "strict_second_order_local_max": (
            free_grad_inf < 1e-4 and active_ok and all(ev < 0.0 for ev in eigs)
        ),
    }


def build_pyomo_model(case: dict, nasa: dict, init_decisions: dict):
    """Build the full simultaneous equation-oriented HDA flowsheet NLP in Pyomo."""
    import pyomo.environ as pyo

    r_gas, coeffs, _ = nasa_lookup(nasa)
    f_t0 = case["fresh_toluene_feed_kmol_h"]
    z_h = case["makeup_gas_mole_fraction"]["hydrogen"]
    z_m = case["makeup_gas_mole_fraction"]["methane"]
    t_r = case["reactor"]["temperature_K"]
    r_h2 = case["reactor"]["h2_to_toluene_inlet_molar_ratio"]
    s_cfg = case["reactor"]["selectivity_douglas_1988"]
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

    ant = case["antoine_willingham_1945"]
    econ = case["economics"]
    lhv = case["lower_heating_values_kJ_per_mol"]
    cap_cfg = econ["annualized_capital_MUSD_per_yr"]
    exp_c = cap_cfg["exponent"]
    bounds = case["decision_bounds"]

    x0 = float(init_decisions["conversion_X"])
    phi0 = float(init_decisions["purge_fraction_phi_p"])
    tf0 = float(init_decisions["flash_temperature_T_F_K"])
    seed = evaluate_steady_state(case, nasa, x0, phi0, tf0)
    st0 = seed["streams_kmol_h"]

    def h_pyo(sp: str, t_expr):
        a1, a2, a3, a4, a5, a6, a7, b1, _ = coeffs[sp]
        h_rt = (
            -a1 * t_expr ** (-2)
            + a2 * pyo.log(t_expr) / t_expr
            + a3
            + a4 * t_expr / 2.0
            + a5 * t_expr**2 / 3.0
            + a6 * t_expr**3 / 4.0
            + a7 * t_expr**4 / 5.0
            + b1 / t_expr
        )
        return h_rt * r_gas * t_expr / 1000.0

    m = pyo.ConcreteModel(name="HDA_Recycle_Optimization")
    m.X = pyo.Var(bounds=tuple(bounds["conversion_X"]), initialize=x0)
    m.phi_p = pyo.Var(bounds=tuple(bounds["purge_fraction_phi_p"]), initialize=phi0)
    m.T_F = pyo.Var(bounds=tuple(bounds["flash_temperature_T_F_K"]), initialize=tf0)

    # Simultaneous stream flow variables (kmol/h)
    m.n_in_T = pyo.Var(bounds=(50.0, 500.0), initialize=st0["reactor_inlet"]["toluene"])
    m.F_G0 = pyo.Var(bounds=(10.0, 2500.0), initialize=seed["fresh_makeup_gas_kmol_h"])
    m.V_H = pyo.Var(bounds=(10.0, 4000.0), initialize=st0["flash_vapor"]["hydrogen"])
    m.V_M = pyo.Var(bounds=(1.0, 6000.0), initialize=st0["flash_vapor"]["methane"])
    m.V_B = pyo.Var(bounds=(1e-3, 500.0), initialize=st0["flash_vapor"]["benzene"])
    m.V_T = pyo.Var(bounds=(1e-4, 250.0), initialize=st0["flash_vapor"]["toluene"])
    m.L_B = pyo.Var(bounds=(5.0, 250.0), initialize=st0["flash_liquid"]["benzene"])
    m.L_T = pyo.Var(bounds=(1.0, 400.0), initialize=st0["flash_liquid"]["toluene"])
    m.L_D = pyo.Var(bounds=(1e-3, 60.0), initialize=st0["flash_liquid"]["diphenyl"])
    m.V_tot = pyo.Var(bounds=(20.0, 10000.0), initialize=sum(st0["flash_vapor"].values()))
    m.L_tot = pyo.Var(bounds=(10.0, 700.0), initialize=sum(st0["flash_liquid"].values()))

    sel = 1.0 - s_cfg["coefficient"] / ((1.0 - m.X) ** s_cfg["exponent"])
    t_c = m.T_F - ant["K_to_degC_offset"]
    k_b = ant["mmHg_to_bar"] * (10.0 ** (ant["benzene"]["A"] - ant["benzene"]["B"] / (t_c + ant["benzene"]["C"]))) / p_f
    k_t = ant["mmHg_to_bar"] * (10.0 ** (ant["toluene"]["A"] - ant["toluene"]["B"] / (t_c + ant["toluene"]["C"]))) / p_f

    # Bilinear gas splitter (purge & vapor recycle)
    p_h, p_m, p_b, p_t = m.phi_p * m.V_H, m.phi_p * m.V_M, m.phi_p * m.V_B, m.phi_p * m.V_T
    rv_h, rv_m, rv_b, rv_t = (1.0 - m.phi_p) * m.V_H, (1.0 - m.phi_p) * m.V_M, (1.0 - m.phi_p) * m.V_B, (1.0 - m.phi_p) * m.V_T

    # Distillation column split
    d_b = eta_b * m.L_B
    rl_b = (1.0 - eta_b) * m.L_B
    rl_t = eta_t * m.L_T

    # Mixer outlet = Reactor inlet
    n_in_h = z_h * m.F_G0 + rv_h
    n_in_m = z_m * m.F_G0 + rv_m
    n_in_b = rv_b + rl_b

    # 11 equality constraints closing 11 state variables (leaving 3 declared DOFs: X, phi_p, T_F)
    m.c_mixer_toluene = pyo.Constraint(expr=m.n_in_T == f_t0 + rv_t + rl_t)
    m.c_h2_ratio = pyo.Constraint(expr=n_in_h == r_h2 * m.n_in_T)
    m.c_rx_hydrogen = pyo.Constraint(expr=m.V_H == n_in_h - 0.5 * (1.0 + sel) * m.X * m.n_in_T)
    m.c_rx_methane = pyo.Constraint(expr=m.V_M == n_in_m + m.X * m.n_in_T)
    m.c_rx_benzene = pyo.Constraint(expr=m.V_B + m.L_B == n_in_b + sel * m.X * m.n_in_T)
    m.c_rx_toluene = pyo.Constraint(expr=m.V_T + m.L_T == (1.0 - m.X) * m.n_in_T)
    m.c_rx_diphenyl = pyo.Constraint(expr=m.L_D == 0.5 * (1.0 - sel) * m.X * m.n_in_T)
    m.c_flash_vtot = pyo.Constraint(expr=m.V_tot == m.V_H + m.V_M + m.V_B + m.V_T)
    m.c_flash_ltot = pyo.Constraint(expr=m.L_tot == m.L_B + m.L_T + m.L_D)
    m.c_vle_benzene = pyo.Constraint(expr=m.V_B * m.L_tot == k_b * m.L_B * m.V_tot)
    m.c_vle_toluene = pyo.Constraint(expr=m.V_T * m.L_tot == k_t * m.L_T * m.V_tot)

    # Energy balances from NASA-9 ideal-gas enthalpies
    n_in_map = {"hydrogen": n_in_h, "methane": n_in_m, "benzene": n_in_b, "toluene": m.n_in_T}
    n_out_map = {"hydrogen": m.V_H, "methane": m.V_M, "benzene": m.V_B + m.L_B, "toluene": m.V_T + m.L_T}
    h_tr = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_r) for s in SPECIES_4}
    h_hx = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_hx) for s in SPECIES_4}

    q_heat = (
        sum(n_in_map[s] * (h_tr[s] - h_pyo(s, m.T_F)) for s in SPECIES_4)
        + (f_t0 + rl_b + rl_t) * dh_vap
    ) / 1000.0
    q_fehe = fehe_frac * sum(n_out_map[s] * (h_tr[s] - h_hx[s]) for s in SPECIES_4) / 1000.0
    q_furn = q_heat - q_fehe

    dt_ref = tau * pyo.log(1.0 + pyo.exp((t_cw_lim - m.T_F) / tau))
    t_split = m.T_F + dt_ref
    l_arom = m.L_B + m.L_T
    q_cool = (
        sum(n_out_map[s] * (h_tr[s] - h_pyo(s, m.T_F)) for s in SPECIES_4) + l_arom * dh_vap
    ) / 1000.0 - q_fehe
    q_ref = (
        sum(n_out_map[s] * (h_pyo(s, t_split) - h_pyo(s, m.T_F)) for s in SPECIES_4)
        + l_arom * cond_frac * (dt_ref / (dt_ref + cond_half)) * dh_vap
    ) / 1000.0
    q_cw = q_cool - q_ref

    t_evap = m.T_F - evap_app
    dt_lift = lift_tau * pyo.log(1.0 + pyo.exp((sink_k - t_evap) / lift_tau)) + min_lift
    w_ref = q_ref * (dt_lift / (eta_carnot * t_evap))

    r_v_tot = rv_h + rv_m + rv_b + rv_t
    w_comp = (
        (r_v_tot * r_gas * m.T_F / 1e6)
        * (gamma / (gamma - 1.0))
        * (p_ratio ** ((gamma - 1.0) / gamma) - 1.0)
        / eta_comp
    )
    q_reb = l_arom * q_reb_spec / 1000.0
    v_rx = v_factor * (n_in_h + n_in_m + n_in_b + m.n_in_T) * (-pyo.log(1.0 - m.X))

    rev_benz = d_b * econ["benzene_price_usd_per_kmol"] * hours / 1e6
    fuel_gj_h = (
        p_h * lhv["hydrogen"]
        + p_m * lhv["methane"]
        + p_b * lhv["benzene"]
        + p_t * lhv["toluene"]
        + m.L_D * lhv["diphenyl"]
    ) / 1000.0
    rev_fuel = fuel_gj_h * econ["fuel_credit_usd_per_GJ"] * hours / 1e6
    opex = (
        f_t0 * econ["toluene_price_usd_per_kmol"]
        + m.F_G0 * econ["makeup_gas_price_usd_per_kmol"]
        + q_furn * econ["furnace_fuel_usd_per_GJ"]
        + q_reb * econ["reboiler_steam_usd_per_GJ"]
        + q_cw * econ["cooling_water_usd_per_GJ"]
        + (w_comp + w_ref) * econ["electricity_usd_per_GJ"]
    ) * hours / 1e6
    q_eps = cap_cfg["chiller_var_eps_GJ_h"]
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
    m.profit = pyo.Objective(expr=rev_benz + rev_fuel - opex - capex, sense=pyo.maximize)
    return m


# ---------------------------------------------------------------------------
# Outward-rounded Mean-Value Interval AD + Spatial Branch-and-Bound (stdlib)
# ---------------------------------------------------------------------------

def _dn(x: float) -> float:
    return math.nextafter(math.nextafter(x, -math.inf), -math.inf)


def _up(x: float) -> float:
    return math.nextafter(math.nextafter(x, math.inf), math.inf)


def _iv_add(a, b):
    return (_dn(a[0] + b[0]), _up(a[1] + b[1]))


def _iv_sub(a, b):
    return (_dn(a[0] - b[1]), _up(a[1] - b[0]))


def _iv_mul(a, b):
    p1, p2, p3, p4 = a[0] * b[0], a[0] * b[1], a[1] * b[0], a[1] * b[1]
    return (_dn(min(p1, p2, p3, p4)), _up(max(p1, p2, p3, p4)))


def _iv_scale(a, c: float):
    return (_dn(a[0] * c), _up(a[1] * c)) if c >= 0.0 else (_dn(a[1] * c), _up(a[0] * c))


def _iv_div(a, b):
    if b[0] <= 0.0 <= b[1]:
        raise ZeroDivisionError("Interval division by zero")
    q1, q2, q3, q4 = a[0] / b[0], a[0] / b[1], a[1] / b[0], a[1] / b[1]
    return (_dn(min(q1, q2, q3, q4)), _up(max(q1, q2, q3, q4)))


def _iv_pow(a, p: float):
    return (_dn(a[0] ** p), _up(a[1] ** p)) if p >= 0.0 else (_dn(a[1] ** p), _up(a[0] ** p))


_Z = (0.0, 0.0)


def _ad_const(c: float):
    return ((c, c), _Z, _Z, _Z)


def _ad_var(iv, idx: int):
    d = [_Z, _Z, _Z]
    d[idx] = (1.0, 1.0)
    return (iv, d[0], d[1], d[2])


def _ad_add(a, b):
    return (_iv_add(a[0], b[0]), _iv_add(a[1], b[1]), _iv_add(a[2], b[2]), _iv_add(a[3], b[3]))


def _ad_sub(a, b):
    return (_iv_sub(a[0], b[0]), _iv_sub(a[1], b[1]), _iv_sub(a[2], b[2]), _iv_sub(a[3], b[3]))


def _ad_scale(a, c: float):
    return (_iv_scale(a[0], c), _iv_scale(a[1], c), _iv_scale(a[2], c), _iv_scale(a[3], c))


def _ad_mul(a, b):
    v = _iv_mul(a[0], b[0])
    d1 = _iv_add(_iv_mul(a[1], b[0]), _iv_mul(a[0], b[1]))
    d2 = _iv_add(_iv_mul(a[2], b[0]), _iv_mul(a[0], b[2]))
    d3 = _iv_add(_iv_mul(a[3], b[0]), _iv_mul(a[0], b[3]))
    return (v, d1, d2, d3)


def _ad_div(a, b):
    v = _iv_div(a[0], b[0])
    inv_b = _iv_div((1.0, 1.0), b[0])
    d1 = _iv_mul(_iv_sub(a[1], _iv_mul(v, b[1])), inv_b)
    d2 = _iv_mul(_iv_sub(a[2], _iv_mul(v, b[2])), inv_b)
    d3 = _iv_mul(_iv_sub(a[3], _iv_mul(v, b[3])), inv_b)
    return (v, d1, d2, d3)


def _ad_pow(a, p: float):
    v = _iv_pow(a[0], p)
    df = _iv_scale(_iv_pow(a[0], p - 1.0), p)
    return (v, _iv_mul(df, a[1]), _iv_mul(df, a[2]), _iv_mul(df, a[3]))


def _ad_neg_log(a):
    v = (_dn(-math.log(a[0][1])), _up(-math.log(a[0][0])))
    df = _iv_div((-1.0, -1.0), a[0])
    return (v, _iv_mul(df, a[1]), _iv_mul(df, a[2]), _iv_mul(df, a[3]))


def certify_global_bound(
    case: dict,
    nasa: dict,
    incumbent_profit: float | None = None,
    target_gap: float | None = None,
    max_splits: int | None = None,
) -> dict:
    """Compute a mathematically valid global upper bound over the declared 3D box.

    Uses outward-rounded forward-mode interval automatic differentiation,
    monotonicity of the implicit scalar flash equation g(u)=0 with the Implicit
    Function Theorem, and best-first spatial branch-and-bound with smear
    branching.
    """
    t_start = time.perf_counter()
    r_gas, coeffs, _ = nasa_lookup(nasa)
    f_t0 = case["fresh_toluene_feed_kmol_h"]
    z_h = case["makeup_gas_mole_fraction"]["hydrogen"]
    z_m = case["makeup_gas_mole_fraction"]["methane"]
    t_r = case["reactor"]["temperature_K"]
    r_h2 = case["reactor"]["h2_to_toluene_inlet_molar_ratio"]
    s_coeff = case["reactor"]["selectivity_douglas_1988"]["coefficient"]
    s_exp = case["reactor"]["selectivity_douglas_1988"]["exponent"]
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
    comp_k = (r_gas / 1e6) * (gamma / (gamma - 1.0)) * (p_ratio ** ((gamma - 1.0) / gamma) - 1.0) / eta_comp

    ant = case["antoine_willingham_1945"]
    econ = case["economics"]
    lhv = case["lower_heating_values_kJ_per_mol"]
    cap_cfg = econ["annualized_capital_MUSD_per_yr"]
    exp_c = cap_cfg["exponent"]
    c_base = cap_cfg["chiller_base_MUSD_per_yr"]
    q_half = cap_cfg["chiller_half_duty_GJ_h"]
    c_var = cap_cfg["chiller_var_coeff"]
    q_eps = cap_cfg["chiller_var_eps_GJ_h"]

    h_tr = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_r) for s in SPECIES_4}
    h_hx = {s: h_ig_kJ_per_mol(coeffs[s], r_gas, t_hx) for s in SPECIES_4}
    dh_tr_hx = {s: h_tr[s] - h_hx[s] for s in SPECIES_4}

    # Verify monotonicity preconditions on cp(T) over [T_F_min, T_F_max + 20] K
    bounds = case["decision_bounds"]
    tf_min, tf_max = bounds["flash_temperature_T_F_K"]
    for sp in SPECIES_4:
        grid = [tf_min + i * 0.5 for i in range(int((tf_max + 20.0 - tf_min) / 0.5) + 1)]
        cps = [cp_ig_kJ_per_mol_K(coeffs[sp], r_gas, t) for t in grid]
        if not all(c > 0.0 for c in cps) or not all(cps[i] <= cps[i + 1] + 1e-12 for i in range(len(cps) - 1)):
            raise RuntimeError(f"NASA-9 monotonicity precondition failed for {sp}")

    def ad_h(sp: str, t_ad):
        t_iv = t_ad[0]
        lo, hi = h_ig_kJ_per_mol(coeffs[sp], r_gas, t_iv[0]), h_ig_kJ_per_mol(coeffs[sp], r_gas, t_iv[1])
        pad = 1e-10 * (abs(lo) + abs(hi) + 1.0)
        v = (lo - pad, hi + pad)
        clo, chi = cp_ig_kJ_per_mol_K(coeffs[sp], r_gas, t_iv[0]), cp_ig_kJ_per_mol_K(coeffs[sp], r_gas, t_iv[1])
        cpad = 1e-10 * (abs(clo) + abs(chi) + 1.0)
        df = (clo - cpad, chi + cpad)
        return (v, _iv_mul(df, t_ad[1]), _iv_mul(df, t_ad[2]), _iv_mul(df, t_ad[3]))

    def ad_psat(sp: str, tf_iv):
        a_c, b_c, c_c = ant[sp]["A"], ant[sp]["B"], ant[sp]["C"]
        d_shift = c_c - ant["K_to_degC_offset"]
        conv = ant["mmHg_to_bar"]

        def _p(t_k: float) -> float:
            return conv * (10.0 ** (a_c - b_c / (t_k + d_shift)))

        def _dp(t_k: float) -> float:
            return _p(t_k) * math.log(10.0) * b_c / ((t_k + d_shift) ** 2)

        return ((_dn(_p(tf_iv[0])), _up(_p(tf_iv[1]))), _Z, _Z, (_dn(_dp(tf_iv[0])), _up(_dp(tf_iv[1]))))

    def ad_dt_ref(tf_iv):
        def _f(t_k: float) -> float:
            return tau * math.log1p(math.exp((t_cw_lim - t_k) / tau))

        def _df(t_k: float) -> float:
            return -1.0 / (1.0 + math.exp((t_k - t_cw_lim) / tau))

        return ((_dn(_f(tf_iv[1])), _up(_f(tf_iv[0]))), _Z, _Z, (_dn(_df(tf_iv[0])), _up(_df(tf_iv[1]))))

    def ad_t_split(tf_iv):
        def _f(t_k: float) -> float:
            return t_k + tau * math.log1p(math.exp((t_cw_lim - t_k) / tau))

        def _df(t_k: float) -> float:
            return 1.0 / (1.0 + math.exp((t_cw_lim - t_k) / tau))

        return ((_dn(_f(tf_iv[0])), _up(_f(tf_iv[1]))), _Z, _Z, (_dn(_df(tf_iv[0])), _up(_df(tf_iv[1]))))

    def ad_lift_ratio(tf_iv):
        te_iv = (_dn(tf_iv[0] - evap_app), _up(tf_iv[1] - evap_app))
        te_ad = (te_iv, _Z, _Z, (1.0, 1.0))
        l0 = lift_tau * math.log1p(math.exp((sink_k - te_iv[1]) / lift_tau)) + min_lift
        l1 = lift_tau * math.log1p(math.exp((sink_k - te_iv[0]) / lift_tau)) + min_lift
        dl0 = -1.0 / (1.0 + math.exp((te_iv[0] - sink_k) / lift_tau))
        dl1 = -1.0 / (1.0 + math.exp((te_iv[1] - sink_k) / lift_tau))
        lift_ad = ((_dn(l0), _up(l1)), _Z, _Z, (_dn(dl0), _up(dl1)))
        return _ad_div(lift_ad, _ad_scale(te_ad, eta_carnot))

    def ad_cap_ref(q_ad):
        q0, q1 = max(0.0, q_ad[0][0]), max(0.0, q_ad[0][1])

        def _f(q: float) -> float:
            return c_base * (q / (q + q_half)) + c_var * ((q + q_eps) ** exp_c - q_eps**exp_c)

        def _df(q: float) -> float:
            return c_base * q_half / ((q + q_half) ** 2) + c_var * exp_c * ((q + q_eps) ** (exp_c - 1.0))

        v = (_dn(_f(q0)), _up(_f(q1)))
        df = (_dn(_df(q1)), _up(_df(q0)))
        return (v, _iv_mul(df, q_ad[1]), _iv_mul(df, q_ad[2]), _iv_mul(df, q_ad[3]))

    def eval_ad(x_iv, phi_iv, tf_iv):
        x_ad = _ad_var(x_iv, 0)
        phi_ad = _ad_var(phi_iv, 1)
        tf_ad = _ad_var(tf_iv, 2)
        omx = _ad_sub(_ad_const(1.0), x_ad)
        sel = _ad_sub(_ad_const(1.0), _ad_scale(_ad_pow(omx, -s_exp), s_coeff))
        sx = _ad_mul(sel, x_ad)
        x_ratio = _ad_div(omx, x_ad)

        kb = _ad_scale(ad_psat("benzene", tf_iv), 1.0 / p_f)
        kt = _ad_scale(ad_psat("toluene", tf_iv), 1.0 / p_f)
        omkb = _ad_sub(_ad_const(1.0), kb)
        omkt = _ad_sub(_ad_const(1.0), kt)

        h2_rx = _ad_scale(_ad_mul(_ad_add(_ad_const(1.0), sel), x_ad), 0.5)
        vh = _ad_sub(_ad_const(r_h2), h2_rx)
        fg = _ad_scale(_ad_add(h2_rx, _ad_mul(phi_ad, vh)), 1.0 / z_h)
        vm = _ad_div(_ad_add(_ad_scale(fg, z_m), x_ad), phi_ad)
        vlight = _ad_add(vh, vm)
        ld = _ad_scale(_ad_mul(_ad_sub(_ad_const(1.0), sel), x_ad), 0.5)

        phikb = _ad_mul(phi_ad, kb)

        def g_bounds(u_val: float) -> tuple[float, float]:
            db_hi = _up(eta_b + phikb[0][1] * u_val)
            db_lo = _dn(eta_b + phikb[0][0] * u_val)
            dt_hi = _up(1.0 + kt[0][1] * u_val)
            dt_lo = _dn(1.0 + kt[0][0] * u_val)
            glo = _dn(
                u_val * (_dn(sx[0][0] * omkb[0][0] / db_hi) + _dn(omx[0][0] * omkt[0][0] / dt_hi) + ld[0][0])
                - vlight[0][1]
            )
            ghi = _up(
                u_val * (_up(sx[0][1] * omkb[0][1] / db_lo) + _up(omx[0][1] * omkt[0][1] / dt_lo) + ld[0][1])
                - vlight[0][0]
            )
            return glo, ghi

        hi = 10.0
        while g_bounds(hi)[0] < 0.0:
            hi *= 2.0
        a, b = 0.0, hi
        for _ in range(28):
            mid = 0.5 * (a + b)
            if g_bounds(mid)[1] <= 0.0:
                a = mid
            else:
                b = mid
        u_lo = a
        a, b = u_lo, hi
        for _ in range(28):
            mid = 0.5 * (a + b)
            if g_bounds(mid)[0] >= 0.0:
                b = mid
            else:
                a = mid
        u_iv = (u_lo, b)

        # Implicit Function Theorem derivatives for u(X, phi_p, T_F)
        u_c = (u_iv, _Z, _Z, _Z)
        denom_b = _ad_add(_ad_const(eta_b), _ad_mul(phikb, u_c))
        denom_t = _ad_add(_ad_const(1.0), _ad_mul(kt, u_c))
        g_ad = _ad_sub(
            _ad_mul(u_c, _ad_add(_ad_add(_ad_div(_ad_mul(sx, omkb), denom_b), _ad_div(_ad_mul(omx, omkt), denom_t)), ld)),
            vlight,
        )
        dg_du = _iv_add(
            _iv_add(
                _iv_scale(_iv_div(_iv_mul(sx[0], omkb[0]), _iv_pow(denom_b[0], 2.0)), eta_b),
                _iv_div(_iv_mul(omx[0], omkt[0]), _iv_pow(denom_t[0], 2.0)),
            ),
            ld[0],
        )
        inv_dgdu = _iv_div((-1.0, -1.0), dg_du)
        u_ad = (u_iv, _iv_mul(g_ad[1], inv_dgdu), _iv_mul(g_ad[2], inv_dgdu), _iv_mul(g_ad[3], inv_dgdu))

        ku_t = _ad_mul(kt, u_ad)
        tol_loss = _ad_div(_ad_add(_ad_mul(phi_ad, ku_t), _ad_const(1.0 - eta_t)), _ad_add(_ad_const(1.0), ku_t))
        xi1 = _ad_div(_ad_const(f_t0), _ad_add(_ad_const(1.0), _ad_mul(x_ratio, tol_loss)))
        n_in_t = _ad_div(xi1, x_ad)

        l_b = _ad_div(_ad_mul(sel, xi1), _ad_add(_ad_const(eta_b), _ad_mul(phikb, u_ad)))
        v_b = _ad_mul(_ad_mul(u_ad, kb), l_b)
        l_t = _ad_div(_ad_mul(x_ratio, xi1), _ad_add(_ad_const(1.0), ku_t))
        v_t = _ad_mul(ku_t, l_t)
        l_d = _ad_scale(_ad_mul(_ad_sub(_ad_const(1.0), sel), xi1), 0.5)
        l_arom = _ad_add(l_b, l_t)

        h2_cons = _ad_scale(_ad_mul(_ad_add(_ad_const(1.0), sel), xi1), 0.5)
        n_in_h = _ad_scale(n_in_t, r_h2)
        v_h = _ad_sub(n_in_h, h2_cons)
        f_g0 = _ad_scale(_ad_add(h2_cons, _ad_mul(phi_ad, v_h)), 1.0 / z_h)
        p_m = _ad_add(_ad_scale(f_g0, z_m), xi1)
        v_m = _ad_div(p_m, phi_ad)
        p_h = _ad_mul(phi_ad, v_h)
        p_b = _ad_mul(phi_ad, v_b)
        p_t = _ad_mul(phi_ad, v_t)

        omphi = _ad_sub(_ad_const(1.0), phi_ad)
        rv_h = _ad_mul(omphi, v_h)
        rv_m = _ad_mul(omphi, v_m)
        rv_b = _ad_mul(omphi, v_b)
        rv_t = _ad_mul(omphi, v_t)
        d_b = _ad_scale(l_b, eta_b)
        rl_b = _ad_scale(l_b, 1.0 - eta_b)
        rl_t = _ad_scale(l_t, eta_t)
        n_in_m = _ad_add(_ad_scale(f_g0, z_m), rv_m)
        n_in_b = _ad_add(rv_b, rl_b)
        n_out_b = _ad_add(v_b, l_b)
        n_out_t = _ad_add(v_t, l_t)

        n_in_d = {"hydrogen": n_in_h, "methane": n_in_m, "benzene": n_in_b, "toluene": n_in_t}
        n_out_d = {"hydrogen": v_h, "methane": v_m, "benzene": n_out_b, "toluene": n_out_t}

        q_heat = _ad_const(0.0)
        for s, flow in n_in_d.items():
            q_heat = _ad_add(q_heat, _ad_mul(flow, _ad_sub(_ad_const(h_tr[s]), ad_h(s, tf_ad))))
        q_heat = _ad_scale(_ad_add(q_heat, _ad_scale(_ad_add(_ad_const(f_t0), _ad_add(rl_b, rl_t)), dh_vap)), 1.0 / 1000.0)

        q_fehe = _ad_const(0.0)
        for s, flow in n_out_d.items():
            q_fehe = _ad_add(q_fehe, _ad_scale(flow, fehe_frac * dh_tr_hx[s] / 1000.0))
        q_furn = _ad_sub(q_heat, q_fehe)

        dt_ref = ad_dt_ref(tf_iv)
        t_split = ad_t_split(tf_iv)
        frac = _ad_div(dt_ref, _ad_add(dt_ref, _ad_const(cond_half)))

        q_ref = _ad_const(0.0)
        for s, flow in n_out_d.items():
            q_ref = _ad_add(q_ref, _ad_mul(flow, _ad_sub(ad_h(s, t_split), ad_h(s, tf_ad))))
        q_ref = _ad_scale(_ad_add(q_ref, _ad_scale(_ad_mul(l_arom, frac), cond_frac * dh_vap)), 1.0 / 1000.0)
        q_ref = ((max(0.0, q_ref[0][0]), max(0.0, q_ref[0][1])), q_ref[1], q_ref[2], q_ref[3])

        q_cool = _ad_const(0.0)
        for s, flow in n_out_d.items():
            q_cool = _ad_add(q_cool, _ad_mul(flow, _ad_sub(_ad_const(h_tr[s]), ad_h(s, tf_ad))))
        q_cool = _ad_sub(_ad_scale(_ad_add(q_cool, _ad_scale(l_arom, dh_vap)), 1.0 / 1000.0), q_fehe)
        q_cw = _ad_sub(q_cool, q_ref)

        w_ref = _ad_mul(q_ref, ad_lift_ratio(tf_iv))
        r_v_tot = _ad_add(_ad_add(rv_h, rv_m), _ad_add(rv_b, rv_t))
        w_comp = _ad_scale(_ad_mul(r_v_tot, tf_ad), comp_k)
        q_reb = _ad_scale(l_arom, q_reb_spec / 1000.0)
        n_in_tot = _ad_add(_ad_add(n_in_h, n_in_m), _ad_add(n_in_b, n_in_t))
        v_rx = _ad_scale(_ad_mul(n_in_tot, _ad_neg_log(omx)), v_factor)

        rev_benz = _ad_scale(d_b, econ["benzene_price_usd_per_kmol"] * hours / 1e6)
        fuel = _ad_add(
            _ad_add(_ad_scale(p_h, lhv["hydrogen"]), _ad_scale(p_m, lhv["methane"])),
            _ad_add(_ad_add(_ad_scale(p_b, lhv["benzene"]), _ad_scale(p_t, lhv["toluene"])), _ad_scale(l_d, lhv["diphenyl"])),
        )
        rev = _ad_add(rev_benz, _ad_scale(fuel, econ["fuel_credit_usd_per_GJ"] * hours / 1e9))

        cost = _ad_scale(
            _ad_add(
                _ad_add(_ad_const(f_t0 * econ["toluene_price_usd_per_kmol"]), _ad_scale(f_g0, econ["makeup_gas_price_usd_per_kmol"])),
                _ad_add(
                    _ad_add(_ad_scale(q_furn, econ["furnace_fuel_usd_per_GJ"]), _ad_scale(q_reb, econ["reboiler_steam_usd_per_GJ"])),
                    _ad_add(_ad_scale(q_cw, econ["cooling_water_usd_per_GJ"]), _ad_scale(_ad_add(w_comp, w_ref), econ["electricity_usd_per_GJ"])),
                ),
            ),
            hours / 1e6,
        )
        cap = _ad_add(
            _ad_add(_ad_scale(_ad_pow(v_rx, exp_c), cap_cfg["reactor_coeff"]), _ad_scale(_ad_pow(w_comp, exp_c), cap_cfg["compressor_coeff"])),
            _ad_add(
                _ad_add(_ad_scale(_ad_pow(l_arom, exp_c), cap_cfg["distillation_coeff"]), _ad_scale(_ad_pow(q_fehe, exp_c), cap_cfg["fehe_coeff"])),
                ad_cap_ref(q_ref),
            ),
        )
        return _ad_sub(rev, _ad_add(cost, cap))

    x_lo, x_hi = bounds["conversion_X"]
    p_lo, p_hi = bounds["purge_fraction_phi_p"]
    root = (x_lo, x_hi, p_lo, p_hi, tf_min, tf_max)

    gap_tol = float(target_gap if target_gap is not None else case["verification"]["sbb_target_gap_MUSD_per_yr"])
    split_cap = int(max_splits if max_splits is not None else case["verification"]["sbb_max_splits"])

    def eval_box(box):
        bx0, bx1, bp0, bp1, bt0, bt1 = box
        ad = eval_ad((bx0, bx1), (bp0, bp1), (bt0, bt1))
        xm, pm, tm = 0.5 * (bx0 + bx1), 0.5 * (bp0 + bp1), 0.5 * (bt0 + bt1)
        mid = eval_ad((xm, xm), (pm, pm), (tm, tm))
        hx_w, hp_w, ht_w = 0.5 * (bx1 - bx0), 0.5 * (bp1 - bp0), 0.5 * (bt1 - bt0)
        gx = max(abs(ad[1][0]), abs(ad[1][1]))
        gp = max(abs(ad[2][0]), abs(ad[2][1]))
        gt = max(abs(ad[3][0]), abs(ad[3][1]))
        mv_ub = _up(mid[0][1] + _up(gx * hx_w) + _up(gp * hp_w) + _up(gt * ht_w))
        ub = min(ad[0][1], mv_ub)
        smear = (gx * (bx1 - bx0), gp * (bp1 - bp0), gt * (bt1 - bt0))
        return ub, mid[0][0], (xm, pm, tm), smear

    ub0, lb0, pt0, sm0 = eval_box(root)
    best_lb = lb0 if incumbent_profit is None else max(lb0, incumbent_profit)
    best_pt = pt0
    heap = [(-ub0, root, sm0)]
    splits = 0
    while heap and splits < split_cap:
        neg_ub, box, sm = heapq.heappop(heap)
        ub = -neg_ub
        if ub - best_lb <= gap_tol:
            heapq.heappush(heap, (neg_ub, box, sm))
            break
        splits += 1
        bx0, bx1, bp0, bp1, bt0, bt1 = box
        if sm[0] >= sm[1] and sm[0] >= sm[2]:
            mid = 0.5 * (bx0 + bx1)
            children = ((bx0, mid, bp0, bp1, bt0, bt1), (mid, bx1, bp0, bp1, bt0, bt1))
        elif sm[1] >= sm[2]:
            mid = 0.5 * (bp0 + bp1)
            children = ((bx0, bx1, bp0, mid, bt0, bt1), (bx0, bx1, mid, bp1, bt0, bt1))
        else:
            mid = 0.5 * (bt0 + bt1)
            children = ((bx0, bx1, bp0, bp1, bt0, mid), (bx0, bx1, bp0, bp1, mid, bt1))
        for ch in children:
            cub, clb, cpt, csm = eval_box(ch)
            if clb > best_lb:
                best_lb, best_pt = clb, cpt
            if cub > best_lb:
                heapq.heappush(heap, (-cub, ch, csm))

    global_ub = max(-heap[0][0], best_lb) if heap else best_lb
    top_box = heap[0][1] if heap else root
    elapsed = time.perf_counter() - t_start
    return {
        "method": "Outward-rounded Mean-Value Interval AD + Implicit Function Theorem spatial branch-and-bound",
        "search_box": {
            "conversion_X": [x_lo, x_hi],
            "purge_fraction_phi_p": [p_lo, p_hi],
            "flash_temperature_T_F_K": [tf_min, tf_max],
        },
        "certified_global_upper_bound_MUSD_per_yr": global_ub,
        "best_sbb_midpoint_lower_bound_MUSD_per_yr": best_lb,
        "best_sbb_box_center": {
            "conversion_X": 0.5 * (top_box[0] + top_box[1]),
            "purge_fraction_phi_p": 0.5 * (top_box[2] + top_box[3]),
            "flash_temperature_T_F_K": 0.5 * (top_box[4] + top_box[5]),
        },
        "best_sbb_feasible_point": {
            "conversion_X": best_pt[0],
            "purge_fraction_phi_p": best_pt[1],
            "flash_temperature_T_F_K": best_pt[2],
        },
        "absolute_gap_MUSD_per_yr": global_ub - best_lb,
        "relative_gap_pct": 100.0 * (global_ub - best_lb) / best_lb,
        "target_gap_MUSD_per_yr": gap_tol,
        "target_gap_met": (global_ub - best_lb) <= gap_tol,
        "splits": splits,
        "active_boxes_remaining": len(heap),
        "elapsed_seconds": round(elapsed, 4),
    }
