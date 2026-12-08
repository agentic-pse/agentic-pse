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
Run the read-only readiness command
`python3 <plugin>/scripts/workflow/check_readiness.py`, where `<plugin>` is the
installed plugin root holding `skills/`. Report missing capabilities; never
silently install them.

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
3. Preview the exact files and guidance to be written before mutation, then
   apply the confirmed choices after acceptance, with the commands and flags in
   [Preview and apply](../../references/workflow/setup-maintenance.md#preview-and-apply).
   Never hand-edit the generated `AGENTS.md` PSE Protocol block. For Claude
   Code, preserve root `CLAUDE.md` guidance and ensure it imports `@AGENTS.md`
   before claiming automatic guidance loading. Codex and Antigravity read root
   `AGENTS.md` natively.
4. Verify both core records are readable and `--check-routing` reports the
   correct protocol and roles. Finish approved optional work using Setup
   maintenance. Report the files, choices, missing capabilities, and next study
   step (`pse:design`, or `pse:research` / `pse:diagnose` if needed).

- **Refresh an existing project:** after a plugin update or to sweep setup
  drift in one preview-then-apply pass, follow
  [Refresh an existing project](../../references/workflow/setup-maintenance.md#refresh-an-existing-project).
