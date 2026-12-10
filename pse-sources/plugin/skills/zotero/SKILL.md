---
name: zotero
description: "Find, inspect, add, and transcribe Zotero library sources. Use when asked to search the Zotero library, add or acquire a paper, \"extract the equations from this PDF\", or \"OCR this paper into Markdown\". Standalone BibTeX checking goes to cite; figure values go to digitize."
metadata:
  pse-kind: "tool"
  pse-family: "sources"
  pse-tags: "source-pipeline, zotero"
  pse-routing:
    direct: [source-operations, zotero-companion]
    conditional: [bibliography]
---

# Zotero source tool

Read first: [source-operations](../../references/sources/source-operations.md), [zotero-companion](../../references/sources/zotero-companion.md).

Inherit core scientific, project, and
language decisions.

Inspect inherited decisions and required Companion capabilities, then perform
one bounded operation from the [zotero-companion](../../references/sources/zotero-companion.md) reference: incorporate
selected sources into the existing project view, query retained knowledge
read-only, or check and maintain corpus health. Search the configured corpus
before the live library, and use source, evidence, typed-record, lineage, and
live library commands only as the operation needs. Preserve parent and
attachment keys plus exact locators. A project's registered Zotero collection is its
reading list; reorganize it through a previewed `project-organize` plan. Treat metadata and generated summaries as
discovery aids, not claim support.

Run `pse-zotero doctor --json` first and inspect operation readiness and
`acquisition.tokens` for the configured token names and status. Never expose
token values.

Add a paper the user requests, or a relevant paper the work finds missing from
the library, without asking, through `pse-zotero acquire` as the
[acquisition section](../../references/sources/zotero-companion.md#writes-acquisition-and-bibliography)
directs. Each call adds one identified paper; finding papers and judging applicability belong to `pse:research` when installed (otherwise return candidate DOIs or Zotero records without claiming domain suitability). Follow the canonical
[Zotero acquisition rules](https://github.com/agentic-pse/pse-sources/blob/main/pse-zotero/ZOTERO_ACQUISITION.md)
for route eligibility and publisher/browser boundaries.

For every other Zotero write — including metadata corrections, collection
changes, deletions, bibliography refreshes, and companion attachments — preview
each mutation, use native approval immediately before applying it (including
after a blanket deletion request), and report what changed. When refreshing a
project bibliography snapshot from a Better BibTeX export, use the
[snapshot sync command](../../references/sources/bibliography.md). Return keys,
locators, authority, and limitations to the invoking stage.

For PDF transcription, follow [Mathpix transcription](../../references/sources/zotero-companion.md#mathpix-transcription)
only when a transcription is needed.
