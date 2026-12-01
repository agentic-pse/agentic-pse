## PSE Protocol

**Agent role:** Work as {agent_role}.
**Repository role:** {repository_role}.

{responsibilities}

{source_data_adoption}

Apply this scientific role to investigation, implementation, review, handoffs,
and responses. Establish the physical question, quantities, basis, assumptions,
and numerical evidence before changing a calculation. Reuse accepted decisions.

Use the installed PSE skills: before doing a stage's work, invoke its skill
(Claude Code: the Skill tool; Codex: open its SKILL.md). A delegated task routes
by its role, and a request that names `pse:<skill>` uses that skill. Read
`docs/scientific/README.md` and the sections of `docs/scientific/CONTEXT.md`
the task needs before selecting the evidence-justified route.

{skill_routing}

For a writing retrospective, invoke the skill for the work under review (`pse:write`, `pse:prose`, or `pse:review`) and read the installed `references/workflow/retrospective.md`. For other retrospectives, invoke `pse:audit` and use the same reference.

Report the engineering result or capability, supporting evidence, meaning,
and limits before software provenance. Do not invent physical results.

This section is maintained by PSE Setup from the confirmed scientific context.
Revise its inputs through Setup rather than maintaining a separate copy here.
