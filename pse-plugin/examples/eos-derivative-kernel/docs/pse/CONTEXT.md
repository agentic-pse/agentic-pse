# Scientific context

repository role: tool

## Agent role

agent role: computational thermodynamics software engineer

Own the Peng–Robinson compressibility, fugacity-coefficient, and exact
derivative kernel, its single-boundary input validator, and its physically
scaled falsifier suite.

## Package scope and public interface

- Scope: pure-component and multicomponent Peng–Robinson (1976) equation of
  state with classical van der Waals one-fluid mixing rules for single-phase
  equilibrium root selection and exact first and second derivatives.
- Public entry points: `validate_state`, `evaluate_state`, and
  `PengRobinsonPackage` in `eos_kernel.py`.
- Input boundary: SI units (`K`, `Pa`, `m^3/mol`, mole fraction), explicit
  pure-component critical properties `(Tc_K, Pc_Pa, omega)`, symmetric binary
  interaction matrix `kij`, and explicit `include_derivatives` request flag.
- Typed outcomes: `EvaluationOutcome` returns explicit `status` values (`ok`,
  `refused`, `unavailable`, `not_requested`) with diagnostic messages; never
  returns sentinel numbers or silent fallbacks.

## Equations and derivative invariants

- Peng, D.-Y.; Robinson, D. B. A New Two-Constant Equation of State.
  *Ind. Eng. Chem. Fundam.* 1976, 15, 59–64.
- Gas constant: exact 2019 SI value (`R = 8.31446261815324 J/(mol K)`).
- Selected root invariant: $Z > B$, mechanical stability
  $(\partial P/\partial V)_T < 0$, and minimum molar residual Gibbs energy
  $G^{\mathrm{res}} / (RT)$ among mechanically stable real roots.
- Exact derivatives owned by the kernel: $\partial P/\partial V$,
  $\partial^2 P/\partial V^2$, $\partial P/\partial T$, and implicit
  derivatives $\partial \ln \phi_i/\partial T$, $\partial \ln \phi_i/\partial P$,
  and $\partial \ln \phi_i/\partial n_j$ (symmetric Maxwell matrix satisfying
  Gibbs–Duhem $\sum_i x_i (\partial \ln \phi_i/\partial n_j) = 0$).

## Owners and downstream consumers

- Numerical owner: `eos_kernel.py`.
- Fast falsifiers: `tests/test_eos_kernel.py`.
- Downstream consumers: equation-oriented flash and flowsheet solvers requiring
  exact first and second derivatives and typed domain refusals.

## Verification tiers and work-count gates

- Fast PR falsifiers: exact versus central finite-difference first and second
  derivatives scaled by natural physical units ($P$, $RT$, $1$), Gibbs–Duhem
  and Maxwell symmetry checks, minimum-Gibbs root selection in three-root
  regions, and typed boundary refusals.
- Validation tier: multi-state pressure and temperature sweeps across
  subcritical, near-critical, and supercritical methane–ethane mixtures.
- Work-count gates: deterministic Newton iteration ceiling per root and
  bounded residual, Jacobian, and Hessian evaluation counts paired with
  state-equivalence checks.

## Scientific map

- Kernel implementation: `eos_kernel.py`
- Fast falsifier suite: `tests/test_eos_kernel.py`
- Zotero Companion: no Companion authority is configured for this standalone
  example.

## Claim boundaries

Supported for pure components and nonpolar binary or multicomponent mixtures
where the classical Peng–Robinson (1976) equation of state applies. Excludes
multiphase flash splitting, polar or associating mixtures, electrolytes, and
critical-point singular behavior where $(\partial P/\partial V)_T = 0$.
