---
name: analyze
description: "Run accepted studies and interpret numerical results. Use when asked to \"analyze fit results\", \"run the study\", \"run the sweep\", or \"what do these results show\". Check balances, residuals, convergence, failed cases, and uncertainty."
metadata:
  pse-kind: "workflow"
  pse-family: "workflow"
  pse-order: "05"
  pse-tags: "workflow"
  pse-routing:
    direct: [operating-model, scientific-method]
    conditional: [numerical-testing, failure-triage, analysis-sets, flowsheets, thermodynamics-and-properties, estimation-and-surrogates, dynamics-and-tea, datasets, snakemake]
---

# Analyze results

Read first: [operating-model](../../references/workflow/operating-model.md), [scientific-method](../../references/workflow/scientific-method.md).

Activate [numerical-testing](../../references/workflow/numerical-testing.md) for reference, invariant, convergence, or
tolerance checks; [failure-triage](../../references/workflow/failure-triage.md) for incomplete or failed cases,
and its [run-cost rule](../../references/workflow/failure-triage.md#run-cost-plausibility)
to name the dominant cost family and largest precision-preserving reductions in
every projection and run report; and
[analysis-sets](../../references/workflow/analysis-sets.md) for retained analysis ownership.
Activate [flowsheets](../../references/workflow/flowsheets.md) for process
optimization, uncertainty campaigns, or balance and cost claims.

Activate [thermodynamics-and-properties](../../references/workflow/thermodynamics-and-properties.md)
for phase-split Gibbs checks, Gibbs–Duhem consistency, or property applicability;
[estimation-and-surrogates](../../references/workflow/estimation-and-surrogates.md)
for identifiability, held-out series evaluation, or full-order surrogate verification;
and [dynamics-and-tea](../../references/workflow/dynamics-and-tea.md) for
closed-loop control, dynamic discretization checks, TEA sensitivity, or LCA reporting.
Use `pse-visualize:plot` when installed (otherwise retain plotted values and render with the project's plotting script) and
`pse:data` after checking the data capability and retained-input authority, columns,
lineage, or a bounded query is unresolved; an authoritative retained input
needs no Data probe.
For a source table moving into an analysis, retain it under the
[dataset convention](../../references/workflow/datasets.md) and run its check
before the calculation.
For an adopted analysis with a local Snakefile, use its optional `calculate`
entry for declared study-level work and `present` for selected displays from
retained results. Read the [Snakemake workflow reference](../../references/workflow/snakemake.md).

Inspect the accepted question, model, inputs, method, compute path, prior
results, and claim limits. Check balances, residuals, invariants, convergence,
and failed cases before interpretation. Separate data generation from
rendering, retain exact plotted values, write runs to the ignored
`.pse-runs/<study>/<run>/` scratch, run only analyses needed by the question,
and distinguish numerical error, source uncertainty, model discrepancy, and
named limits for the intended use. Show the best useful result in numbers and
a figure where applicable. Use the
[tolerance rule](../../references/workflow/numerical-testing.md#tolerances)
for agreement with data or a missed limit. Before interpreting or chasing a
residual, a deviation between runs or builds, or a convergence shortfall, apply
[fitness for purpose](../../references/workflow/numerical-testing.md#fitness-for-purpose). Follow
[Model adoption and comparison](../../references/workflow/scientific-method.md#model-adoption-and-comparison)
when comparing or deciding whether to adopt a candidate.

Apply the claim-led figure rule in [analysis-sets](../../references/workflow/analysis-sets.md) to retained comparisons.

Project-selected output formats are sufficient; do not require PDF, PNG, and
SVG together. Without PSE rendering, retain the numerical values and
interpretation and report the missing Plot capability when the central result
is plottable.

Require a useful, method-specific numerical result as defined by
[failure-triage](../../references/workflow/failure-triage.md). Reported success, an exit code, completed preflight, placeholder,
empty result file, or empty plot is not a result. If no useful result exists,
state that plainly, preserve the exact stopping point and diagnostic, and
ask `pse:diagnose` to establish the cause. A numerical non-result returns through
Diagnose to an attempted fix under
[failure-triage](../../references/workflow/failure-triage.md#fix-before-a-negative-disposition).
Otherwise summarize the result, evidence, interpretation, and limitations in
chat with retained paths, then hand `pse:review` the proposed `current` and
`supporting` evidence and each failure disposition under
[analysis authority](../../references/workflow/analysis-sets.md#analysis-authority).
