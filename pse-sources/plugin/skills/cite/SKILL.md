---
name: cite
description: "Verify BibTeX citations, check retraction state, and synchronize bibliography snapshots without requiring Zotero. Use when asked to \"verify references.bib\", \"check citations for retractions or DOI mismatches\", \"audit my .bib file\", or \"check bibliography freshness\"."
metadata:
  pse-kind: "tool"
  pse-family: "sources"
  pse-tags: "source-pipeline, bibliography, citations"
  pse-routing:
    direct: [source-operations, bibliography]
    conditional: [zotero-companion]
---

# Bibliography verification and snapshot tool

Read first: [source-operations](../../references/sources/source-operations.md), [bibliography](../../references/sources/bibliography.md).

Inspect, verify, and synchronize BibTeX records under the
[shared bibliography rules](../../kit/CONTRACT.md#bibliography) without
requiring Zotero or `pse-zotero`.

1. **Locate bibliography files.** Read the requested `.bib` file, or
   `docs/pse/latex/references.bib` and any sibling `software_references.bib`
   when working inside a project record directory. Keep `references.bib`
   one-way from its recorded export and keep software, repository, and archived
   dataset entries that live outside the export in `software_references.bib`.
2. **Verify citation metadata and retraction state.** Run:
   ```bash
   python3 <plugin>/scripts/sources/verify_citations.py <path.bib> [--json] [--annotate]
   ```
   Check title, first-author surname, publication year, and retraction state
   against Crossref, DataCite, OpenAlex, and arXiv rather than trusting an HTTP
   200 response alone. Pass `--annotate` only when asked to mark `% UNVERIFIED`,
   `% MISMATCH`, or `% RETRACTED` comments above flagged entries; never silently
   rewrite BibTeX fields from remote metadata without showing the discrepancy.
3. **Check or synchronize the export snapshot.** When `bibliography export:` is
   recorded in `docs/pse/CONTEXT.md` or an export file is supplied, check
   stripped snapshot freshness (and zero local attachment fields) with `--check`
   or synchronize stripped entries one way (removing `file`, `localfile`,
   `bdsk-file-*`, and sibling local attachment fields) with:
   ```bash
   python3 <plugin>/scripts/sources/sync_bibliography.py <export.bib> docs/pse/latex/references.bib [--check]
   ```
4. **Optional Zotero backend and handoff.** When a missing paper, Zotero
   metadata fix, or `bibliography-export --apply` refresh is needed, consult
   [zotero-companion](../../references/sources/zotero-companion.md) or
   `pse-sources:zotero`. Domain applicability belongs to `pse:research` when installed
   (otherwise report bibliographic verification state and leave equation or data
   suitability to the investigator), and claim-support checks belong to `pse:review` when installed
   (otherwise report verified, mismatched, retracted, and unverified entries directly).
