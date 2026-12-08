# Setup reconciliation and optional integrations

Load this reference for existing scientific records, reconciliation, vocabulary,
tracker reconciliation, or requested hooks. Preserve accepted setup and revise
only the unresolved subset. Confirm `analysis` or `tool` on reconciliation runs;
continuing handoffs inherit an answer. Use
[scientific-projects](scientific-projects.md) for record ownership, and
[PSE and companion skills](#pse-and-companion-skills) when installed engineering skills overlap.

## Preview and apply

Run scripts as `python3 <plugin>/scripts/workflow/<script>`, where `<plugin>` is
the installed plugin root holding `skills/` (`pse-plugin/plugin` in a source
checkout).

`setup_scientific_project.py --repo <root> --check-routing` and `--reconcile`
produce a read-only preview of roles, glossaries, and records to create; add
`--role analysis` or `--role tool` for a confirmed preview. Nothing is written
until the command is rerun with `--approve --role <role>`. Supply the confirmed
`--agent-role "<discipline and specialization>"`, `--responsibilities
"<paragraph>"`, and `--source-data-adoption <none|zotero|project-data>` on
application. Omitted choices preserve existing records.

Fresh preparation writes the populated core `docs/scientific/README.md` and
`docs/scientific/CONTEXT.md` and generates the role-first `AGENTS.md` PSE
Protocol block. The scientific context owns the question, intended use,
owners, `repository role: analysis | tool`, and `agent role: <discipline and
specialization>` with responsibilities. Preserve other root guidance. Create no
parser, configuration file, or duplicate preference in `CONTEXT.md`. Preflight checks symlink and
destination safety before the first write and verifies both readable core files
and the final protocol block.

Optional formulation, methods, evidence, decisions, and writing records are
Markdown selections offered in one multi-select input when available; pass names
as comma-separated `--optional` values (`formulation`, `methods`, `evidence`,
`decisions`, `writing`, `writing-rules`) to scaffold absent files without
overwriting existing ones. Manuscript LaTeX and bibliography belong under
`docs/scientific/latex/` when writing is selected. New analysis sets use
`analyses/<short-id>/{inputs,scripts,results,figures}`; Setup leaves existing
analysis files and sites in place.

## Vocabulary and managed guidance

Root `GLOSSARY.md` and `GLOSSARY-MAP.md` have independent ownership. Setup reads
existing glossaries to report `sourceless` terms and adds the vocabulary pointer
to `docs/scientific/CONTEXT.md` when root `GLOSSARY.md` is present, without
creating, moving, or modifying glossary files. Project-specific avoid rules with
their own scope or exceptions live in `docs/scientific/CONTEXT.md` under
`## Prose avoid rules` and are preserved untouched during reconciliation. See
[scientific-projects](scientific-projects.md) for glossary and prose-rule syntax.

Audit root `AGENTS.md` for exactly one managed PSE Protocol section between
`<!-- PSE:BEGIN PROTOCOL -->` and `<!-- PSE:END PROTOCOL -->`, after the title.
Its first instruction is the confirmed agent role, followed by the repository
role and working instructions. Generate it from `docs/scientific/CONTEXT.md`;
never hand-edit it or keep a second copy. `--check-routing` reports missing,
stale, or malformed blocks, missing roles, and the exact proposed repair.
Approved application updates stale blocks, replaces a legacy `CSE` block in place,
or replaces a legacy pointer paragraph while preserving all other guidance. Duplicate or unmatched markers require manual
reconciliation, never a guessed overwrite. Show drift as a diff and regenerate
from retained scientific context unless the investigator supplies a new
decision.

## Tracker and source adoption

For a repository with a tracker, follow
[tracker selection and milestones](github-and-git.md). On each Setup run, read
all milestones and open issues, preview exact milestone renames, merges, missing
descriptions, title-prefix removals, and a proposed milestone for each
unassigned issue or issue in a milestone being merged away. Apply only the
approved subset and read it back. When there is no tracker, use that reference's
conversation handoff; create no replacement store.

Use `pse:zotero` or `pse:data` after checking capabilities when source authority
or lineage is unresolved. With adoption `zotero` and Companion capability
`project-libraries-v1`, follow the
[project library](../sources/zotero-companion.md#project-library) instructions:
show `project-register` preview for an existing collection or a new one under
the root, then apply only after approval. Write personal terminology, Companion
state, or remote records only after their required approval.

## Optional Snakemake adoption

Configure Snakemake strictly on opt-in: only when the repository already uses
a `Snakefile` or the investigator asks for Snakemake. Read
[Snakemake](snakemake.md) when selected and record the choice.

## Upstream open-source fork (non-invasive mode)

When working in a fork of an upstream open-source repository (such as
`idaes-pse`) where `AGENTS.md` and `docs/scientific/` must never be committed,
run reconciliation with `--fork-local`. Setup first lists root `AGENTS.md`,
`docs/scientific/`, and repository hook configurations in `.git/info/exclude`,
then writes the records, so `git status` stays clean and no PSE file can enter
an upstream branch. It stops before any write when upstream already tracks
`AGENTS.md` or a `docs/scientific/` file, and leaves other tracked paths such
as `CLAUDE.md` unchanged and unexcluded; install hooks at user level when a
hook configuration is tracked. Follow upstream branch, test, and pull-request
conventions and the [upstream PR preflight](github-and-git.md#upstream-pr-preflight).

## Refresh an existing project

Use one preview-then-apply pass after a plugin update or when sweeping setup
drift in an existing PSE repository:

1. Run the read-only checks:
   - `python3 <plugin>/scripts/workflow/setup_scientific_project.py --repo <root> --refresh`
     (add `--json` for structured output),
   - `python3 <plugin>/scripts/workflow/check_readiness.py`, and
   - `python3 <plugin>/scripts/workflow/install_pse_hooks.py --diagnose --agent <host>
     --repo <root>`.
2. Present one concise drift summary to the investigator covering:
   - stale, missing, or malformed `AGENTS.md` managed PSE Protocol block,
   - missing or unwired `CLAUDE.md` `@AGENTS.md` import,
   - redundant tracked `AGENTS.md` or duplicate managed entries in `.git/info/exclude`,
   - confirmed empty repo-local `.codex/hooks.json`, `.claude/settings.json`, or
     `.agents/hooks.json` shells (distinct from files that hold other user settings),
   - unfilled `docs/scientific/CONTEXT.md` template stubs, empty glossary rows,
     duplicated `Retained source records` blocks, and obsolete Snakemake
     deferral boilerplate when no `Snakefile` exists (review items only; never
     blindly overwrite user prose), and
   - user-level hook runtime drift, retired PSE events (`SessionStart`,
     `SubagentStart`, `UserPromptSubmit`), or `statusMessage` drift from
     `--diagnose`.
3. On approval and a clean tracked Git working tree (`--refresh --approve`
   refuses dirty tracked files unless `--allow-dirty` is explicitly passed),
   apply the mechanical fixes with
   `python3 <plugin>/scripts/workflow/setup_scientific_project.py --repo <root> --refresh --approve`
   (add `--prune-empty-hooks` only when removing confirmed empty repo-local
   hook shells is approved). Apply any separately approved
   `docs/scientific/CONTEXT.md`, `CLAUDE.md`, or user-level hook refreshes.
   Leave historical records (ADRs, reviews, and archived manuscripts)
   untouched. Re-verify with `--check-routing` and `check_prose.py`.

## Requested hooks

In the material-choice round, diagnose the selected host and actual checkout:
`python3 <plugin>/scripts/workflow/install_pse_hooks.py --diagnose --agent <host> --repo <root>`,
where `<host>` is `claude`, `codex`, or `antigravity`.
Explain once what the [PSE Stop hook](../hosts/stop-hooks.md) checks;
installed files establish neither trust nor scientific truth. On explicit
opt-in, register it once per host at user level and move any existing
repository registration, as that reference's
[install steps](../hosts/stop-hooks.md#install-move-and-diagnose) say. Keep
existing hook configuration otherwise. A declined choice is not
failure; retain the managed protocol and do not re-ask unless host state
materially changes. Read the applicable [Claude Code](../hosts/claude.md),
[Codex](../hosts/codex.md), [Antigravity](../hosts/antigravity.md), or
[generic agent](../hosts/generic.md) host reference for installation, trust, diagnostics, and invocation.

## PSE and companion skills

PSE owns scientific questions, models, sources, data, numerical evidence,
analysis records, figures, manuscripts, and claims. Separately installed
engineering skills can support software work but are optional. When skill
names overlap across families, choose by subject: use PSE for scientific
questions, equations, numerical disagreements, retained evidence, and
scientific review, and use optional engineering skills for general software
implementation or refactoring.

Project vocabulary uses the [PSE project glossary format](scientific-projects.md)
in root `GLOSSARY.md` or glossaries linked by `GLOSSARY-MAP.md`. When another
installed skill family owns a repository's glossary files or maps, PSE reads
them and leaves their contents, relationships, and links intact.
