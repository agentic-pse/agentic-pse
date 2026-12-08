---
name: review
description: "Independently check scientific design readiness (Ready, Revise, Block) or delivered numerical results and scientific code (Supported, Not supported). Use when reviewing scientific work or asked \"is this result supported\". Writing quality goes to prose."
metadata:
  pse-kind: "workflow"
  pse-family: "workflow"
  pse-order: "07"
  pse-tags: "workflow"
  pse-routing:
    direct: [operating-model]
    conditional: [code-surface-review, scientific-method, numerical-testing, failure-triage, flowsheets, thermodynamics-and-properties, estimation-and-surrogates, dynamics-and-tea, scientific-writing, manuscript-review, analysis-sets, dependent-scientific-changes, slide-decks]
---

# Review scientific work

Read first: [operating-model](../../references/workflow/operating-model.md).
Activate [scientific-method](../../references/workflow/scientific-method.md) for disputed equations or validity
and its [model adoption and comparison rule](../../references/workflow/scientific-method.md#model-adoption-and-comparison) for model choices,
[numerical-testing](../../references/workflow/numerical-testing.md) for reference cases and its [tolerance rule](../../references/workflow/numerical-testing.md#tolerances) when a limit is in question,
[failure-triage](../../references/workflow/failure-triage.md) for incomplete cases or [test, CI, or run failures](../../references/workflow/failure-triage.md#triage-test-ci-and-run-failures),
[flowsheets](../../references/workflow/flowsheets.md) for process flowsheets, degrees of freedom, balances, or campaign claims, and
[dependent-scientific-changes](../../references/workflow/dependent-scientific-changes.md) for leaf dependencies.
Activate [thermodynamics-and-properties](../../references/workflow/thermodynamics-and-properties.md) for phase stability, thermodynamic consistency, or `ThermophysicalRecord` provenance;
[estimation-and-surrogates](../../references/workflow/estimation-and-surrogates.md) for identifiability, held-out splits, or full-order surrogate verification;
and [dynamics-and-tea](../../references/workflow/dynamics-and-tea.md) for DAE initialization, dynamic discretization, TEA cost basis, or LCA boundaries.

Review is independent of the two execution phases and occurs at two moments.
Use a fresh reviewer for design readiness before Build and a separate fresh
reviewer for delivered acceptance. Neither reviewer authored the material it
checks. Follow the [manuscript structure review](../../references/workflow/manuscript-review.md#manuscript-structure-review)
where it specifies independent review jobs. Who reviews, and with
which tools, is the user's choice.

## Design readiness

Inspect the proposed plan and decisive evidence for scientific justification
and unnecessary complexity. Check the named numerical owner; question and
intended use; equations or method; inputs, units, domain,
and assumptions; independent reference case or falsifiable relation; metric,
tolerance origin, and named comparisons for agreement with data; runnable checks; failure meaning; provenance, uncertainty,
claim limits, complete changed surface, removal, and integration as applicable.
An instruction-only change uses observable routing and preservation checks, not
invented numerical targets. Return **Revise** for a plan or campaign whose run
time is far above the least work the decision needs, such as unjustified
Cartesian-product enumeration
([run cost plausibility](../../references/workflow/failure-triage.md#run-cost-plausibility)).
Return **Ready**, **Revise**, or **Block** with the
affected owner, evidence, smallest correction, and checks to refresh. Passing
tests, line accounting, or a smaller diff cannot replace scientific support.

## Delivered review

Read the exact delivered result or capability from the project's `CONTEXT.md`
default and confirm it from the work at hand. If the implementer requests the
review, use a separate read-only reviewer against the identified final commit or
frozen tree and explicit merge base. If no independent reviewer is available,
report the review as pending. Apply [claim verdicts](#claim-verdicts) in both
lenses.

**Result lens —** inspect the retained values, figures, and analysis records in
`analyses/<id>/`, including selected displays. Establish whether each claim
follows from the numbers, provenance, units, uncertainty, and intended-use limits. For figures and
table-only exceptions, activate the rule's owner, [analysis-sets](../../references/workflow/analysis-sets.md).
Flag as **disproportion**, named as false precision, bikeshedding, or
gold-plating, any stop, gate, rerun, or claim that rests on an
[immaterial difference](../../references/workflow/numerical-testing.md#fitness-for-purpose),
such as "not converged" from an objective tolerance while the parameters are
unchanged at their standard error; the correction is to delete it, move it to
the record, or state it once. Manuscript findings meet the same bar: apply the
[materiality of manuscript findings](../../references/workflow/manuscript-review.md#materiality-of-manuscript-findings),
which keeps stylistic nitpicks and repeated scope qualifiers from blocking a supported manuscript.

For manuscripts and decks, the Result lens owns scientific claim support,
display and value accuracy against retained files, and
[manuscript reference coverage](../../references/workflow/manuscript-review.md#manuscript-reference-coverage)
(running `python3 <plugin>/scripts/sources/verify_citations.py <references.bib>` to verify BibTeX metadata and retractions without Zotero Companion),
reading applicable [standing decisions](../../references/workflow/manuscript-review.md#standing-editorial-decisions)
where they scope claims or displays. Apply
[methods reproducibility](../../references/workflow/scientific-writing.md#methods-reproducibility),
the [evidence guard](../../references/workflow/scientific-writing.md#evidence-guard),
[comparison reconciliation](../../references/workflow/manuscript-review.md#comparison-reconciliation),
and the [display read](../../references/workflow/scientific-writing.md#shared-article-requirements).
For an internal referee assignment, use the [round procedure](../../references/workflow/manuscript-review.md#internal-referee-rounds).
For decks, verify plotted quantities, reported numbers, and required scientific limits against retained results and
[slide-decks](../../references/visualize/slide-decks.md); writing quality, editorial compliance, and story-spine checks belong to `pse:prose`.

**Capability lens —** inspect the final implementation tree, complete changed functions,
and direct callers and callees using [code-surface-review](../../references/workflow/code-surface-review.md). Check
that calculations stay with the accepted numerical owner; each result field
has a named meaning, producer, unit or basis, and availability rule; distinct fields do not reuse one value without identity evidence; and repeated constants,
limits, defaults, and tolerances use their existing scientific owner. Apply Build's
[result retention rule](../build/SKILL.md#result-retention) to every changed
path that produces, maps, or saves results, including refusals. Confirm
the accepted correctness check fails without the fix. When the diff adds, modifies,
or deletes tests, audit each one against
[retain, revise, or remove](../../references/workflow/numerical-testing.md#retain-revise-or-remove),
which sets the oracle for scientific and interface tests. List circular, non-falsifiable,
or bloated tests, and deletions that leave a risk uncovered, as required corrections. Passing tests or line accounting
cannot replace these checks.

Flag an unjustified ad-hoc bypass around existing infrastructure as a defect
under
[exhaust and extend, never bypass](../../references/workflow/code-surface-review.md#exhaust-and-extend-never-bypass).

### Claim verdicts

Give each claim or component its own verdict, with evidence, limitations,
required corrections, and the next stage. Record each applicable gate as
**pass**, **decisive miss**, or **unresolved**. Apply
[Tolerances](../../references/workflow/numerical-testing.md#tolerances) before
using a missed limit as evidence against a claim.

Use **Supported** where the evidence establishes the stated claim and
**Not supported** only where the evidence shows that claim fails. Mark a verdict
**pending** when unresolved evidence prevents a decision. Keep independently
supported claims visible and list wording-only changes as required corrections.
For a proposed negative numerical disposition, or a limit, narrowing, or
provisional label resting on a numerical non-result, apply
[failure-triage](../../references/workflow/failure-triage.md#fix-before-a-negative-disposition).

Review advises on the stated use. Follow the [investigator promotion procedure](../../references/workflow/operating-model.md#continuation-and-investigator-promotion)
for manuscript use. Optional hardening does not expand accepted scope. A correction invalidates
the affected final-tree conclusion and requires the complete applicable lens
again; preserve still-valid evidence.

For source, figure, and deck identifier advisories, follow the shared
[reader-facing identifier check](../../references/workflow/manuscript-review.md#reader-facing-identifiers).
