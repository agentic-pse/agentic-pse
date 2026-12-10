---
name: audit
description: "Audit scientific repos and owner history read-only: ceremony, duplicated values, misplaced records, unsourced names, untraced limits. Use when asked \"what can I delete\", \"audit this repo\", or \"find hard-coded tolerances\". Support goes to review; writing to prose."
metadata:
  pse-kind: "supporting"
  pse-family: "supporting"
  pse-tags: "audit"
  pse-routing:
    direct: [operating-model, BANNED, practice-audit]
    conditional: [analysis-sets, retrospective, numerical-testing, streamlining]
---

# Audit PSE practice

Read first: [operating-model](../../references/workflow/operating-model.md), [BANNED](../../kit/BANNED.md),
and [practice-audit](../../references/workflow/practice-audit.md), which owns the
hunt list, limit tracing, and report format.
When inspecting limits, read [Tolerances](../../references/workflow/numerical-testing.md#tolerances), the sole limit-origin rule owner.

For a requested session retrospective, read [retrospective](../../references/workflow/retrospective.md)
and use its science categories alongside any engineering retrospective notes.
For a requested cross-session or owner-history audit, follow
[Cross-session history audit](../../references/workflow/retrospective.md#cross-session-history-audit)
and use that section’s report, without cleanup removal estimates. Report
candidates only; change nothing until the user picks one.

For an ordinary audit, inspect the requested repository or folder read-only. This is a PSE-practice
audit, not scientific Review: judge whether the work stays centered on the
question, model, method, calculation, retained values, numerical behavior, and
interpretation. Do not grade scientific truth or apply edits.
Use [streamlining](../../references/workflow/streamlining.md) for consolidation
or cleanup that traces back from deliverables, and its
[symptom measures](../../references/workflow/streamlining.md#measure-streamlining-symptoms)
where they apply. When [`analyses/authority.json`](../../references/workflow/analysis-sets.md#analysis-authority) exists, start from it
to report readerless live files, duplicate ownership, and archived copies left
in the live tree, as the [hunt list](../../references/workflow/practice-audit.md#hunt-list) says.

Inspect active source, tests, instructions, configuration, analyses, and documentation. Skip vendored, generated, cache, and historical result archives
unless the user includes them. Use `rg`, file and row counts, callers, and Git
history when ownership or origin is unclear. Project vocabulary belongs in
root `GLOSSARY.md` or the glossaries linked by `GLOSSARY-MAP.md`,
not glossary tables in the scientific context. Scoped or exception-bearing
writing rules belong in `CONTEXT.md` under `## Prose avoid rules`.
Inspect `Source:` lines; missing or `sourceless` sources remain findings. Shared glossary files are not duplicate PSE records to remove.

Work through the [hunt list](../../references/workflow/practice-audit.md#hunt-list),
[trace numerical limits](../../references/workflow/practice-audit.md#trace-numerical-limits),
and [report](../../references/workflow/practice-audit.md#report) with its tags,
one-line formats, closing statements, and `pse:design` handoff.
