# Process flowsheets

## Structure

**Unit operations and packages.** Connect unit models through streams. Supply
thermophysical properties and reaction chemistry through packages, as in
[IDAES](https://idaes-pse.readthedocs.io/en/2.4.0/how_to_guides/workflow/general.html).
Evaluate properties at each unit's own state so a shared package does not
imply shared temperature, pressure, or composition.

**Property-model applicability.** Choose a package that represents the
mixture and phases over the operating temperature, pressure, and composition
range. Compare properties that drive the decision, such as phase splits or
enthalpy changes, with reference data in that range. Trace binary interaction
parameters to their source and check that they apply to the component pairs and
model in use. At package boundaries, reconcile mass and molar bases for flows
and properties, and put enthalpies on a common reference before combining
them. See [IDAES property packages](https://idaes-pse.readthedocs.io/en/stable/explanations/components/property_package/general/generic_definition.html)
and [component conventions](https://idaes-pse.readthedocs.io/en/stable/explanations/components/property_package/general/component_def.html).

**One superstructure with declared switches.** Put the package and layout
choices in the case record and have its fields drive construction. For
example, let a field choose where pretreatment occurs. Branching on a case's
name hides the physical choice and puts policy in the builder.

**Dependency direction.** Analysis scripts call the unit, package, and
builder library. Move reusable calculations shared by scripts into the
library so the model can run independently of any study.

## Degrees of freedom

**Declare each decision.** Give each discrete choice or continuous decision
variable one declaration in the case record, with its admissible choices or
bounds. Use [single scientific ownership](code-surface-review.md#semantic-ownership-pass)
for constants, defaults, and bounds. Ad hoc model attributes and existence
probes can hide an unrecorded decision. Check the assembled model against the
record: a fully specified simulation has zero degrees of freedom, and an
optimization frees only the declared decisions. A complete record does not
prove that, since a feed or split can still be left free by accident.

**Bound the significant range.** Set bounds from the tested property or
chemistry window and physical limits. Wider bounds invite extrapolation
and spend solve time outside the supported domain.

## Campaign design

**Discrete outside, continuous inside.** Enumerate discrete designs once,
such as stage counts or equipment choices, and justify full discrete-factor
enumeration over active-bound expansion under
[run cost plausibility](failure-triage.md#run-cost-plausibility). Optimize the
continuous variables within their bounds for each surviving design. For
minimization, prune against the incumbent only when a valid lower bound cannot
improve it. If an unresolved alternative could improve the objective, apply the
[bounds on optimality claims](#optimization-claims) to the full search space.

**Uncertainty at fixed structure.** Start with 10–25 Latin hypercube draws
and re-solve the continuous problem at the chosen design. Use local
derivatives for first-order sensitivities when appropriate
([Pyomo Sensitivity Toolbox](https://pyomo.readthedocs.io/en/6.11.0/explanation/analysis/sensitivity_toolbox.html)).
Redesign per draw only when the design decision itself is under study.
State which question each draw answers. To report how the chosen design
performs, fix installed sizes and committed settings and adjust only the
controls the operating policy allows. Re-optimizing every continuous variable
per draw instead reports how the optimum itself moves.

**Perturb the physics.** Choose perturbations from the supported parameter
uncertainty and check that they exercise the mechanism under study. A common
shift that cancels out of the governing relations cannot test that mechanism.

**Put depth where the decision is.** Run expensive studies on a
representative chemistry and keep other chemistries in the comparison
needed for the claim. Establish transfer before extending the interpretation.
Apply [run cost plausibility](failure-triage.md#run-cost-plausibility) to each
case family before launch.

## Solving and diagnosis

**Scale over the operating range.** Use representative magnitudes or
variations to scale variables and equation terms across the intended operating
range. Evaluate balance and constraint residuals in their original physical
units so their magnitudes can be judged against the quantities they affect.
See [IDAES scaling theory](https://idaes-pse.readthedocs.io/en/stable/explanations/scaling_toolbox/scaling_theory.html).

**Initialize in stages.** Seed each tear-stream inlet with an admissible guess,
then initialize units in stream order with recycles torn, using each outlet to
initialize the next inlet. See [Pyomo tear-stream guesses](https://pyomo.readthedocs.io/en/stable/explanation/modeling/network.html#guesses-and-fixing-variables). Close recycle loops in stages
and solve the coupled flowsheet. If the target operating point is difficult to
reach, use continuation from a feasible operating point, reusing each solution
as the conditions approach the target. See [IDAES flowsheet initialization](https://idaes-pse.readthedocs.io/en/stable/how_to_guides/workflow/general.html#initializing-the-model)
and [homotopy](https://idaes-pse.readthedocs.io/en/stable/reference_guides/core/homotopy.html).

**Match warm starts to the case.** Save each start with the conditions that
produced it, such as feed and composition. Check those conditions before
reuse so an initialization mismatch does not masquerade as a solver defect.

See [failure triage](failure-triage.md#bound-the-claim) for solver-message
interpretation and [independent recomputation](numerical-testing.md#independent-recomputation)
for balance and cost claims. When driving an external simulator through MCP
tools, see [simulator MCP sessions](simulator-mcp.md) for specification
readback and closure independent of simulator checks.

## Equation-oriented solver diagnostics and external-function coupling

- **Pre-solve structural and conditioning checks.** Before tuning IPOPT
  tolerances, run structural singularity and Dulmage–Mendelsohn decomposition
  checks (such as IDAES `DiagnosticsToolbox.report_structural_issues()`) to
  expose over- and under-constrained blocks. Audit numerical scaling and
  Jacobian singular values (`SVDToolbox`) and initialize coupled blocks with
  `BlockTriangularizationInitializer` or continuation homotopy.
- **External-function and gray-box callbacks.** When coupling Pyomo
  `ExternalGreyBoxModel`, ASL external functions, or compiled C++/Rust property
  engines into IPOPT, verify analytical first and second derivatives with
  IPOPT's `derivative_test = 'first-order'` and `'second-order'` checks over
  representative operating states. Pair any initialization surrogate with a
  verified full-order solve, and check spatial BVP or film-model mesh
  refinement wherever transport equations are discretized.
- **Bounds, multipliers, linear solvers, and time caps.** Inspect active bounds
  at termination to separate artificial optimization bounds from physical
  limits, and audit dual or Lagrange-multiplier blowup for hidden linear
  dependence or poor scaling. Record the linear solver (`MA27`, `MA57`, or
  `MUMPS`), observe HSL licensing and attribution requirements when using HSL
  routines, and enforce per-case wall-time limits in sweeps.
- **EO versus sequential-modular failure modes.** Distinguish equation-oriented
  failure mechanisms (structural singularity, singular or ill-conditioned
  coupled Jacobians, inconsistent variable bounds, bad external derivatives, or
  restoration stalls) from sequential-modular tear-stream failures (oscillating
  or diverging Wegstein/Broyden recycle convergence, mass-balance drift in
  nested loops, or hidden unit-level iteration limits).

## Optimization claims

**Bounds on optimality claims.** A feasible incumbent supplies only a bound on
the optimal objective, an upper bound for minimization or a lower bound for
maximization. Stationarity alone leaves local optimality unproved. A local
optimum claim needs a sufficient condition, such as the Karush–Kuhn–Tucker
(KKT) conditions with strictly positive curvature of the Lagrangian along every
nonzero critical direction. Nonnegative curvature is only necessary.

**Certify a global claim.** Report the incumbent and objective with a valid
opposing bound over the full declared search space and the resulting gap. The
bound must come from a globally valid relaxation or another certified bound
over the original feasible set. A local solve of a relaxation, or a linearized
master of a nonconvex model, supplies no opposing bound. State the tolerance to
which the gap supports the claim. An applicable mathematical guarantee can
establish global optimality, such as verified convexity and satisfied KKT
conditions for the full continuous problem.
Report the guarantee and its assumptions with the incumbent.
See [Gurobi objective bounds and gap](https://docs.gurobi.com/projects/optimizer/en/current/reference/attributes/model.html#objbound)
and [Boyd and Vandenberghe, §5.5.3](https://web.stanford.edu/~boyd/cvxbook/bv_cvxbook.pdf#page=258).
