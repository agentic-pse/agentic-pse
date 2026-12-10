"""Fast PR falsifiers for the Peng-Robinson derivative kernel example."""

from __future__ import annotations

import math
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from eos_kernel import (  # noqa: E402
    ComponentParameters,
    MaterialState,
    PengRobinsonPackage,
    R_GAS,
    _mixture_parameters,
    evaluate_state,
)

# NIST / Poling-Prausnitz-O'Connell critical constants for methane and ethane.
METHANE = ComponentParameters("methane", tc_k=190.564, pc_pa=4.5992e6, omega=0.01142)
ETHANE = ComponentParameters("ethane", tc_k=305.322, pc_pa=4.8722e6, omega=0.0995)
BINARY_KIJ = ((0.0, 0.0026), (0.0026, 0.0))


def _pressure_direct(pkg: PengRobinsonPackage, temperature_k: float, molar_volume: float, x: tuple[float, ...]) -> float:
    a_mix, _, b_mix, *_ = _mixture_parameters(pkg, temperature_k, np.asarray(x, dtype=float))
    return (R_GAS * temperature_k) / (molar_volume - b_mix) - a_mix / (
        molar_volume * molar_volume + 2.0 * b_mix * molar_volume - b_mix * b_mix
    )


def _normalized_close(actual: float, reference: float, scale: float, rtol: float = 1e-6, floor: float = 1e-12) -> bool:
    return abs(actual - reference) <= max(floor, rtol * abs(scale))


class PengRobinsonKernelTests(unittest.TestCase):
    def setUp(self) -> None:
        self.pure_ethane = PengRobinsonPackage(components=(ETHANE,))
        self.binary = PengRobinsonPackage(components=(METHANE, ETHANE), kij=BINARY_KIJ)

    def test_exact_first_and_second_derivatives_match_central_fd(self) -> None:
        state = MaterialState(temperature_k=260.0, pressure_pa=3.2e6, mole_fractions=(0.45, 0.55))
        outcome = evaluate_state(self.binary, state, include_derivatives=True)
        self.assertEqual("ok", outcome.status, outcome.reason)
        assert outcome.molar_volume_m3_mol is not None
        assert outcome.ln_phi is not None
        deriv = outcome.derivatives
        self.assertEqual("ok", deriv.status)

        V = outcome.molar_volume_m3_mol
        T = state.temperature_k
        P = state.pressure_pa
        x = state.mole_fractions

        # Central FD for dP/dV (h ~ eps^(1/3)*V) and d2P/dV2 (h ~ eps^(1/4)*V) at natural scales.
        h_v = 1e-6 * V
        dp_dv_fd = (
            _pressure_direct(self.binary, T, V + h_v, x)
            - _pressure_direct(self.binary, T, V - h_v, x)
        ) / (2.0 * h_v)
        h_v2 = 1e-4 * V
        d2p_dv2_fd = (
            _pressure_direct(self.binary, T, V + h_v2, x)
            - 2.0 * _pressure_direct(self.binary, T, V, x)
            + _pressure_direct(self.binary, T, V - h_v2, x)
        ) / (h_v2 * h_v2)
        self.assertTrue(_normalized_close(deriv.dp_dv_pa_mol_m3, dp_dv_fd, scale=P / V, rtol=1e-6))
        self.assertTrue(_normalized_close(deriv.d2p_dv2_pa_mol2_m6, d2p_dv2_fd, scale=P / (V * V), rtol=1e-6))
        self.assertLess(deriv.dp_dv_pa_mol_m3, 0.0)

        # Central FD for dP/dT at natural scale P/T.
        h_t = 1e-4
        dp_dt_fd = (
            _pressure_direct(self.binary, T + h_t, V, x)
            - _pressure_direct(self.binary, T - h_t, V, x)
        ) / (2.0 * h_t)
        self.assertTrue(_normalized_close(deriv.dp_dt_pa_k, dp_dt_fd, scale=P / T, rtol=1e-7))

        # Central FD for d(ln phi_i)/dT and d(ln phi_i)/dP.
        out_tp = evaluate_state(self.binary, MaterialState(T + h_t, P, x), include_derivatives=False)
        out_tm = evaluate_state(self.binary, MaterialState(T - h_t, P, x), include_derivatives=False)
        dln_phi_dt_fd = (np.asarray(out_tp.ln_phi) - np.asarray(out_tm.ln_phi)) / (2.0 * h_t)
        for exact, fd in zip(deriv.dln_phi_dt_1_k, dln_phi_dt_fd):
            self.assertTrue(_normalized_close(exact, float(fd), scale=1.0 / T, rtol=1e-6))

        h_p = 1e-5 * P
        out_pp = evaluate_state(self.binary, MaterialState(T, P + h_p, x), include_derivatives=False)
        out_pm = evaluate_state(self.binary, MaterialState(T, P - h_p, x), include_derivatives=False)
        dln_phi_dp_fd = (np.asarray(out_pp.ln_phi) - np.asarray(out_pm.ln_phi)) / (2.0 * h_p)
        for exact, fd in zip(deriv.dln_phi_dp_1_pa, dln_phi_dp_fd):
            self.assertTrue(_normalized_close(exact, float(fd), scale=1.0 / P, rtol=1e-6))

        # Exact volume identity: sum_i x_i * d(ln phi_i)/dP = (Z - 1)/P.
        vol_lhs = float(np.dot(x, deriv.dln_phi_dp_1_pa))
        vol_rhs = (outcome.z_factor - 1.0) / P
        self.assertTrue(_normalized_close(vol_lhs, vol_rhs, scale=1.0 / P, rtol=1e-11))

        # Central FD for simplex composition derivative d(ln phi_i)/dx_1.
        h_x = 1e-6
        out_xp = evaluate_state(self.binary, MaterialState(T, P, (x[0] + h_x, x[1] - h_x)), include_derivatives=False)
        out_xm = evaluate_state(self.binary, MaterialState(T, P, (x[0] - h_x, x[1] + h_x)), include_derivatives=False)
        dln_phi_dx1_fd = (np.asarray(out_xp.ln_phi) - np.asarray(out_xm.ln_phi)) / (2.0 * h_x)
        jac_dn = np.asarray(deriv.dln_phi_dn)
        dln_phi_dx1_exact = jac_dn[:, 0] - jac_dn[:, 1]
        for exact, fd in zip(dln_phi_dx1_exact, dln_phi_dx1_fd):
            self.assertTrue(_normalized_close(float(exact), float(fd), scale=1.0, rtol=1e-6))

    def test_gibbs_duhem_maxwell_symmetry_and_min_gibbs_root_selection(self) -> None:
        # Subcritical ethane near coexistence yields three real Z roots.
        subcritical = MaterialState(temperature_k=250.0, pressure_pa=1.30e6, mole_fractions=(1.0,))
        min_g = evaluate_state(self.pure_ethane, subcritical)
        liq = evaluate_state(self.pure_ethane, subcritical, phase_preference="liquid")
        vap = evaluate_state(self.pure_ethane, subcritical, phase_preference="vapor")
        self.assertEqual("ok", min_g.status)
        self.assertEqual(3, len(min_g.candidate_roots))
        # Middle root is mechanically unstable and never selected.
        middle_root = min_g.candidate_roots[1]
        self.assertNotAlmostEqual(min_g.z_factor, middle_root, places=4)
        self.assertLessEqual(min_g.g_res_over_rt, min(liq.g_res_over_rt, vap.g_res_over_rt) + 1e-12)
        self.assertTrue(
            math.isclose(min_g.z_factor, liq.z_factor if liq.g_res_over_rt <= vap.g_res_over_rt else vap.z_factor, rel_tol=1e-12)
        )
        # Pure-component identity: ln(phi) == g_res / RT.
        self.assertTrue(_normalized_close(min_g.ln_phi[0], min_g.g_res_over_rt, scale=1.0, rtol=1e-12))

        # Binary mixture Gibbs-Duhem and Maxwell symmetry.
        mix_state = MaterialState(temperature_k=245.0, pressure_pa=2.5e6, mole_fractions=(0.3, 0.7))
        mix = evaluate_state(self.binary, mix_state)
        self.assertEqual("ok", mix.status)
        x = np.asarray(mix_state.mole_fractions)
        jac = np.asarray(mix.derivatives.dln_phi_dn)
        # Maxwell symmetry: d(ln phi_i)/dn_j == d(ln phi_j)/dn_i.
        self.assertTrue(_normalized_close(float(jac[0, 1]), float(jac[1, 0]), scale=1.0, rtol=1e-12))
        # Gibbs-Duhem: sum_i x_i * d(ln phi_i)/dn_k == 0 for every k.
        gd = x @ jac
        for val in gd:
            self.assertTrue(_normalized_close(float(val), 0.0, scale=1.0, rtol=1e-12, floor=1e-12))
        # Euler identity: sum_i x_i * ln(phi_i) == g_res / RT.
        self.assertTrue(_normalized_close(float(np.dot(x, mix.ln_phi)), mix.g_res_over_rt, scale=1.0, rtol=1e-12))

    def test_typed_outcomes_refuse_invalid_inputs_and_mark_not_requested(self) -> None:
        valid = MaterialState(temperature_k=280.0, pressure_pa=2.0e6, mole_fractions=(0.5, 0.5))
        no_deriv = evaluate_state(self.binary, valid, include_derivatives=False)
        self.assertEqual("ok", no_deriv.status)
        self.assertEqual("not_requested", no_deriv.derivatives.status)
        self.assertIsNone(no_deriv.derivatives.dp_dv_pa_mol_m3)

        bad_states = (
            MaterialState(temperature_k=-10.0, pressure_pa=2.0e6, mole_fractions=(0.5, 0.5)),
            MaterialState(temperature_k=280.0, pressure_pa=0.0, mole_fractions=(0.5, 0.5)),
            MaterialState(temperature_k=float("nan"), pressure_pa=2.0e6, mole_fractions=(0.5, 0.5)),
            MaterialState(temperature_k=280.0, pressure_pa=2.0e6, mole_fractions=(-0.1, 1.1)),
            MaterialState(temperature_k=280.0, pressure_pa=2.0e6, mole_fractions=(0.4, 0.4)),
            MaterialState(temperature_k=280.0, pressure_pa=2.0e6, mole_fractions=(0.5, 0.5), basis="mass"),
            MaterialState(temperature_k=280.0, pressure_pa=2.0e6, mole_fractions=(0.5, 0.5), units="bar"),
        )
        for bad in bad_states:
            outcome = evaluate_state(self.binary, bad)
            self.assertEqual("refused", outcome.status)
            self.assertEqual("refused", outcome.derivatives.status)
            self.assertIsNone(outcome.z_factor)
            self.assertEqual(0, outcome.work.newton_iterations)

        asymmetric_pkg = PengRobinsonPackage(components=(METHANE, ETHANE), kij=((0.0, 0.01), (0.0, 0.0)))
        self.assertEqual("refused", evaluate_state(asymmetric_pkg, valid).status)

    def test_deterministic_work_count_bounds_and_state_equivalence(self) -> None:
        states = (
            MaterialState(250.0, 1.3e6, (0.2, 0.8)),
            MaterialState(260.0, 3.2e6, (0.45, 0.55)),
            MaterialState(340.0, 8.0e6, (0.8, 0.2)),
        )
        for state in states:
            first = evaluate_state(self.binary, state, include_derivatives=True)
            second = evaluate_state(self.binary, state, include_derivatives=True)
            self.assertEqual("ok", first.status)
            # Bit identity for repeated evaluation of the identical state.
            self.assertEqual(first, second)
            # Deterministic work-count ceilings: closed-form seeds need <= 6 Newton steps per evaluation.
            self.assertLessEqual(first.work.newton_iterations, 6)
            self.assertLessEqual(first.work.residual_evals, 9)
            self.assertGreaterEqual(first.work.jacobian_evals, 2)
            self.assertEqual(1, first.work.hessian_evals)


if __name__ == "__main__":
    unittest.main()
