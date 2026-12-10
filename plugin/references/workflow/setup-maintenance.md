# Setup reconciliation and optional integrations

Load this reference for existing scientific records, reconciliation, vocabulary,
footprints, pack changes, records migration, or requested hooks. Preserve
accepted setup and revise only the unresolved subset. Confirm `analysis`,
`tool`, or `hybrid` on reconciliation runs; continuing handoffs inherit an
answer. Use
[scientific-projects](scientific-projects.md) for record ownership, and
[PSE and companion skills](#pse-and-companion-skills) when installed engineering skills overlap.

## Preview and apply

Run scripts as `python3 <plugin>/scripts/workflow/<script>`, where `<plugin>` is
the installed plugin root holding `skills/` (`plugin` in a source
checkout).

`setup_scientific_project.py --repo <root> --detect` prints read-only JSON:
remotes and known ecosystem organizations (`IDAES`, `prommis`, `watertap-org`,
`project-pareto`), whether `AGENTS.md` is tracked, PR templates and whether
they require LLM-use disclosure, Python stack dependencies, notebooks, LaTeX,
and Quarto files, existing records directories, the OS, installed `prommis-*`
skills, `recommended_footprint`, `recommended_packs`, and `recommended_plugins`.

`--check-routing` and `--reconcile` produce a read-only preview of roles,
settings, glossaries, and records to create; add `--role analysis|tool|hybrid`
for a confirmed preview. Nothing is written until the command is rerun with
`--approve --role <role>`. On application, supply any confirmed
`--agent-role "<discipline and specialization>"`, `--responsibilities
"<paragraph>"`, `--source-data-adoption <none|zotero|project-data>`,
`--packs <csv>`, `--include-skills <csv>`, `--exclude-skills <csv>`,
`--workflow-rigor <advisory|gated>`, `--prose-gate <off|advisory|block>`, and
`--instruction-targets <csv>`. Omitted choices preserve existing records; an
empty `--packs ""` removes the line.

Fresh preparation writes the populated core `docs/pse/README.md` and
`docs/pse/CONTEXT.md` with `workflow rigor: advisory`, and generates the
`AGENTS.md` PSE Protocol block. The scientific context owns the question,
intended use, owners, `repository role: analysis | tool | hybrid`, the optional
`agent role:` with responsibilities, and the optional settings under
`## PSE settings` described in [scientific-projects](scientific-projects.md).
Preserve other root guidance. Preflight checks symlink and destination safety
before the first write and verifies both readable core files and the final
protocol block.

`--instruction-targets` chooses host files: `agents` (root `AGENTS.md`, always
written with any other target), `claude` (`CLAUDE.md` importing `@AGENTS.md`),
`copilot` (`.github/copilot-instructions.md`), `cursor`
(`.cursor/rules/pse.mdc`), `gemini` (`GEMINI.md`), or `none`. The non-`AGENTS.md`
files are thin pointers to `AGENTS.md`; an existing file keeps its guidance and
gains only the pointer. `none` is recorded as `instruction targets: none` under
`## PSE settings`, so routing checks, refresh, and the Stop hook do not report
the absent block or `CLAUDE.md` import as drift; naming any file on a later
`--reconcile` removes the line.

## Footprints

**Write only what the repository's owners accept:** a footprint decides what
Setup may write.

- `skills-only` writes no file and no `.git/info/exclude` entry; `git status`
  stays unchanged. It is the default recommendation for shared or upstream
  repositories. PSE skills still work from the user-level install.
- `local` (`--footprint local`, alias `--fork-local`) first lists the records
  directory, `CLAUDE.md`, hook configurations, and every chosen instruction
  file in `.git/info/exclude`, then writes. It stops before any write when
  upstream already tracks a file Setup would write or a records file.
- `committed` writes tracked records and instruction files; the recommendation
  for standalone or personal repositories.

Switching to `skills-only` never deletes existing `docs/pse/` or
`docs/scientific/` records. Changing packs reruns
`install.py --layout flat --packs <list>` for the installed skills and
`--reconcile --approve --packs <list>` for the recorded line and its
`AGENTS.md` block.

Optional formulation, methods, evidence, decisions, and writing records are
Markdown selections offered in one multi-select input when available; pass names
as comma-separated `--optional` values (`formulation`, `methods`, `evidence`,
`decisions`, `writing`) to scaffold absent files without
overwriting existing ones. Manuscript LaTeX and bibliography belong under
`docs/pse/latex/` when writing is selected. New analysis sets use
`analyses/<short-id>/{inputs,scripts,results,figures}`; Setup leaves existing
analysis files and sites in place.

### Analysis authority preview

**Setup reports authority; it never assigns it:** `--detect` and `--refresh`
add a read-only `analysis_authority` summary. It runs the
[authority check](analysis-sets.md#analysis-authority) on the committed tree,
lists its findings as drift, and previews enrollment by listing tracked
`analyses/<study>/` folders that `analyses/authority.json` does not name.
Setup never creates or edits the inventory, moves analysis files, or guesses a
tier; the study owner enrolls a study when its result is promoted. The advice
follows the footprint: `committed` repositories enroll on the next promotion;
`local` and `skills-only` repositories enroll only when the owners accept a
tracked inventory, because upstream would see it.

## Vocabulary and managed guidance

Root `GLOSSARY.md` and `GLOSSARY-MAP.md` have independent ownership. Setup reads
existing glossaries to report `sourceless` terms and adds the vocabulary pointer
to `docs/pse/CONTEXT.md` when root `GLOSSARY.md` is present, without
creating, moving, or modifying glossary files. Project-specific avoid rules with
their own scope or exceptions live in `docs/pse/CONTEXT.md` under
`## Prose avoid rules` and are preserved untouched during reconciliation. See
[scientific-projects](scientific-projects.md) for glossary and prose-rule syntax.

Audit root `AGENTS.md` for exactly one managed PSE Protocol section between
`<!-- PSE:BEGIN PROTOCOL -->` and `<!-- PSE:END PROTOCOL -->`, after the title.
Its first instruction is the agent role when one is recorded, then the
repository role and working instructions; it names only skills the recorded
packs enable. Generate it from `docs/pse/CONTEXT.md`;
never hand-edit it or keep a second copy. `--check-routing` reports missing,
stale, or malformed blocks, missing roles, and the exact proposed repair.
Approved application updates stale blocks, replaces a legacy `CSE` block in place,
or replaces a legacy pointer paragraph while preserving all other guidance. Duplicate or unmatched markers require manual
reconciliation, never a guessed overwrite. Show drift as a diff and regenerate
from retained scientific context unless the investigator supplies a new
decision.

## Source adoption

Use `pse:data` for retained repository datasets, or `pse-sources:zotero` when installed (otherwise record `source/data adoption:` in `CONTEXT.md` and inspect committed provenance records directly) when source authority or lineage is unresolved. With adoption `zotero` and `pse-sources:zotero` installed, register or link the project's Zotero collection only after showing the dry-run preview and receiving explicit approval. Write personal terminology, Companion state, or remote records only after their required approval.

## Optional Snakemake adoption

Configure Snakemake strictly on opt-in: only when the repository already uses
a `Snakefile` or the investigator asks for Snakemake. Read
[Snakemake](snakemake.md) when selected and record the choice.

## Upstream open-source fork (non-invasive mode)

In a fork of an upstream open-source repository (such as `idaes-pse`), prefer
the `skills-only` [footprint](#footprints). When local records help, use
`--footprint local`, which keeps every PSE file out of `git status` and out of
upstream branches; install hooks at user level when a hook configuration is
tracked. Follow upstream branch, test, and pull-request conventions and the
[upstream PR preflight](github-and-git.md#upstream-pr-preflight).

## Records directory migration

Repositories set up before the rename keep `docs/scientific/`, which PSE still
reads. `--refresh --migrate-records-dir` previews the move to `docs/pse/`;
adding `--approve` applies it on a clean tracked tree: `git mv` for tracked
files, a filesystem move for untracked ones, the matching `.git/info/exclude`
entry rewritten in `local` repositories, and the `AGENTS.md` block regenerated.
It then lists files whose text still names `docs/scientific/` for review and
never rewrites that prose. When both directories exist it changes nothing and
reports the split for a manual merge.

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
   - unfilled `docs/pse/CONTEXT.md` template stubs, empty glossary rows,
     duplicated `Retained source records` blocks, and obsolete Snakemake
     deferral boilerplate when no `Snakefile` exists (review items only; never
     blindly overwrite user prose),
   - a legacy `docs/scientific/` directory that can
     [migrate](#records-directory-migration), or both directories at once,
   - [analysis authority](#analysis-authority-preview) findings and unenrolled
     study folders, and
   - user-level hook runtime drift, retired PSE events (`SessionStart`,
     `SubagentStart`, `UserPromptSubmit`), or `statusMessage` drift from
     `--diagnose`.
3. On approval and a clean tracked Git working tree (`--refresh --approve`
   refuses dirty tracked files unless `--allow-dirty` is explicitly passed),
   apply the mechanical fixes with
   `python3 <plugin>/scripts/workflow/setup_scientific_project.py --repo <root> --refresh --approve`
   (add `--prune-empty-hooks` only when removing confirmed empty repo-local
   hook shells is approved). Apply any separately approved
   `docs/pse/CONTEXT.md`, `CLAUDE.md`, or user-level hook refreshes.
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
