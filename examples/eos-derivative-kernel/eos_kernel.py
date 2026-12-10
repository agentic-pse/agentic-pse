"""Peng-Robinson (1976) compressibility, fugacity, and exact derivative kernel.

Aligned with CAPE-OPEN Thermo v1.1 architectural principles (material state
decoupled from property package, single-boundary Validate() admission, explicit
SI units and mole-fraction basis, analytic partials, and typed outcomes); no
COM/COBIA binary middleware is used.
"""

from __future__ import annotations

from dataclasses import dataclass
import math
from typing import Literal

import numpy as np


R_GAS = 8.31446261815324  # J / (mol * K), exact 2019 SI definition
C1 = 1.0 + math.sqrt(2.0)
C2 = 1.0 - math.sqrt(2.0)
SQRT2 = math.sqrt(2.0)
SUM_TOL = 1e-9
SPINODAL_TOL = 1e-12
NEWTON_TOL = 1e-13
MAX_NEWTON_ITERS = 25

OutcomeStatus = Literal["ok", "refused", "unavailable", "not_requested"]


@dataclass(frozen=True)
class ComponentParameters:
    """Pure-component critical properties for Peng-Robinson (1976)."""

    name: str
    tc_k: float
    pc_pa: float
    omega: float


@dataclass(frozen=True)
class MaterialState:
    """Decoupled material state in explicit SI units and mole-fraction basis."""

    temperature_k: float
    pressure_pa: float
    mole_fractions: tuple[float, ...]
    basis: str = "mole"
    units: str = "SI"


@dataclass(frozen=True)
class WorkCounts:
    """Deterministic numerical work counters for a kernel evaluation."""

    newton_iterations: int = 0
    residual_evals: int = 0
    jacobian_evals: int = 0
    hessian_evals: int = 0


@dataclass(frozen=True)
class DerivativePayload:
    """Exact first and second derivatives at the selected equilibrium root."""

    status: OutcomeStatus
    dp_dv_pa_mol_m3: float | None = None
    d2p_dv2_pa_mol2_m6: float | None = None
    dp_dt_pa_k: float | None = None
    dln_phi_dt_1_k: tuple[float, ...] | None = None
    dln_phi_dp_1_pa: tuple[float, ...] | None = None
    dln_phi_dn: tuple[tuple[float, ...], ...] | None = None


@dataclass(frozen=True)
class EvaluationOutcome:
    """Typed kernel outcome distinguishing ok, refused, and unavailable states."""

    status: OutcomeStatus
    reason: str
    z_factor: float | None = None
    molar_volume_m3_mol: float | None = None
    a_res_over_rt: float | None = None
    g_res_over_rt: float | None = None
    ln_phi: tuple[float, ...] | None = None
    candidate_roots: tuple[float, ...] = ()
    derivatives: DerivativePayload = DerivativePayload(status="not_requested")
    work: WorkCounts = WorkCounts()


@dataclass(frozen=True)
class PengRobinsonPackage:
    """Peng-Robinson (1976) property package decoupled from MaterialState."""

    components: tuple[ComponentParameters, ...]
    kij: tuple[tuple[float, ...], ...] | None = None
    phases: tuple[str, ...] = ("vapor", "liquid")

    def validate(self, state: MaterialState) -> tuple[bool, str]:
        """Single-boundary admission gate for package parameters and material state."""
        n = len(self.components)
        if n == 0:
            return False, "property package must declare at least one component"
        for comp in self.components:
            if not (math.isfinite(comp.tc_k) and comp.tc_k > 0.0):
                return False, f"invalid critical temperature for {comp.name}"
            if not (math.isfinite(comp.pc_pa) and comp.pc_pa > 0.0):
                return False, f"invalid critical pressure for {comp.name}"
            if not math.isfinite(comp.omega):
                return False, f"nonfinite acentric factor for {comp.name}"
        if self.kij is not None:
            if len(self.kij) != n or any(len(row) != n for row in self.kij):
                return False, "binary interaction matrix kij shape does not match component count"
            kij_arr = np.asarray(self.kij, dtype=float)
            if not np.all(np.isfinite(kij_arr)):
                return False, "binary interaction matrix kij contains nonfinite values"
            if not np.allclose(kij_arr, kij_arr.T, rtol=0.0, atol=1e-12):
                return False, "binary interaction matrix kij must be symmetric"
            if not np.allclose(np.diag(kij_arr), 0.0, rtol=0.0, atol=1e-12):
                return False, "binary interaction matrix kij diagonal must be zero"

        if state.units != "SI":
            return False, f"unsupported unit system {state.units!r}; expected 'SI'"
        if state.basis != "mole":
            return False, f"unsupported composition basis {state.basis!r}; expected 'mole'"
        if not (math.isfinite(state.temperature_k) and state.temperature_k > 0.0):
            return False, "temperature_k must be finite and strictly positive"
        if not (math.isfinite(state.pressure_pa) and state.pressure_pa > 0.0):
            return False, "pressure_pa must be finite and strictly positive"
        if len(state.mole_fractions) != n:
            return False, "mole_fractions length does not match component count"
        x = np.asarray(state.mole_fractions, dtype=float)
        if not np.all(np.isfinite(x)):
            return False, "mole_fractions contains nonfinite values"
        if np.any(x < 0.0):
            return False, "mole_fractions must be nonnegative"
        if abs(float(np.sum(x)) - 1.0) > SUM_TOL:
            return False, f"mole_fractions must sum to 1 within {SUM_TOL:g}"
        return True, "admitted"

    def evaluate(
        self,
        state: MaterialState,
        *,
        include_derivatives: bool = True,
        phase_preference: Literal["min_gibbs", "vapor", "liquid"] = "min_gibbs",
    ) -> EvaluationOutcome:
        """Evaluate admitted state, selecting the stable root and exact derivatives."""
        ok, reason = self.validate(state)
        if not ok:
            return EvaluationOutcome(
                status="refused",
                reason=reason,
                derivatives=DerivativePayload(status="refused"),
            )
        if phase_preference not in {"min_gibbs", "vapor", "liquid"}:
            return EvaluationOutcome(
                status="refused",
                reason=f"unsupported phase_preference {phase_preference!r}",
                derivatives=DerivativePayload(status="refused"),
            )
        return _evaluate_admitted(self, state, include_derivatives, phase_preference)


def _mixture_parameters(
    package: PengRobinsonPackage,
    temperature_k: float,
    x: np.ndarray,
) -> tuple[float, float, float, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    n = len(package.components)
    tc = np.array([c.tc_k for c in package.components], dtype=float)
    pc = np.array([c.pc_pa for c in package.components], dtype=float)
    omega = np.array([c.omega for c in package.components], dtype=float)
    kij = (
        np.zeros((n, n), dtype=float)
        if package.kij is None
        else np.asarray(package.kij, dtype=float)
    )

    kappa = 0.37464 + 1.54226 * omega - 0.26992 * omega * omega
    sqrt_tr = np.sqrt(temperature_k / tc)
    s = 1.0 + kappa * (1.0 - sqrt_tr)
    alpha = s * s
    dalpha_dt = -s * kappa / np.sqrt(temperature_k * tc)

    ac = 0.45724 * (R_GAS * R_GAS) * (tc * tc) / pc
    a_i = ac * alpha
    da_i_dt = ac * dalpha_dt
    b_i = 0.07780 * R_GAS * tc / pc

    sqrt_a = np.sqrt(a_i)
    a_ij = np.outer(sqrt_a, sqrt_a) * (1.0 - kij)
    ratio = da_i_dt / a_i
    da_ij_dt = 0.5 * a_ij * (ratio[:, None] + ratio[None, :])

    a_mix = float(x @ a_ij @ x)
    da_mix_dt = float(x @ da_ij_dt @ x)
    b_mix = float(x @ b_i)
    return a_mix, da_mix_dt, b_mix, a_ij, da_ij_dt, b_i, a_ij @ x


def _cubic_real_seeds(c2: float, c1: float, c0: float) -> list[float]:
    """Closed-form real seeds for Z^3 + c2*Z^2 + c1*Z + c0 = 0."""
    p = c1 - (c2 * c2) / 3.0
    q = (2.0 * c2 * c2 * c2) / 27.0 - (c2 * c1) / 3.0 + c0
    disc = 0.25 * q * q + (p * p * p) / 27.0
    shift = -c2 / 3.0
    if disc > 0.0:
        s = math.sqrt(disc)
        u = math.copysign(abs(-0.5 * q + s) ** (1.0 / 3.0), -0.5 * q + s)
        v = math.copysign(abs(-0.5 * q - s) ** (1.0 / 3.0), -0.5 * q - s)
        return [u + v + shift]
    if abs(p) == 0.0:
        return [shift]
    r = math.sqrt(max(0.0, -p / 3.0))
    cos_arg = max(-1.0, min(1.0, -0.5 * q / (r * r * r)))
    theta = math.acos(cos_arg)
    return sorted(
        2.0 * r * math.cos((theta + 2.0 * math.pi * k) / 3.0) + shift
        for k in range(3)
    )


def _polish_root(
    z_init: float,
    c2: float,
    c1: float,
    c0: float,
    b_dim: float,
) -> tuple[float, int, int, int]:
    """Polish a physical root with deterministic Newton steps and work counts."""
    z = max(z_init, b_dim * (1.0 + 1e-9))
    iters = 0
    res_evals = 0
    jac_evals = 0
    for _ in range(MAX_NEWTON_ITERS):
        f = ((z + c2) * z + c1) * z + c0
        res_evals += 1
        if abs(f) <= NEWTON_TOL * (1.0 + abs(z) ** 3):
            break
        df = (3.0 * z + 2.0 * c2) * z + c1
        jac_evals += 1
        if abs(df) <= SPINODAL_TOL:
            break
        step = f / df
        z_next = z - step
        if z_next <= b_dim:
            z_next = 0.5 * (z + b_dim)
        z = z_next
        iters += 1
        if abs(step) <= NEWTON_TOL * max(1.0, abs(z)):
            break
    return z, iters, res_evals, jac_evals


def _residual_energies(z: float, a_dim: float, b_dim: float) -> tuple[float, float, float]:
    log_term = math.log((z + C1 * b_dim) / (z + C2 * b_dim))
    q_factor = a_dim / (2.0 * SQRT2 * b_dim)
    a_res_rt = -math.log((z - b_dim) / z) - q_factor * log_term
    g_res_rt = (z - 1.0) - math.log(z - b_dim) - q_factor * log_term
    return a_res_rt, g_res_rt, log_term


def _evaluate_admitted(
    package: PengRobinsonPackage,
    state: MaterialState,
    include_derivatives: bool,
    phase_preference: Literal["min_gibbs", "vapor", "liquid"],
) -> EvaluationOutcome:
    T = float(state.temperature_k)
    P = float(state.pressure_pa)
    x = np.asarray(state.mole_fractions, dtype=float)
    a_mix, da_mix_dt, b_mix, a_ij, da_ij_dt, b_i, ax = _mixture_parameters(package, T, x)

    rt = R_GAS * T
    a_dim = a_mix * P / (rt * rt)
    b_dim = b_mix * P / rt
    c2 = -(1.0 - b_dim)
    c1 = a_dim - 3.0 * b_dim * b_dim - 2.0 * b_dim
    c0 = -(a_dim * b_dim - b_dim * b_dim - b_dim * b_dim * b_dim)

    seeds = _cubic_real_seeds(c2, c1, c0)
    polished: list[float] = []
    newton_iters = 0
    residual_evals = 0
    jacobian_evals = 0
    hessian_evals = 0

    for seed in seeds:
        if seed <= b_dim:
            continue
        z_root, it, re_cnt, je_cnt = _polish_root(seed, c2, c1, c0, b_dim)
        newton_iters += it
        residual_evals += re_cnt
        jacobian_evals += je_cnt
        if z_root <= b_dim:
            continue
        if not any(abs(z_root - existing) <= 1e-8 * max(1.0, abs(z_root)) for existing in polished):
            polished.append(z_root)

    polished.sort()
    stable: list[tuple[float, float, float, float]] = []
    for z_root in polished:
        df_dz = (3.0 * z_root + 2.0 * c2) * z_root + c1
        jacobian_evals += 1
        if df_dz <= SPINODAL_TOL:
            continue
        a_res_rt, g_res_rt, log_term = _residual_energies(z_root, a_dim, b_dim)
        stable.append((z_root, a_res_rt, g_res_rt, log_term))

    if not stable:
        return EvaluationOutcome(
            status="unavailable",
            reason="no mechanically stable compressibility root (spinodal or singular state)",
            candidate_roots=tuple(polished),
            derivatives=DerivativePayload(status="unavailable"),
            work=WorkCounts(newton_iters, residual_evals, jacobian_evals, hessian_evals),
        )

    if phase_preference == "liquid":
        selected = stable[0]
    elif phase_preference == "vapor":
        selected = stable[-1]
    else:
        selected = min(stable, key=lambda item: item[2])

    z_sel, a_res_rt, g_res_rt, log_term = selected
    v_molar = z_sel * rt / P
    q_factor = a_dim / (2.0 * SQRT2 * b_dim)
    bi_over_b = b_i / b_mix
    psi = (2.0 * ax / a_mix) - bi_over_b
    ln_phi = bi_over_b * (z_sel - 1.0) - math.log(z_sel - b_dim) - q_factor * psi * log_term

    if not include_derivatives:
        return EvaluationOutcome(
            status="ok",
            reason="converged",
            z_factor=z_sel,
            molar_volume_m3_mol=v_molar,
            a_res_over_rt=a_res_rt,
            g_res_over_rt=g_res_rt,
            ln_phi=tuple(float(val) for val in ln_phi),
            candidate_roots=tuple(polished),
            derivatives=DerivativePayload(status="not_requested"),
            work=WorkCounts(newton_iters, residual_evals, jacobian_evals, hessian_evals),
        )

    # Exact P(T, V) first and second derivatives
    d1 = v_molar - b_mix
    d2 = v_molar * v_molar + 2.0 * b_mix * v_molar - b_mix * b_mix
    dp_dv = -rt / (d1 * d1) + 2.0 * a_mix * (v_molar + b_mix) / (d2 * d2)
    d2p_dv2 = (
        2.0 * rt / (d1 * d1 * d1)
        + a_mix * (2.0 * d2 - 8.0 * (v_molar + b_mix) ** 2) / (d2 * d2 * d2)
    )
    dp_dt = R_GAS / d1 - da_mix_dt / d2
    jacobian_evals += 1
    hessian_evals += 1

    # Implicit derivatives of Z and ln(phi_i) with respect to T, P, and n_k (n_T = 1)
    df_dz = (3.0 * z_sel + 2.0 * c2) * z_sel + c1
    df_da = z_sel - b_dim
    df_db = z_sel * z_sel - (6.0 * b_dim + 2.0) * z_sel - a_dim + 2.0 * b_dim + 3.0 * b_dim * b_dim
    u_arg = z_sel + C1 * b_dim
    w_arg = z_sel + C2 * b_dim

    def _dln_phi(
        da_dxi: float,
        db_dxi: float,
        dbi_over_b_dxi: np.ndarray,
        dpsi_dxi: np.ndarray,
    ) -> np.ndarray:
        dz_dxi = -(df_da * da_dxi + df_db * db_dxi) / df_dz
        dl_dxi = (dz_dxi + C1 * db_dxi) / u_arg - (dz_dxi + C2 * db_dxi) / w_arg
        dq_dxi = (b_dim * da_dxi - a_dim * db_dxi) / (2.0 * SQRT2 * b_dim * b_dim)
        return (
            dbi_over_b_dxi * (z_sel - 1.0)
            + bi_over_b * dz_dxi
            - (dz_dxi - db_dxi) / (z_sel - b_dim)
            - (dq_dxi * psi * log_term + q_factor * dpsi_dxi * log_term + q_factor * psi * dl_dxi)
        )

    zeros_n = np.zeros_like(x)

    # d/dT at fixed P, x
    da_dt_dim = P / (rt * rt) * (da_mix_dt - 2.0 * a_mix / T)
    db_dt_dim = -b_dim / T
    dax_dt = da_ij_dt @ x
    dpsi_dt = (2.0 / a_mix) * (dax_dt - ax * (da_mix_dt / a_mix))
    dln_phi_dt = _dln_phi(da_dt_dim, db_dt_dim, zeros_n, dpsi_dt)

    # d/dP at fixed T, x
    dln_phi_dp = _dln_phi(a_dim / P, b_dim / P, zeros_n, zeros_n)

    # d/dn_k at fixed T, P and n_T = 1 (Maxwell-symmetric, Gibbs-Duhem orthogonal)
    n = len(x)
    dln_phi_dn = np.zeros((n, n), dtype=float)
    for k in range(n):
        da_dnk = 2.0 * (ax[k] - a_mix)
        db_dnk = b_i[k] - b_mix
        da_dim_dnk = P / (rt * rt) * da_dnk
        db_dim_dnk = P / rt * db_dnk
        dbi_over_b_dnk = -(b_i / (b_mix * b_mix)) * db_dnk
        dax_dnk = a_ij[:, k] - ax
        dpsi_dnk = (2.0 / a_mix) * (dax_dnk - ax * (da_dnk / a_mix)) - dbi_over_b_dnk
        dln_phi_dn[:, k] = _dln_phi(da_dim_dnk, db_dim_dnk, dbi_over_b_dnk, dpsi_dnk)

    jacobian_evals += 1

    return EvaluationOutcome(
        status="ok",
        reason="converged",
        z_factor=z_sel,
        molar_volume_m3_mol=v_molar,
        a_res_over_rt=a_res_rt,
        g_res_over_rt=g_res_rt,
        ln_phi=tuple(float(val) for val in ln_phi),
        candidate_roots=tuple(polished),
        derivatives=DerivativePayload(
            status="ok",
            dp_dv_pa_mol_m3=float(dp_dv),
            d2p_dv2_pa_mol2_m6=float(d2p_dv2),
            dp_dt_pa_k=float(dp_dt),
            dln_phi_dt_1_k=tuple(float(val) for val in dln_phi_dt),
            dln_phi_dp_1_pa=tuple(float(val) for val in dln_phi_dp),
            dln_phi_dn=tuple(tuple(float(v) for v in row) for row in dln_phi_dn),
        ),
        work=WorkCounts(newton_iters, residual_evals, jacobian_evals, hessian_evals),
    )


def validate_state(package: PengRobinsonPackage, state: MaterialState) -> tuple[bool, str]:
    """Convenience entry point delegating to package.validate(state)."""
    return package.validate(state)


def evaluate_state(
    package: PengRobinsonPackage,
    state: MaterialState,
    *,
    include_derivatives: bool = True,
    phase_preference: Literal["min_gibbs", "vapor", "liquid"] = "min_gibbs",
) -> EvaluationOutcome:
    """Convenience entry point delegating to package.evaluate(...)."""
    return package.evaluate(
        state,
        include_derivatives=include_derivatives,
        phase_preference=phase_preference,
    )
