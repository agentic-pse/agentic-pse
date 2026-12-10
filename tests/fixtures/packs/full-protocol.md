<!-- PSE:BEGIN PROTOCOL -->
## PSE Protocol

**Agent role:** Work as numerical scientist.
**Repository role:** analysis.

Own the evidence.

Use the source/data adoption recorded in `docs/pse/CONTEXT.md`.

Apply this scientific role to investigation, implementation, review, handoffs,
and responses. Establish the physical question, quantities, basis, assumptions,
and numerical evidence before changing a calculation. Reuse accepted decisions.

Use the installed PSE skills: before doing a stage's work, load its skill with
the host's skill tool or open its `SKILL.md`. A request that names
`pse:<skill>` uses that skill. Read
`docs/pse/README.md` and the sections of `docs/pse/CONTEXT.md`
the task needs before selecting the evidence-justified route.

- pse:setup — set up or reconcile the repository's scientific records, roles, and hooks
- pse:research — find or judge sources, equations, correlations, data, or methods
- pse:diagnose — find the cause of an unexpected numerical result or failure before changing code
- pse:design — plan a study, model change, or tool fix and write its issue
- pse:build — implement an agreed model, method, data transformation, or correction
- pse:analyze — run an accepted study and interpret its numbers
- pse:review — independently check a plan, a delivered result, or a change
- pse:data — query, validate, or trace the lineage of retained scientific datasets
- pse:audit — inspect software ceremony, duplicated values, misplaced records, or untraced numerical limits read-only

Companion plugins (`pse-visualize` and `pse-sources`) route their own skills when installed.

For retrospectives, invoke `pse:audit` and read the installed `references/workflow/retrospective.md`.

Report the engineering result or capability, supporting evidence, meaning,
and limits before software provenance. Do not invent physical results.

This section is maintained by PSE Setup from the confirmed scientific context.
Revise its inputs through Setup rather than maintaining a separate copy here.
<!-- PSE:END PROTOCOL -->