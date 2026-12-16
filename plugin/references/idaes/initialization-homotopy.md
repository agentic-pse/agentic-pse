# IDAES initialization and homotopy

Use `pse:idaes-scale-init` with [staged flowsheet initialization](../workflow/flowsheets.md#solving-and-diagnosis)
and the [scaling playbook](./scaling-playbook.md). IDAES initializer classes
come from `idaes.core.initialization`.

**An initializer restores state.** `InitializerBase.initialize` restores
fixed values, fixed or unfixed status and component activation even on failure.
Release caller-added temporary fixes before the flowsheet solve. Capture the failing square problem inside the
routine because free variables can retain the failed iterate after the
original specifications return.

**Select the right initializer for block structure.** Use
`BlockTriangularizationInitializer` for square blocks or sub-blocks without
a custom routine. Prefer the unit's default initializer or implement
`ModularInitializerBase` when a unit requires ordered sub-solves that reflect
its physical dependencies.

**Solve recycles with `SequentialDecomposition`.** Use
`pyomo.network.SequentialDecomposition` to select tear sets, supply physical
inlet guesses and monitor tear errors under direct substitution, trying
Wegstein acceleration when fixed-point iteration contracts slowly.
Pass the converged tear values into the simultaneous equation-oriented solve
because a loose tear pass can leave coupled balances open.

**Use homotopy continuation from a verified feasible base.** For stiff
reactions, high recovery, a tight pinch or a nonideal equation of state, first
solve an easier physical case and verify its residuals. Step a continuous
parameter toward the target, checking scaled residuals and physical bounds
at each step and retrying from the last feasible point with a smaller step
if necessary to stay on the solution branch.

**Record warm-start provenance.** Save the source case, initial state,
continuation steps and final specifications so another run can reproduce
the path. Apply the [cold-start check](./diagnostics-playbook.md#four-item-convergence-checklist)
and report a result that requires the saved path as continuation-dependent,
withholding the convergence claim.
