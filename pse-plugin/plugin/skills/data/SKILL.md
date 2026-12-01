---
name: data
description: "Query, validate, and trace the lineage of retained scientific datasets when authority or lineage is unresolved. Use when asked \"where did this table come from\", \"check this dataset's units\", or to query project data. Paper citations go to zotero; figure images to digitize."
metadata:
  pse-kind: "tool"
  pse-family: "sources"
  pse-tags: "source-pipeline, data"
  pse-routing:
    direct: [source-operations]
    conditional: [zotero-companion]
---

# Scientific data tool

Read first: [source-operations](../../references/sources/source-operations.md).

Inherit core scientific, project, and
language decisions. Activate [zotero-companion](../../references/sources/zotero-companion.md) only for Companion authority.

Use this tool only for a bounded data need. A repository-owned file with a
matching retained snapshot and provenance hash needs no Companion probe.
Search project records first; query or validate only the required table or
record. Preserve source, transformation, parameter-set, uncertainty, unit, and
basis identity, plus censoring status and limit to distinguish below-detection
values from zero and missing values. Use `data-query`, `schema-validate`, `wiki-manifest`, and
`wiki-lineage` only for the corresponding bounded authority or lineage need.
Report rejected fields and missing evidence rather than repairing values
silently, and never promote a review-stage record to a project conclusion.

Read-only requests do not mutate datasets, manifests, registries, or generated
source layers. Return approved configuration or migration to `pse:setup`, and
use `pse:zotero` for Zotero records or acquisition.

For questions spanning projects, look in the catalog first: `pse-zotero data-catalog`
rebuilds it; `pse-zotero data-query /path/to/catalog.duckdb --sql "SELECT * FROM datasets" --json`
queries it read-only. The repository file remains the authority.
