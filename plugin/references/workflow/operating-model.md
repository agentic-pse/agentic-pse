# Operating model

PSE owns the work from the invoked workflow stage or supporting tool to the
endpoint selected by the investigator. Public skills form one workflow spine;
supporting tools serve that spine and do not replace it.

## Smallest sufficient route

Use the smallest clear route that supports the scientific claim and reaches the
investigator's endpoint. Reuse an
existing skill, reference case, standard-library or native capability before
adding code, records, dependencies, or outputs. Keep evidence, validation,
provenance, uncertainty, failure meaning, and data safety when simplifying.

The two execution phases and independent Review checkpoints are:

```text
Research and design -- readiness Review --> Execute and deliver -- delivered Review --> endpoint
        ^                    | Revise/Block              | Claim needs work
        +--------------------+----------------------------+
```

Research and design contains Setup when needed, Research, Diagnose, and Design.
It loops until the question, equations, any correctness check, and the
comparisons a result will be reported against are settled; nothing is built
there. Execute and deliver contains Build, Analyze,
and authorized Write and delivery. These are ownership groupings, not a demand
to run every stage. Review independently checks design readiness before Build
and gives [claim verdicts](scientific-review.md#claim-verdicts) for
delivered results or capabilities. Audit and Prose are supporting
tools, not execution phases.

Direct tool requests return to the stage that owns the question or claim.

### Workflow rigor

**Ceremony matches the stakes:** `workflow rigor:` in the project's
`CONTEXT.md` selects `gated` or `advisory`. Under `gated`, and in a repository
that declares neither, Build waits for an independent **Ready** review and
Write uses a retained result only after investigator promotion of its reviewed
commit. Under `advisory`, Design's own correctness checks and comparisons
stand without a separate pre-Build readiness review, and a reviewed result
enters Write with its intended use and limits stated, without commit-level
promotion. Either mode keeps delivered Review of a reported claim, every
evidence gate, and file-level authority: the reported files are the `current`
entries of [`analyses/authority.json`](analysis-sets.md#analysis-authority),
and both modes resolve the same checked inventory; the user may request a
readiness review or promotion at any time. A lightweight setup should not
pay the ceremony a publication record needs.

All `pse:<skill>` skills are exposed by one plugin. Source skills supply
evidence, rendering skills consume retained values or supported claims, and
[Prose](../../skills/prose/SKILL.md) inspects scientific writing.
Inspect the requested external capability; never infer Zotero, corpus,
authentication, or renderer readiness from package presence, and never inspect
plugin caches. Any stage that finds a relevant paper missing from the project's
Zotero library adds it through `pse:zotero`
[acquisition](../sources/zotero-companion.md#writes-acquisition-and-bibliography)
without asking.

## Work across stages

Continue in the current task through the applicable stages. Dividing or
assigning that work belongs to the user and their host; PSE requires no
particular arrangement, roles, or records for it. Under any arrangement PSE
keeps its scientific stages, evidence gates, and acceptance; Design and Review
keep their safeguards; and a Review comes from someone who did not produce the
material.

Activate [github-and-git](github-and-git.md) for issue, branch, or delivery work.

For host-specific invocation, structured questions, instruction discovery,
installation, and diagnostics, read the applicable
[Claude Code](../hosts/claude.md), [Codex](../hosts/codex.md),
[Antigravity](../hosts/antigravity.md), or
[generic](../hosts/generic.md) host reference. The shared workflow depends on
none of them.

## Explore and Promote

Use **Explore** for disposable calculations, scratch notes, rejected methods,
and short-lived branches that compare formulations, methods, initializations,
or solver settings. Explore also covers an opt-in **Quick Feasibility Probe**
— a minimal solver, equation-of-state, or flowsheet initialization check run
before investing in a full study design. Write Explore and probe outputs to
the ignored `.pse-runs/<study>/<run>/` scratch, which is their exploratory
stamp; Explore supports no accepted claim, confirmatory citation, persistent
test, or durable analysis record. Remove rejected implementations and
disposable checks when the question is answered.

Use **Promote** when a selected formulation, method, result, record, or test
becomes durable. Promotion requires the applicable Design, Build, Analyze,
and delivered Review evidence. A promoted result moves only its selected
evidence from `.pse-runs/` into the tracked study root and its
[authority entry](analysis-sets.md#analysis-authority). A persistent
repository test is Promote work even when it began as an exploratory check.
Explore and Promote are evidence boundaries, not additional workflow stages.

## Instruction strengths

- **Must — invariant:** preserve authority, scientific validity, provenance,
  units, uncertainty, failure meaning, review boundaries, and
  approved remote or destructive-operation controls.
- **Should — default:** use the stated route, review method, output format,
  rendering backend, and verification depth unless repository evidence or
  intended use supports an equivalent route with the same safeguards.
- **May — option:** add specialist tools, reviewers, records, bibliography
  operations, formats, or extended analyses when the question or repository
  requires them.

## Decision frontier, handoff, and reference reuse

Each skill's frontmatter declares a small `pse-routing.direct` reference list
and named `pse-routing.conditional` identifiers. The skill body states the
trigger for every conditional identifier. Read only the direct list on entry,
then activate a conditional reference when its trigger is present. Prefer the
section that owns the decision over a whole-file read.

At every Setup, Research, Diagnose, or Design entry, finish all currently
authorized independent inspection before presenting questions. Inspect
discoverable repository guidance, scientific context, equations, results, and
Git state yourself. Present the complete currently answerable consequential
choices together, with recommendations and enough scientific context to decide,
using native structured input for bounded choices; split questions only for a
real tool limit or dependency. Ask only when an answer changes scientific
meaning, scope, method, evidence, authority, or the next action. If no material
choice remains, continue without a ritual question. Obtain confirmation before
a nontrivial mutation unless the request already grants that authority.

If an option sets a numerical gate, state its origin in the option text.
Never bring the owner a choice whose options differ by less than the
[materiality scale](numerical-testing.md#fitness-for-purpose): choose, report
the difference in one line, and continue.

Before the first scientific write, state the selected starting stage and one
sentence explaining why it owns the unresolved question. Use approved defaults
and recorded assumptions for bounded experiments; stop only when a missing
decision would make the result undefined, unsafe, or unauthorized.

When a question pauses the interface, pause only the affected route, retain
independent findings, and resume that route from the answer. Do not promise
simultaneous work while waiting, reopen settled facts, or invent questions. An
internal PSE handoff inherits the confirmed question, assumptions, repository
role, scope, endpoint, authority, and choices. Ask only delta questions
justified by new evidence or a new decision. It must not reread an unchanged
shared reference merely because the receiving skill links it. Reread when the
relevant decision changed, conversation compaction made the rule unavailable, the
reference changed, or the next stage needs an unused section. This reuse is
local to one task; each readiness or delivered reviewer independently loads the
references needed for its assigned risk lens.

Specialist handoffs inherit units or basis, uncertainty, provenance, authority,
claim limits, and approval state. Source skills return exact evidence and QA
state without judging the claim. Rendering skills return exact sources, commands,
outputs, same-source comparisons, visual checks, and limitations without running
the scientific model. Every material output returns to Review.

### Story and Structure Gate

**Approve the deck spine before drafting slides:** drafting a full deck before
confirming audience, scope, and narrative order causes avoidable rewrites.
Before drafting a new deck or structurally revising one, inspect the request,
source, and project decisions, then settle these four questions together,
asking only for material answers the record leaves open:

1. Who is the audience, and will they see a live talk, use the deck for
   committee Q&A, or read it on their own?
2. What is the talk time or slide budget, and what belongs in the main deck
   versus the Q&A backup?
3. What one thesis, engineering decision, or finding should the audience take
   away?
4. Which output and viewer must the deck work in, such as a Beamer PDF, a
   Quarto presentation, or an editable PowerPoint for Teams?

Return an ordered Story Spine (see
[slide-decks](../visualize/slide-decks.md#tier-2--story-spine-and-multi-deck-hygiene))
with a proposed title and one-line takeaway for each main slide, plus the
topics in any separately built backup. Ask “Do the slide order and takeaways
carry the thesis, or should any slide be added, moved, or cut?” Wait for
explicit approval before drafting full slides. An approved handoff carries the
brief and spine forward; reuse an already approved spine and ask again only
when the audience, scope, central claim, or argument order changes materially.

A local typo, overflow fix, figure replacement that preserves the takeaway, or
render-only invocation bypasses the interview and approval. A single-slide
change to the central conclusion or argument counts as structural. For new or
substantially reorganized technical reports, Write applies the same
decision-frontier rule to the reader, decision, bounds, form, and proposed
report outline. Manuscripts retain their existing
[structure review](manuscript-review.md#manuscript-structure-review).

## Continuation and investigator promotion

Continue through the stages needed for the selected endpoint. Stop for a
material decision, missing authority, unavailable required input or tool, unsafe
Git state, or an unresolved scientific contradiction. A numerical difference
warrants a stop only when it changes a result. Report the evidence,
limitation, and smallest next decision.

A missing external capability is a capability limitation, not a scientific
failure. When a source or rendering capability is required, name the missing
executable, corpus, authentication, or renderer and give the setup step needed.
If a required renderer executable is unavailable, finish independent work and
stop before making an unsupported claim.

Analyze retains useful method-specific results and summarizes them in chat.
Delivered Review inspects the retained values, figures, and analysis records.
A delivered Supported verdict is bounded to the stated use and domain, and material changes to
the result, figure, method, or interpretation require Review again.

Before Write uses any retained result in a manuscript, send it to Review if
it lacks delivered review for the intended use. Under `gated`
[workflow rigor](#workflow-rigor), obtain native investigator
confirmation to promote the reviewed result's exact commit, intended use, and
limitations. Apply the same review and promotion to exclusions and non-results
that define a denominator, justify a choice, or explain a missing point. Ask
about each numerical non-result separately from the limitations. Under
`gated`, record the confirmed promotion as the `current` entry's review
locator, intended use, and fingerprint in
[`analyses/authority.json`](analysis-sets.md#analysis-authority); under
`advisory`, delivered Review records the selected files there in the same
change. That inventory is the only promotion state: no other status file,
decision record, or lifecycle database.

## Result retention

**A failed check marks a result, never deletes it:** record convergence, physical acceptance, derivative availability, and covariance
availability as separate fields where applicable. Persist each computed
result with its check outcomes, regardless of acceptance. A failed check or
unavailable output form leaves other valid values, diagnostics, and persisted
forms intact. On refusal, carry the cause and any valid partial values. A deleted
failure hides what the method could not do.

**Retention is not authority:** a retained run, whether in `.pse-runs/`, a
`supporting` entry, or an archive, stays auditable without becoming reportable.
Only `current` entries back a reported claim, and they keep the failures and
exclusions that shape it.

## Language and repository boundaries

Activate the plugin-wide [terminology](terminology.md) and [BANNED](../../kit/BANNED.md)
for durable PSE-authored scientific prose,
issues, figures, notebooks, manuscripts, and review records. Routine inspection,
questions, commands, and terse progress updates need not load the
full language references unless they create durable prose or the relevant rule
is in question.

Keep PSE self-contained. Never substitute a generic workflow family. Separate
where work runs from where changes are tracked: a private Git remote, issue,
pull request, or branch rule does not imply public users, deployment,
compatibility support, or release work. Preserve repository and user authority
for all remote and destructive actions.
