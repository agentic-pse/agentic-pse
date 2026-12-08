---
name: build
description: "Implement scientific models, numerical methods, and data transformations from an accepted Design handoff. Use when implementing one of these changes or coding a model. Route unexplained numerical failures to diagnose."
metadata:
  pse-kind: "workflow"
  pse-family: "workflow"
  pse-order: "04"
  pse-tags: "workflow"
  pse-routing:
    direct: [operating-model]
    conditional: [code-surface-review, scientific-method, numerical-testing, failure-triage, flowsheets, thermodynamics-and-properties, estimation-and-surrogates, dynamics-and-tea, github-and-git, streamlining]
---

# Build methods

Read first: [operating-model](../../references/workflow/operating-model.md).

Activate [code-surface-review](../../references/workflow/code-surface-review.md) for lifecycle replacement, path retirement, or an owner-set code budget;
[scientific-method](../../references/workflow/scientific-method.md) for equations, conventions, or validity;
[numerical-testing](../../references/workflow/numerical-testing.md) for the result-level reference or invariant and its [tolerance](../../references/workflow/numerical-testing.md#tolerances);
[failure-triage](../../references/workflow/failure-triage.md) for incomplete cases or [test, CI, or run failures](../../references/workflow/failure-triage.md#triage-test-ci-and-run-failures),
and its [run-cost rule](../../references/workflow/failure-triage.md#run-cost-plausibility)
for expensive or unexpectedly slow builds or validation runs; and
[flowsheets](../../references/workflow/flowsheets.md) for process degrees of freedom, unit initialization, scaling, or campaign execution.
Activate [thermodynamics-and-properties](../../references/workflow/thermodynamics-and-properties.md) for flash stability, EoS root selection, derivative checks, or standard-state conventions;
[estimation-and-surrogates](../../references/workflow/estimation-and-surrogates.md) for weighted or EIV estimation, covariance, or surrogate domain and invariant enforcement; and
[dynamics-and-tea](../../references/workflow/dynamics-and-tea.md) for consistent DAE initialization, stiff solvers, events, or cost-account calculations. Activate
[github-and-git](../../references/workflow/github-and-git.md) for
the issue, branch, or integration authority.
Activate [streamlining](../../references/workflow/streamlining.md) when
consolidating paths or retiring work traced from deliverables.

Use the accepted Design handoff as authority — or, for a bounded conditioning,
scaling, or initialization fix whose equations, scope, tolerances, and reference
cases remain unchanged, accept a direct handoff from `pse:diagnose` without a
new Design roundtrip. Inspect the formulation,
reference case, implementation, callers, evidence, authority, and Git state.
When the handoff points to a tracker issue, inspect the complete current issue body,
relevant comments, and amendments with the origin-host command in
[github-and-git](../../references/workflow/github-and-git.md). For long issues,
follow pagination; do not implement from search excerpts, summaries, or stale
copies. Recheck the issue before final handoff and after an interruption.
Accepted amendments replace superseded body instructions; comments do not
silently override them.

Establish the result-level expectation before editing; preserve units, bases,
uncertainty, scientific safeguards, and failure meaning. A failing numerical
case authorizes no new numerical method, tolerance, bound, start, retry,
fallback, or search budget; `pse:diagnose` classifies the cause first. A
demonstrated contradiction or missing consequential decision returns the exact
question and evidence to its owner and pauses only dependent work. Build may
make routine local coding choices but does not select new physics, inputs,
methods, tolerances, or owners.

In every build, apply
[exhaust and extend, never bypass](../../references/workflow/code-surface-review.md#exhaust-and-extend-never-bypass).
Implement only accepted policy, remove superseded paths, and add only checks
that protect a distinct risk. Before handing off a change that adds, modifies, or
deletes tests, run the focused suite and audit each of those tests against
[retain, revise, or remove](../../references/workflow/numerical-testing.md#retain-revise-or-remove);
revise or delete weak and bloated tests before review.
Report the changed surface and focused validation;
run `change_accounting.py` only when [code-surface-review](../../references/workflow/code-surface-review.md) is active (lifecycle replacement, path retirement, or an owner-set code budget). The stage
performing a Git or tracker action owns its authority and records the resulting
state in its handoff.

If the correction boundary is not established, return to `pse:diagnose` before
editing. Continue to `pse:analyze` when numerical evidence must be regenerated.

## Result retention

Record convergence, physical acceptance, derivative availability, and covariance
availability as separate fields where applicable. Persist each computed
result with its check outcomes, regardless of acceptance. A failed check or
unavailable output form leaves other valid values, diagnostics, and persisted
forms intact. On refusal, carry the cause and any valid partial values.
