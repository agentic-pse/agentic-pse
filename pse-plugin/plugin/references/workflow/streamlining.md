# Streamlining scientific projects

## Keep the concepts the science needs

Compare parallel paths and name the differences that change the physics.
Express parameter or layout differences as data consumed by one implementation.
Keep distinct equations or methods explicit when the science requires them.
A shared path keeps later changes to the same mechanism in one place. Use
line counts as evidence of the change in surface and apply
[code-surface review](code-surface-review.md) to what remains.

## Characterize behavior before editing

Use the [published-result replay](numerical-testing.md#published-result-replay)
as the refactor gate. A baseline from the old path helps trace a discrepancy
to a specific change. Before proceeding with a gate miss, apply
[failure triage](failure-triage.md#triage-test-ci-and-run-failures).

## Restructure before extending

Consolidate the shared path before adding the feature it will carry. This
keeps the behavior-preserving change reviewable and gives the feature one
implementation.

## Trace backward from deliverables

Start with retained papers, decks, notebooks, tutorials, exports, and apps,
and with [`analyses/authority.json`](analysis-sets.md#analysis-authority)
when the repository has one: its `current` and `supporting` entries name the
files with a reader, and a tracked output it does not list is unowned.
Trace each to its inputs, calculations, and outputs. Check external callers
and stand-alone studies before proposing removal. Use file counts, import
paths, and definition sites to show what is shared or unreachable. A path
with no reader may still hold unique evidence. Apply
[reversible retirement](github-and-git.md#retire-work-reversibly) after
settling its disposition.

## Sequence by risk and dependency

A small deletion can remove the only copy of a result. Group work by what
can proceed now, what waits for overlapping work to merge, and what needs
an owner decision about scope or retained evidence. Use the
[decision frontier](operating-model.md#decision-frontier-handoff-and-reference-reuse)
for those decisions.

## Measure streamlining symptoms

An audit reports these measures where applicable to the inspected scope. Treat search
matches as candidates and record missing evidence as unresolved.

| Symptom | Measure |
|---|---|
| Parallel builders or paths | Diff paths and list the differences that change the physics |
| Undeclared degrees of freedom | Count existence probes, ad hoc model attributes, and case-name branches |
| Repeated values | Count definition sites per constant and flag conflicting values |
| Inverted dependencies | Count library imports of analysis scripts |
| Unreachable work | List and count files unreachable from retained deliverables |
| Superseded copies | List old, superseded, or legacy files and already-archived live copies |
| Unowned outputs | Count tracked outputs with no authority entry or two owners |
| Missing or wide bounds | Compare decision variable bounds with the tested window |
| Campaign cost | Project wall time from retained timings by family. Flag immaterial families |

## Checklist

- [Compare paths](#keep-the-concepts-the-science-needs), set up the
  [replay](#characterize-behavior-before-editing), and
  [restructure before extending](#restructure-before-extending).
- [Trace deliverables](#trace-backward-from-deliverables) and
  [sequence the cleanup](#sequence-by-risk-and-dependency).
- For flowsheets, check [degrees of freedom](flowsheets.md#degrees-of-freedom)
  and [campaign design](flowsheets.md#campaign-design).
- Minimize run time to the least work the decision needs under
  [run cost plausibility](failure-triage.md#run-cost-plausibility) and use
  the [effort evidence rule](scientific-method.md#choose-the-work-plan-shape).
- [Recompute selected claims](numerical-testing.md#independent-recomputation).
