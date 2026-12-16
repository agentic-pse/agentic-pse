# PSE glossary

This is the core glossary for conversations, questions,
issues, source files, figures, notebooks, manuscripts, and review reports.
Project-specific `GLOSSARY.md` files may add domain terms, but they should not
repurpose the workflow and tool terms below without an explicit decision.
Root `GLOSSARY.md` owns project vocabulary; an existing `GLOSSARY-MAP.md` links
additional glossaries. The scientific context links to vocabulary and owns
scoped or exception-bearing writing rules under `## Prose avoid rules`.

## Use the glossary

- Use the canonical term below after it has been resolved.
- When a user or source uses an overloaded term, state the precise term you
  will use and ask only if the distinction changes the work.
- Preserve a quotation when exact wording matters, but use canonical language
  in the surrounding explanation and durable record.
- Add a new term here only after the plugin-wide meaning is settled. Record
  project-only terms in the project's `GLOSSARY.md` instead, using the
  [project glossary format](scientific-projects.md).

## Workflow and tools

**Workflow stage**:
One step in the agent path: `setup`, `research`, `diagnose`, `design`, `build`,
`analyze`, or `review` (plus `pse-visualize:write` when installed; otherwise direct deliverable authoring from accepted evidence).
_Avoid_: “context” as a phase name or tool when referring to a stage.

**Supporting tool**:
A capability invoked by a workflow stage and normally returning evidence or
files to that stage. Core tools include `audit`, `data`, and the six skills in the
[IDAES pack](../idaes/ecosystem-overview.md#skill-routing-map). Companion
plugins add visualization, prose-inspection, and source tools when installed.
_Avoid_: workflow stage or an extra step in the agent path.

**Skill family**:
The primary discovery group shown in the skill picker: Workflow, Supporting, or
Ecosystem (companion plugins add Sources and Visualize when installed). Route
tags may overlap; they do not create more workflow stages.

**Starting stage**:
The workflow stage where the task enters the agent path. Use this in
user-facing explanations.
_Avoid_: front door or entrypoint in user-facing prose. `entrypoint` is
reserved for technical skill metadata and design discussion.

**Continuation**:
Moving to the next relevant workflow stage, or returning to the stage that
owns a correction after a supporting tool or review.
_Avoid_: implying that every stage is mandatory or that a tool creates a new
stage.

**Review verdict**:
Independent reviewer advice using `Ready`, `Revise`, or `Block` for design
readiness and `Supported`, `Not supported`, or `pending` for delivered results
and capabilities within their stated use and limitations. A `Supported` verdict
is not universal certification or investigator promotion.

## Scientific work

**Scientific question**:
The decision, comparison, or explanation the work is intended to answer.

**Reference case**:
An independent known value, relation, analytic solution, accepted experiment,
standard, or justified baseline used for comparison.
_Avoid_: oracle by itself in user-facing prose; write `independent reference
case` and use `oracle` only when the testing literature or code requires it.

**Observation**:
A measured, reported, or digitized value retained with its source and
uncertainty. Use `data` for a collection of observations or other retained
values.

**Fitted relationship**:
A model or curve estimated from observations. Plot it as a line when the
figure represents a continuous relationship; plot observations as points.

**Scientific claim**:
A statement supported by identified evidence under stated conditions and
bounded by its limitations.

**Interpretation**:
What the evidence suggests, including competing explanations and what it does
not establish.

**Regression analysis**:
Statistical estimation of a relationship or parameters from observations. Use
“regression” for this scientific meaning, not for a software previous-failure
check.

**Persistent behavior check**:
A repository check retained to expose a distinct loss of scientific or
user-facing tool behavior. A check for one previously demonstrated defect may
be called a previous-failure check.
_Avoid_: “regression test” in PSE prose.

**PSE audit**:
A read-only inspection for generic software-engineering ceremony that displaces
scientific questions, methods, numerical work, and interpretation, and for
numerical limits without traced origins. It does not judge scientific truth
or replace Review.

**Provenance**:
The recorded origin, transformation, and identity of a source, input, result,
or figure value.

**Analysis set**:
The retained inputs, scripts, results, figures, and interpretation
for one coherent scientific question.
