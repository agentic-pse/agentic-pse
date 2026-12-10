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
For existing records, reconciliation, vocabulary, footprints, pack changes,
records migration, or requested hooks, load
[Setup maintenance](../../references/workflow/setup-maintenance.md) only for the
applicable work; it owns preview, approval, and preservation rules.

1. **Detect.** Run
   `python3 <plugin>/scripts/workflow/setup_scientific_project.py --repo <root> --detect`
   and inspect repository guidance, Git state, records, inputs, analyses, and
   documents. Detection is read-only and recommends a footprint and packs; its
   [analysis authority preview](../../references/workflow/setup-maintenance.md#analysis-authority-preview)
   reports drift and unenrolled studies without enrolling one or guessing a tier.
2. **Interview in two or three questions**, asked together with native
   structured input and a recommendation for each:
   - **Footprint:** `skills-only` (writes nothing to the repository; the
     recommendation for shared or upstream repositories), `local` (records kept
     out of Git through `.git/info/exclude`), or `committed` (tracked records and
     instruction files; the recommendation for standalone repositories).
   - **Packs:** the detected `recommended_packs` (and any detected companion plugins in `recommended_plugins` when installed), with optional added or removed
     individual skills.
   - **Only when records or hooks are chosen:** repository role (`analysis`,
     `tool`, or `hybrid`, inferred from package metadata and purpose), optional
     agent role, workflow rigor (`advisory` by default for new setups, or
     `gated`), host instruction files, and hooks.
   Retain confirmed answers on later passes; existing decisions survive omitted
   choices. Leave Snakemake unmentioned unless the repository already contains
   a `Snakefile` or the user asks for it.
3. **Apply.** Toggle installed skills for the chosen packs with
   `install.py --layout flat --packs <list>`. For `local` or `committed`,
   preview, then apply after acceptance, with the commands in
   [Preview and apply](../../references/workflow/setup-maintenance.md#preview-and-apply).
   Never hand-edit the generated `AGENTS.md` PSE Protocol block.
4. **Verify.** For written records, confirm both core records are readable and
   `--check-routing` reports the correct protocol. Report the footprint, files,
   choices, missing capabilities, and next study step (`pse:design`, or
   `pse:research` / `pse:diagnose` if needed).

Re-running `pse:setup` changes packs or footprint the same way: reinstall
skills with the new pack list and rewrite the `pse packs:` line in `CONTEXT.md`
with `--reconcile`, which regenerates the `AGENTS.md` block. Switching to
`skills-only` never deletes existing records.

- **Refresh an existing project:** after a plugin update or to sweep setup
  drift in one preview-then-apply pass, follow
  [Refresh an existing project](../../references/workflow/setup-maintenance.md#refresh-an-existing-project).
