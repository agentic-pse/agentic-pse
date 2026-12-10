# Scientific review criteria

This reference owns what an independent `pse:review` inspects and how it states
verdicts. A readiness review checks a plan before Build; a delivered review
checks a result or capability under the Result or Capability lens.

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
([run cost plausibility](failure-triage.md#run-cost-plausibility)).
Return **Ready**, **Revise**, or **Block** with the
affected owner, evidence, smallest correction, and checks to refresh. Passing
tests, line accounting, or a smaller diff cannot replace scientific support.

## Result lens

Inspect the retained values, figures, and analysis records in
`analyses/<id>/`, including selected displays. Establish whether each claim
follows from the numbers, provenance, units, uncertainty, and intended-use limits.
Flag as **disproportion**, named as false precision, bikeshedding, or
gold-plating, any stop, gate, rerun, or claim that rests on an
[immaterial difference](numerical-testing.md#fitness-for-purpose),
such as "not converged" from an objective tolerance while the parameters are
unchanged at their standard error; the correction is to delete it, move it to
the record, or state it once.

## Capability lens

Inspect the final implementation tree, complete changed functions,
and direct callers and callees using [code-surface-review](code-surface-review.md). Check
that calculations stay with the accepted numerical owner; each result field
has a named meaning, producer, unit or basis, and availability rule; distinct fields do not reuse one value without identity evidence; and repeated constants,
limits, defaults, and tolerances use their existing scientific owner. Apply the
[result retention rule](operating-model.md#result-retention) to every changed
path that produces, maps, or saves results, including refusals. Confirm
the accepted correctness check fails without the fix. When the diff adds, modifies,
or deletes tests, audit each one against
[retain, revise, or remove](numerical-testing.md#retain-revise-or-remove),
which sets the oracle for scientific and interface tests. List circular, non-falsifiable,
or bloated tests, and deletions that leave a risk uncovered, as required corrections. Passing tests or line accounting
cannot replace these checks.

Flag an unjustified ad-hoc bypass around existing infrastructure as a defect
under
[exhaust and extend, never bypass](code-surface-review.md#exhaust-and-extend-never-bypass).

## Claim verdicts

Give each claim or component its own verdict, with evidence, limitations,
required corrections, and the next stage. Record each applicable gate as
**pass**, **decisive miss**, or **unresolved**. Apply
[Tolerances](numerical-testing.md#tolerances) before
using a missed limit as evidence against a claim.

Use **Supported** where the evidence establishes the stated claim and
**Not supported** only where the evidence shows that claim fails. Mark a verdict
**pending** when unresolved evidence prevents a decision. Keep independently
supported claims visible and list wording-only changes as required corrections.
For a proposed negative numerical disposition, or a limit, narrowing, or
provisional label resting on a numerical non-result, apply
[failure-triage](failure-triage.md#fix-before-a-negative-disposition).

Review advises on the stated use. Follow the [investigator promotion procedure](operating-model.md#continuation-and-investigator-promotion)
for manuscript use. Optional hardening does not expand accepted scope. A correction invalidates
the affected final-tree conclusion and requires the complete applicable lens
again; preserve still-valid evidence.

### Materiality of review findings

**A finding must change something a claim or caller relies on:** [fitness for purpose](numerical-testing.md#fitness-for-purpose) applies to review findings as it does to numbers. A finding justifies **Revise** or **Not supported** only when it changes scientific truth, reproducibility, a claim boundary, or physical or numerical validity, and names which. Omit stylistic preferences or list them once as non-blocking, and do not demand repeated defensive scope qualifiers once a bound is stated cleanly in Scope or Methods unless the claim read in place would be false without it. When no material finding remains, return the clean **Supported** or **Ready** verdict.
