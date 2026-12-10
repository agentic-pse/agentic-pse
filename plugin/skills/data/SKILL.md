---
name: data
description: "Query, validate, and trace the lineage of retained scientific datasets when authority or lineage is unresolved. Use when asked \"where did this table come from\", \"check this dataset's units\", or to query project data. Paper citations go to zotero; figure images to digitize."
metadata:
  pse-kind: "tool"
  pse-family: "sources"
  pse-tags: "source-pipeline, data"
  pse-routing:
    direct: [datasets]
    conditional: [analysis-sets]
---

# Scientific data tool

Read first: [datasets](../../references/workflow/datasets.md).

Inherit core scientific, project, and language decisions. Activate
[analysis-sets](../../references/workflow/analysis-sets.md) when distinguishing
retained input datasets from per-case sweep or analysis outputs.

Use this tool only for a bounded data need: one table, one column question,
or one lineage gap. Read the repository file and any `dataset.toml` beside it
first; the repository file is the authority. Run
`python3 <plugin>/scripts/workflow/check_dataset.py` on the
dataset, or on an explicitly named Tier 0 CSV, and report its findings with
the file and line. Answer a query with the project's own reader (`csv`,
`pandas`, or an existing per-analysis DuckDB or SQLite file), limited to the
rows and columns the question needs.

Preserve source, locator, transformation, unit, basis, uncertainty, and
censoring identity, and keep a below-limit value distinct from zero and from a
missing value. Report rejected fields and missing evidence rather than
repairing values silently, and never promote a reviewed table to a project
conclusion.

Read-only requests change no data file or `dataset.toml`. Write a starter
`dataset.toml` only on request, from `check_dataset.py --init` output with every
`TODO` filled from evidence. Return configuration or migration to `pse:setup`.
Route Zotero records, typed wiki records, or acquisition to `pse-sources:zotero` when installed (otherwise inspect committed provenance records directly),
and figure values to `pse-sources:digitize` when installed (otherwise prefer published source tables).
