# IPOPT restoration and linear solver triage

Use `pse:idaes-diagnose` with the [diagnostics playbook](./diagnostics-playbook.md)
to test each suspected cause against the [failure evidence](../workflow/failure-triage.md#bound-the-claim).

**Read the IPOPT iteration log before changing options.** Find the first
iteration numbered with an `r` suffix and compare the preceding primal
infeasibility (`inf_pr`), dual infeasibility (`inf_du`), log regularization
(`lg(rg)`) and step lengths (`alpha_du`, `alpha_pr`).
Shrinking primal steps with persistent violations identify where to inspect
the trial state, while rising regularization warrants checking the KKT system.

**Separate the four restoration failure mechanisms.** Test the following
hypotheses at the last evaluable point because restoration can stall for
several reasons.

- **---.** ---
- **Inconsistent or active bounds.** Run feasibility-based bounds tightening (FBBT) on a copy. Trace an empty interval or show which active bound prevents reducing the violated residual.
- **Singular Jacobian.** Compare structural matching with singular vectors of the scaled Jacobian at nearby admissible points.
- **Severe scaling mismatch.** Compare row and column norms before and after [scaling](./scaling-playbook.md) at the same state.
- **Poor initial point or invalid trial state.** Reproduce `eval_error` with `idaes.core.util.diagnostics_tools.ipopt_solve_halt_on_error` or `halt_on_ampl_error=yes` and locate the first expression outside its domain.

**Choose linear solvers deliberately (`MA27`, `MA57`, `MUMPS`).** MUMPS
ships as the default in many IPOPT builds and usually suffices for small,
well-conditioned blocks. Probe HSL with `scripts/idaes/env_inventory.py --probe-hsl`
before testing MA27 or MA57 on large or indefinite KKT systems, where they may
perform better, since switching solvers cannot repair structural singularity
or poor scaling.

**Use `bound_push` and `nlp_scaling_method` with restraint.** For flows or
mole fractions starting at zero, inspect IPOPT's interior displacement and
reduce `bound_push` and, for two-sided bounds, `bound_frac` if the displacement
distorts the start. Choose `nlp_scaling_method=user-scaling` when the solver
interface exports explicit factors so IPOPT uses those factors in place of
gradient-based scaling.

**What a tolerance change may and may not prove.** Loosening `tol` or
`acceptable_tol` may expose a nearby point for inspection but cannot establish
a valid solution. Restore the original criteria and apply the
[numerical tests](../workflow/numerical-testing.md#tolerances) and
[failure triage](../workflow/failure-triage.md#bound-the-claim).
