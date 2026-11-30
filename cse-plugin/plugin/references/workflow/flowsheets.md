# Process flowsheets

## Structure

**Unit operations and packages.** Connect unit models through streams. Supply
thermophysical properties and reaction chemistry through packages, as in
[IDAES](https://idaes-pse.readthedocs.io/en/2.4.0/how_to_guides/workflow/general.html).
Evaluate properties at each unit's own state so a shared package does not
imply shared temperature, pressure, or composition.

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
such as stage counts or equipment choices. Optimize the continuous variables
within their bounds for each surviving design. For minimization, prune
against the incumbent only when a valid lower bound cannot improve it. If an
unresolved alternative could improve the objective, report the best feasible
objective as an upper bound on the minimum.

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

**Match warm starts to the case.** Save each start with the conditions that
produced it, such as feed and composition. Check those conditions before
reuse so an initialization mismatch does not masquerade as a solver defect.

Apply [claim bounds](failure-triage.md#bound-the-claim) to incomplete solves
and use [independent recomputation](numerical-testing.md#independent-recomputation)
for balance and cost claims.
