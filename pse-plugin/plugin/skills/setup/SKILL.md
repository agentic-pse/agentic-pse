---
name: setup
description: "Prepare, reconcile, or refresh a repository's scientific records, vocabulary, analysis or tool role, retained-data owners, and optional PSE hooks. Use when starting (\"set up this project\"), updating an existing repo (\"refresh PSE setup\"), installing hooks, or migrating records and ownership."
metadata:
  pse-kind: "workflow"
  pse-family: "workflow"
  pse-order: "01"
  pse-tags: "workflow"
  pse-routing:
    direct: [operating-model]
    conditional: [scientific-projects, setup-maintenance, analysis-sets]
---

# Prepare a first scientific project

Read [operating-model](../../references/workflow/operating-model.md) first.
Run the read-only readiness command from the plugin root:
`python3 scripts/workflow/check_readiness.py`. Report missing capabilities;
never silently install them. Paths below are relative to that root (prefix
`plugin/` from a contributor checkout).

For record ownership, load [scientific-projects](../../references/workflow/scientific-projects.md);
for analysis sets, load [analysis-sets](../../references/workflow/analysis-sets.md).

1. Inspect repository guidance, Git state, scientific records, vocabulary,
   inputs, analyses, documents, and available commands. Recommend `analysis`
   (a repository answering a scientific question) or `tool` (reusable scientific
   software, inferred when package metadata or library modules are present),
   with a reason. For existing records, reconciliation, vocabulary, tracker
   reconciliation, upstream OSS forks, or requested hooks, load
   [Setup maintenance](../../references/workflow/setup-maintenance.md) only
   for the applicable work; it owns preview, approval, and preservation rules.
2. **One-question fast path (default for fresh setups):** derive sensible
   defaults from inspection — `analysis` unless a reusable package or library
   is detected, inferred discipline and one-paragraph responsibilities,
   `source/data adoption: none` unless a Zotero project library or managed data
   directory is detected, and no hooks — and present them in a single
   confirmation question (`Accept defaults` or `Customize`). Offer full field
   customization only when the user asks to customize or when an existing
   conflict requires resolution. Retain confirmed answers on later passes;
   existing decisions survive omitted choices. Leave Snakemake unmentioned and
   unconfigured unless the repository already contains a `Snakefile` or the
   user explicitly asks for Snakemake. Use the shared
   [decision-frontier rule](../../references/workflow/operating-model.md#decision-frontier-handoff-and-reference-reuse)
   for unresolved material choices.
3. Preview the exact files and guidance to be written before mutation:
   `python3 scripts/workflow/setup_scientific_project.py --repo <root>
   --reconcile --role <role>`. After acceptance, rerun with `--approve`,
   `--agent-role "<discipline and specialization>"`,
   `--responsibilities "<paragraph>"`, and the confirmed
   `--source-data-adoption <none|zotero|project-data>`. Fresh preparation writes
   the populated core `docs/scientific/README.md` and
   `docs/scientific/CONTEXT.md` and generates the role-first `AGENTS.md` PSE
   Protocol block, and links the untracked `.agents/role-models.json` to the
   user's PSE role profile (see Setup maintenance). Never hand-edit that managed block. The scientific context
   owns the question, intended use, owners, `repository role: analysis | tool`,
   and `agent role: <discipline and specialization>` with responsibilities.
   Preserve other root guidance. Create no parser, configuration file, or
   duplicate preference in `CONTEXT.md`. For Claude Code, preserve root
   `CLAUDE.md` guidance and ensure it imports `@AGENTS.md` before claiming
   automatic guidance loading. Codex and Antigravity read root `AGENTS.md`
   natively.
4. Verify both core records are readable and `--check-routing` reports the
   correct protocol and roles. Finish approved optional work using Setup
   maintenance. Report the files, choices, missing capabilities, and next study
   step (`pse:design`, or `pse:research` / `pse:diagnose` if needed).

- **Refresh an existing project:** after a plugin update or to sweep setup
  drift in one preview-then-apply pass, run `setup_scientific_project.py --repo
  <root> --refresh`, `check_readiness.py`, and `install_pse_hooks.py --diagnose
  --repo <root>`, then follow
  [Refresh an existing project](../../references/workflow/setup-maintenance.md#refresh-an-existing-project).
