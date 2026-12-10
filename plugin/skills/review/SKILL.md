---
name: review
description: "Independently check scientific design readiness (Ready, Revise, Block) or delivered numerical results and scientific code (Supported, Not supported). Use when reviewing scientific work or asked \"is this result supported\". Writing quality goes to prose."
metadata:
  pse-kind: "workflow"
  pse-family: "workflow"
  pse-order: "07"
  pse-tags: "workflow"
  pse-routing:
    direct: [operating-model, scientific-review]
    conditional: ["CONTRACT", code-surface-review, scientific-method, numerical-testing, failure-triage, flowsheets, thermodynamics-and-properties, estimation-and-surrogates, dynamics-and-tea, analysis-sets, dependent-scientific-changes, retrospective]
---

# Review scientific work

Read first: [operating-model](../../references/workflow/operating-model.md) and
[scientific-review](../../references/workflow/scientific-review.md), which owns the
readiness criteria, both delivered lenses, and [claim verdicts](../../references/workflow/scientific-review.md#claim-verdicts).
Activate [scientific-method](../../references/workflow/scientific-method.md) for disputed equations or validity
and its [model adoption and comparison rule](../../references/workflow/scientific-method.md#model-adoption-and-comparison) for model choices,
[numerical-testing](../../references/workflow/numerical-testing.md) for reference cases and its [tolerance rule](../../references/workflow/numerical-testing.md#tolerances) when a limit is in question,
[failure-triage](../../references/workflow/failure-triage.md) for incomplete cases or [test, CI, or run failures](../../references/workflow/failure-triage.md#triage-test-ci-and-run-failures),
[flowsheets](../../references/workflow/flowsheets.md) for process flowsheets, degrees of freedom, balances, or campaign claims, and
[dependent-scientific-changes](../../references/workflow/dependent-scientific-changes.md) for leaf dependencies.
Activate [thermodynamics-and-properties](../../references/workflow/thermodynamics-and-properties.md) for phase stability, thermodynamic consistency, or `ThermophysicalRecord` provenance;
[estimation-and-surrogates](../../references/workflow/estimation-and-surrogates.md) for identifiability, held-out splits, or full-order surrogate verification;
and [dynamics-and-tea](../../references/workflow/dynamics-and-tea.md) for DAE initialization, dynamic discretization, TEA cost basis, or LCA boundaries.
For a requested retrospective, read [retrospective](../../references/workflow/retrospective.md).

Review is independent of the two execution phases and occurs at two moments.
Use a fresh reviewer for design readiness before Build, when
[workflow rigor](../../references/workflow/operating-model.md#workflow-rigor)
is `gated` or the user requests it, and a separate fresh reviewer for
delivered acceptance. Neither reviewer authored the material it
checks. Who reviews, and with which tools, is the user's choice.

## Design readiness

Inspect the proposed plan against the
[design-readiness criteria](../../references/workflow/scientific-review.md#design-readiness)
and return **Ready**, **Revise**, or **Block** with the affected owner,
evidence, smallest correction, and checks to refresh.

## Delivered review

Read the exact delivered result or capability from the project's `CONTEXT.md`
default and confirm it from the work at hand. If the implementer requests the
review, use a separate read-only reviewer against the identified final commit or
frozen tree and explicit merge base. If no independent reviewer is available,
report the review as pending. Apply the
[Result lens](../../references/workflow/scientific-review.md#result-lens) to
retained results and the
[Capability lens](../../references/workflow/scientific-review.md#capability-lens)
to implementation, with [claim verdicts](../../references/workflow/scientific-review.md#claim-verdicts)
in both. Check the bound evidence, scientific scope, and failure and exclusion
denominators against the study's entry in [`analyses/authority.json`](../../references/workflow/analysis-sets.md#analysis-authority). For figures and table-only exceptions, activate the rule's owner,
[analysis-sets](../../references/workflow/analysis-sets.md); for the Capability
lens, activate [code-surface-review](../../references/workflow/code-surface-review.md).

For manuscripts, reports, tutorials, and decks, the Result lens owns scientific
claim support and display and value accuracy against retained files under the
[deliverable evidence rules](../../kit/CONTRACT.md#deliverable-evidence-rules)
([evidence guard](../../kit/CONTRACT.md#evidence-guard),
[methods reproducibility](../../kit/CONTRACT.md#methods-reproducibility),
[comparison reconciliation](../../kit/CONTRACT.md#comparison-reconciliation),
and [fitness for purpose](../../kit/CONTRACT.md#fitness-for-purpose)), reading
`docs/pse/writing/STYLE.md` ([shared records](../../kit/CONTRACT.md#records))
where standing decisions scope claims or displays. Hold claim findings to
[materiality of review findings](../../references/workflow/scientific-review.md#materiality-of-review-findings).
Route writing quality, manuscript structure review, internal referee rounds, standing editorial compliance, deck and tutorial pedagogy, and reader-facing identifier checks to `pse-visualize:prose` when installed (otherwise run `python3 <plugin>/kit/check_prose.py` and inspect `docs/pse/writing/STYLE.md` and claims directly).
Route bibliography metadata and retraction verification to `pse-sources:cite` or `pse-sources:zotero` when installed (otherwise report `"citation verification not run"`).
