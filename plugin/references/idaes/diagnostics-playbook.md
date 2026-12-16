# IDAES diagnostics playbook

Use `pse:idaes-diagnose` with the [proof of cause](../workflow/failure-triage.md#bound-the-claim)
and [equation-oriented diagnostics](../workflow/flowsheets.md#equation-oriented-solver-diagnostics-and-external-function-coupling).
The diagnostic tools below come from `idaes.core.util.diagnostics_tools`.

**Diagnose structure before numerics.** Run
`DiagnosticsToolbox(m).report_structural_issues()` on the square simulation,
resolve nonzero degrees of freedom and unlinked or unused variables, and trace
repeated warnings to shared `Expression` objects before running
`DiagnosticsToolbox(m).report_numerical_issues()` at an initialized point.
Inspect unmatched variables and constraints with the Dulmage–Mendelsohn
decomposition because excess equations in one block can mask missing ones elsewhere.

**Re-check zero-Jacobian entries at a perturbed point.** Perturb free state
values within their physical domain and recompute the suspect rows and columns.
A derivative can vanish at the initial guess even when the equation depends on
the variable.

**Decompose numerical singularity with SVDToolbox and DegeneracyHunter.**
On the scaled Jacobian, use `SVDToolbox` to trace tiny singular values to
constraints in the left singular vectors and variables in the right vectors.
Use `compute_ill_conditioning_certificate` to locate near dependencies and
`DegeneracyHunter` to find irreducible degenerate sets of constraints, then
test the smallest implicated block in isolation.

**Inspect partial models and capture in a fresh process.** Run
`scripts/idaes/collect_idaes_diagnostics.py` in a fresh subprocess with
`--block` or build the failing submodel with its boundary conditions.
Compare against the coupled model so stale fixes and activation changes cannot
hide the failure.

## Symptom decision tree

| Observed symptom | First check | Follow-up |
| --- | --- | --- |
| Square model with unmatched equations | Dulmage–Mendelsohn partitions and expanded port equalities | [Units and arcs](./unit-models-and-arcs.md) |
| Property evaluation fails | Compare state values with `list_components_with_values_outside_valid_range` results | [Property packages](./property-packages.md) |
| IPOPT enters restoration | Find the first restoration iteration and largest violated row | [Restoration triage](./ipopt-restoration-triage.md) |
| Large spread in Jacobian row norms | Compare nominal equation terms and scaling factors | [Scaling](./scaling-playbook.md) |
| Recycle oscillates or only a saved start solves | Trace tear errors and initial values | [Initialization and homotopy](./initialization-homotopy.md) |
| Optimal exit with unexpected outputs | Recompute boundary balances | [Convergence checklist](#four-item-convergence-checklist) |

## Four-item convergence checklist

**Require all four checks.** Call a flowsheet converged only when all four
pass against [declared tolerances](../workflow/numerical-testing.md#tolerances).
Record each skipped check as `not_run` and withhold the convergence claim.

1. **Physical optimal exit.** Verify optimal solver termination without
   restoration failure and finite, physically admissible states within bounds.
2. **Cold-start convergence.** Rebuild and solve in a fresh process without
   saved iterates and reproduce key state variables within tolerance.
3. **Tighter-tolerance insensitivity.** Divide the solver tolerance by 100,
   solve again to optimal termination and compare key outputs within tolerance.
4. **Overall mass and energy balance closure.** Use
   `scripts/idaes/flowsheet_report.py` to verify both balances across the
   flowsheet boundary within their respective tolerances.
