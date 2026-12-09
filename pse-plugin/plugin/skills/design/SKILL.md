---
name: design
description: "Define and hand off a scientific plan: question, model, method, correctness checks, comparisons a result is reported against, and claim limits. Use when planning a numerical study, model change, or scientific-tool correction (\"plan this study\")."
metadata:
  pse-kind: "workflow"
  pse-family: "workflow"
  pse-order: "03"
  pse-tags: "workflow"
  pse-routing:
    direct: [operating-model, scientific-method]
    conditional: [analysis-sets, code-surface-review, github-and-git, scientific-projects, dependent-scientific-changes, numerical-testing, failure-triage, streamlining, flowsheets, thermodynamics-and-properties, estimation-and-surrogates, dynamics-and-tea]
---

# Design work

Read first: [operating-model](../../references/workflow/operating-model.md), [scientific-method](../../references/workflow/scientific-method.md).

Activate [code-surface-review](../../references/workflow/code-surface-review.md) for executable changes, replacement, or
deletion. Activate the [decision-record threshold](../../references/workflow/scientific-projects.md#decision-records) in scientific-projects for
a consequential alternative and [dependent-scientific-changes](../../references/workflow/dependent-scientific-changes.md) for real leaf
dependencies. Activate [github-and-git](../../references/workflow/github-and-git.md) when tracker publication or Git state is part of the
endpoint.

Activate [streamlining](../../references/workflow/streamlining.md) for path
consolidation or deliverable-led cleanup. Activate
[flowsheets](../../references/workflow/flowsheets.md) for process structure,
degrees of freedom, or campaign design. Activate
[thermodynamics-and-properties](../../references/workflow/thermodynamics-and-properties.md)
for phase stability, property-model selection, or convention provenance;
[estimation-and-surrogates](../../references/workflow/estimation-and-surrogates.md)
for parameter estimation, identifiability, held-out splits, or surrogate
domains; and [dynamics-and-tea](../../references/workflow/dynamics-and-tea.md)
for DAE index, dynamic optimization, TEA cost basis, or LCA boundaries.

Define the question, model, assumptions, inputs, domain, method, sources,
reference cases, outputs, claims, limitations, and checks. For a study, name
its study ID, intended result and use, and the compact case record to
preserve, under [analysis authority](../../references/workflow/analysis-sets.md#analysis-authority). Name a correctness
check where code correctness is at stake and the comparisons a result will be
reported against under the
[tolerance rule](../../references/workflow/numerical-testing.md#tolerances).
Set a plan's acceptance checks and stops at the
[materiality scale](../../references/workflow/numerical-testing.md#fitness-for-purpose), never at an agent-chosen epsilon. For
candidate models, follow
[Model adoption and comparison](../../references/workflow/scientific-method.md#model-adoption-and-comparison).
Preserve a physical finding that meets the
[fix-before-negative rule](../../references/workflow/failure-triage.md#fix-before-a-negative-disposition).
Trace each changed responsibility from public input
through mapping, numerical owner, result, failure, and output; restore accepted
ownership and failure meaning in the same issue.

Apply the shared [decision-frontier rule](../../references/workflow/operating-model.md#decision-frontier-handoff-and-reference-reuse) to question, method, scope, and
checks before Build; settled Design proceeds under authority without ritual
gate.

## Choose the work plan shape

Select the experiment plan, tool plan, or opt-in quick feasibility probe, its
contents, and its effort evidence under
[work plan shapes](../../references/workflow/scientific-method.md#choose-the-work-plan-shape).

## Pre-Build review

Under `gated` [workflow rigor](../../references/workflow/operating-model.md#workflow-rigor)
or when the user requests it, invoke `pse:review` for an independent
design-readiness checkpoint against the proposed plan; under `advisory`,
continue to Build once the user accepts the plan. Review owns the readiness criteria and returns **Ready**,
**Revise**, or **Block**. Design resolves required findings and records one
concise disposition; when the checkpoint runs, only **Ready** permits Build. Reuse still-valid evidence
and refresh only conclusions affected by a material correction.

Activate [github-and-git](../../references/workflow/github-and-git.md) for plan
publication. When a tracker exists, publish the complete accepted plan through
the origin host's tracker and read it back before Build. When none exists, use
the reference's no-tracker handoff. Publish only with authority.
