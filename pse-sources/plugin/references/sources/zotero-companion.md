# Zotero Companion

Zotero owns bibliographic records, collections, PDFs, and attachments. Zotero Companion is the configured executable boundary for source retrieval, evidence navigation, bibliography export, optional Mathpix conversion, and a user-owned local corpus. PSE owns the scientific workflow and claim discipline; it does not reimplement Companion or depend on another skill family.

## Supported operations

Start with `pse-zotero doctor --json` (`zotero-companion` is an equivalent alias). Require only the capabilities needed by the task:

- `zotero-local-api-v1` for live item and attachment reads;
- `configured-local-corpus-v1` and `project-views-v1` for durable synthesis;
- `project-libraries-v1` for a project's registered Zotero collection and its generated page;
- `exact-source-locators-v1` for evidence promoted into claims;
- `better-bibtex-library-export-v1` for the central path-sanitized bibliography;
- `mathpix-on-demand-v1` for last-resort PDF conversion;
- `zotero-linked-companion-v1` for separately approved Markdown attachment writes.

If the executable, configuration, or capability is absent, report that exact condition. Do not switch to unrelated workflow plugins or generic Zotero/Mathpix skills at runtime. A green `doctor` result certifies the software path, not a populated project view, an intact dataset, or scientific suitability.

## Three ordinary operations

### Incorporate selected sources

Read the existing project view before searching anew:

```bash
pse-zotero wiki-context <project> --query "<terms>" --json
```

Repeat with `--global` when the project view is absent or incomplete; an empty project result does not establish that the library lacks evidence. For each selected source, read `wiki-source <KEY> --json` and `wiki-evidence <KEY> --query "<terms>" --json`; evidence search reads existing Markdown companions only and never converts a PDF. Decide whether the source adds knowledge, updates existing knowledge, disputes a claim, or adds nothing material, then update the affected paper brief, concept page, and cross-links rather than writing a parallel summary for every visit. Scaffold only a genuinely new page with `wiki-paper-template <KEY> --json` or `wiki-record-template <record_type> --zotero-key <KEY> --json`, then run `wiki-lint`. Keep source statements, unit and basis transformations, derived insights, hypotheses, and project adoption distinct, and surface incompatible conventions instead of merging them. Synchronizing an attachment does not make its tables project data; a selected table enters the project under the [dataset convention](../../kit/CONTRACT.md#dataset-convention).

### Query retained knowledge

Use the project view command above first and `--global` as the fallback, then `wiki-record-search`, `wiki-record`, and `wiki-lineage` for typed equations, datasets, parameters, and validation records. Retained project data lives in the repository under the [dataset convention](../../kit/CONTRACT.md#dataset-convention), not in the corpus. Return the known result, supporting source locators, relevant datasets and existing project decisions, uncertainty, and the precise remaining gap. Query-only work is read-only: file no new page, reclassify no source, and write nothing to the library unless retention is requested. A synthesized page is navigation and interpretation, not independent experimental evidence.

### Check and maintain

`wiki-verify` and `wiki-health` are read-only corpus checks; `wiki-coverage --json` bounds curation work. A green result does not establish evidence Markdown hash integrity. Read the exact passage with `wiki-evidence <KEY> --query "<terms>" --json` and inspect `hash_matches` and mismatch warnings. Use `doctor --json` to check capability and configuration state. Separate broken paths and verified content-hash drift from scientific disagreement and missing interpretation. `wiki-maintain` is deterministic: it refreshes generated metadata, existing companions, and indexes, and neither synthesizes papers nor replaces curated claims. New evidence never silently alters analysis snapshots or reviewed claims; a changed interpretation goes through explicit incorporation and Review. Report freshness and review state with every result.

### Project library

A project that adopts Zotero owns one collection under the Companion's root project collection. The Companion registry is the only record of that binding; PSE does not copy it. Use `pse-zotero project-list --json` to find the slug and collection. `wiki/projects/<slug>.md` keeps curated notes above its generated marker and shows the live collection tree below it. Reorganize papers in Zotero or with a `project-organize` plan: show the dry-run preview, obtain approval, then apply with `--apply` and report what changed. Never hand-edit the generated part. Setup registers the project with `project-register`; a dry run first, then `--apply` after approval. It links an existing collection with `--collection <key>` (the first registration also names the root with `--root <key>`) or, once a root is registered, creates one under it with `--create "<name>"`. With the Companion add-on installed, Zotero refreshes the page after a collection change. `project-sync --json` lists pages that no longer match Zotero, and `project-sync --apply` rewrites them.

## Evidence and data authority

Read repository context and the configured Companion corpus before remote search. Follow evidence back to the exact Zotero parent, child attachment, and page, section, equation, table, figure, or row. A note without an exact locator remains provisional and cannot support a promoted project claim.

Typed wiki records describe sources, equations, parameters, and validation records and link them to exact locators. Keep generated source layers separate from protected curated synthesis.

Companion's corpus is local and unversioned unless the user chooses another recovery policy. Scientific datasets live in the project repository beside the code that reads them, under the [dataset convention](../../kit/CONTRACT.md#dataset-convention); Git versions them and the Companion corpus holds no project data. Preserve alternate bases, standard states, model conventions, and parameter-set identities; quarantine unmappable records with stable identity and the missing evidence.

## Source data handoff to Analyze

When a selected source table is ready for project use, transcribe or copy it
into the analysis input directory under the [dataset convention](../../kit/CONTRACT.md#dataset-convention).
Name the Zotero parent in the source entry (`zotero_key`) with the exact page,
table, or figure `locator`, and validate with `pse:data` (`check_dataset.py`) when core `pse` is installed (otherwise record SHA-256 hashes, units, basis, and source locators directly in `dataset.toml`) before analysis reads the
file, so the calculation uses a fixed, hashed input snapshot.

Verify the source, version, locator, units, composition basis, conditions,
uncertainty, and hash before interpreting the result. `doctor` reports
software capabilities, and a clean dataset check confirms only structure,
units, sources, and bytes. Neither establishes scientific acceptance.

## Writes, acquisition, and bibliography

Run `doctor --json` before operating and inspect operation readiness and
`acquisition.tokens` without exposing token values.

Add a paper with the bounded route when the user requests it, or when any
stage finds a relevant paper with a DOI or article URL that the library lacks:
a source the work cites or studies, the origin of an equation, data, method or
reference case, or other literature relevant to the project's question.

```bash
pse-zotero acquire <DOI-or-article-URL> --collection <key-or-name> --json
```

Either case authorizes `acquire` without asking or a per-save approval. File an
agent-found paper in the collection that `pse-zotero project-list --json`
registers for the current repository; when none is registered, do not acquire
it and list its DOI or link in the report. Acquire one paper per call, in
sequence; the command deduplicates against the library. Its browser route starts
everyday Chrome without a startup window when needed, then waits for the agent
Connector before submitting the paper. An idle `doctor` result with
`acquisition.connector.ready: false` does not block an eligible `acquire` call.
If startup cannot make the Connector ready, or a publisher needs a person,
`acquire` returns a hand-off link. Never
retry; continue the task and report acquired item keys and hand-off links. An
acquired paper is evidence to assess, not claim support.

The canonical
[Zotero acquisition rules](https://github.com/agentic-pse/pse-sources/blob/main/pse-zotero/ZOTERO_ACQUISITION.md)
owns route eligibility and publisher/browser boundaries; do not duplicate its
safety rules here.

Every other Zotero write — including metadata corrections, collection changes,
deletions, bibliography refreshes, and companion attachments — requires a
reviewed preview and native approval immediately before applying it, followed by
a report of what changed. Treat paper acquisition as its own operation, separate
from those writes.

The canonical full-library Better BibTeX export is reported by `doctor` and refreshed by `bibliography-export --apply`. Companion enforces omission of `file` fields. Project snapshots contain only cited records, flow one way from that export, and are never hand-edited. Do not update bibliography consumers until the new export has been verified.

When Companion or the export capability is unavailable, an existing committed project snapshot may still support read-only writing and compilation. First verify that it contains every already-approved citation key needed by the manuscript, contains no local attachment paths, and resolves in the rendered document. Disclose that the snapshot was not refreshed. Block only bibliography refreshes, metadata corrections, and claims that require a source absent from the verified snapshot.

## Mathpix transcription

Convert a confirmed Zotero PDF into a source-linked Markdown transcription with
Mathpix when no usable child exists.

Use only after the Zotero parent, PDF attachment, and missing usable source child
are confirmed and no usable Markdown companion exists. Return any consequential
equation, table, figure, or scan to the
owning core stage for applicability and Review's advice on claim support.

Run Companion's capability check and inspect every child. Preview conversion
with immutable input, destination, and authentication route. Mathpix is a paid
service; use native approval immediately before applying it. Compare equations, tables, figures,
headings, and OCR ambiguities with rendered source pages. Record parent and
attachment keys, content hash, format, and locators. The output is a
transcription, not validated scientific truth.

Respect the configured consent denylist. Attaching it to Zotero requires a
separate preview, approval, and verification. Values in a plotted figure go to `pse-sources:digitize`.
