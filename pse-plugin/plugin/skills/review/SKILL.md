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
    conditional: [code-surface-review, scientific-method, numerical-testing, failure-triage, flowsheets, thermodynamics-and-properties, estimation-and-surrogates, dynamics-and-tea, scientific-writing, manuscript-review, manuscript-checkpoint, analysis-sets, dependent-scientific-changes, slide-decks, retrospective, tutorials-and-notebooks]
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
For a requested writing retrospective, read [retrospective](../../references/workflow/retrospective.md).
For tutorials and executable notebooks, activate
[tutorials-and-notebooks](../../references/visualize/tutorials-and-notebooks.md).

Review is independent of the two execution phases and occurs at two moments.
Use a fresh reviewer for design readiness before Build, when
[workflow rigor](../../references/workflow/operating-model.md#workflow-rigor)
is `gated` or the user requests it, and a separate fresh reviewer for
delivered acceptance. Neither reviewer authored the material it
checks. Follow the [manuscript structure review](../../references/workflow/manuscript-review.md#manuscript-structure-review)
where it specifies independent review jobs. Who reviews, and with
which tools, is the user's choice.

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

For manuscripts and decks, the Result lens owns scientific claim support,
display and value accuracy against retained files, and
[manuscript reference coverage](../../references/workflow/manuscript-checkpoint.md#manuscript-reference-coverage)
(running `python3 <plugin>/scripts/sources/verify_citations.py <references.bib>` to verify BibTeX metadata and retractions without Zotero Companion),
reading applicable [standing decisions](../../references/workflow/manuscript-review.md#standing-editorial-decisions)
where they scope claims or displays. Apply
[methods reproducibility](../../references/workflow/scientific-writing.md#methods-reproducibility),
the [evidence guard](../../references/workflow/scientific-writing.md#evidence-guard),
[comparison reconciliation](../../references/workflow/manuscript-checkpoint.md#comparison-reconciliation),
and the [display read](../../references/workflow/scientific-writing.md#shared-article-requirements).
Hold manuscript findings to the
[materiality of manuscript findings](../../references/workflow/manuscript-review.md#materiality-of-manuscript-findings),
which keeps stylistic nitpicks and repeated scope qualifiers from blocking a supported manuscript.
For an internal referee assignment, use the [round procedure](../../references/workflow/manuscript-review.md#internal-referee-rounds).
For decks, verify plotted quantities, reported numbers, and required scientific limits against retained results and
[slide-decks](../../references/visualize/slide-decks.md); writing quality, editorial compliance, and story-spine checks belong to `pse:prose`.
For source, figure, and deck identifier advisories, follow the shared
[reader-facing identifier check](../../references/workflow/manuscript-review.md#reader-facing-identifiers).
