# PSE Zotero agent contract

This folder maintains the installable source-linked research companion for a
local Zotero library. Zotero is the bibliographic authority, and the active
corpus is user-owned state outside this checkout.

## Contributor routing

- Change Python behavior in `src/zotero_companion/` and JSON schemas in
  `src/zotero_companion/schemas/json/`. The runtime is standard-library only.
- `wiki/` and any legacy `data/` are corpus state, not package fixtures; do not
  delete them without checking their owner. Scientific datasets belong in the
  consuming project's repository, not here.
- Build the native Zotero add-on from `zotero-plugin/` with
  `uv run python scripts/build_plugin.py`.
- Run `scripts/validate.sh` for offline package checks. Run
  `scripts/check-library.sh` only when the live Zotero library, corpus, and
  Better BibTeX are intentionally available.
- See [`CONTRIBUTING.md`](CONTRIBUTING.md) for the edit/test/install map.

## Using the runtime

Before research that crosses Zotero evidence, equations, implementation, or
validation, read the [runtime manual](.agents/skills/pse-zotero/SKILL.md). It
owns retrieval, evidence, curation, and maintenance. Before converting a PDF,
read the [Mathpix gate](.agents/skills/mathpix/SKILL.md). Before external
discovery or acquisition, read
[`ZOTERO_ACQUISITION.md`](ZOTERO_ACQUISITION.md).

## Write approval

- **Reads** need no approval. Report stale or unavailable live checks; never
  refresh silently.
- **Acquiring one paper** with `pse-zotero acquire` needs no per-save approval
  when the user requested it or the work found it relevant and missing. File an
  agent-found paper in the project's registered collection.
- **Every other Zotero write** needs a reviewed preview and explicit approval:
  metadata corrections, collection changes, deletions, and companion
  attachments (`zotero-attach-companion`).
- **Corpus and bibliography writes** (`wiki-refresh`, `wiki-evidence-sync`,
  `wiki-classify`, `bibliography-export`) are dry-run by default. Review the
  plan before `--apply`. They never write to Zotero or to project consumers.
- **PDF conversion** is allowed only after confirming that Zotero has no usable
  Markdown companion and that library consent permits it. Keep source PDFs
  immutable, and never print, commit, or copy authentication tokens.
