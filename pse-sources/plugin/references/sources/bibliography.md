# Project bibliography snapshot

When writing is selected, the committed bibliography snapshot lives at `docs/pse/latex/references.bib` under the [shared bibliography rules](../../kit/CONTRACT.md#bibliography). Refresh it only through `pse-sources:cite` or `pse-sources:zotero` from a recorded export (`bibliography export:` in `docs/pse/CONTEXT.md`) or Better BibTeX export. Synchronize cited project records one way, omit local attachment paths, and never edit the snapshot by hand.

When synchronizing a Better BibTeX export into the repository snapshot, run:

```bash
python3 <plugin>/scripts/sources/sync_bibliography.py <export.bib> docs/pse/latex/references.bib
```

Pass `--check` to verify whether the committed snapshot matches the stripped export and contains no local attachment fields without modifying files (exits 0 when current, 1 when it differs).

If Companion is unavailable, use the snapshot read-only under the [Companion fallback rule](zotero-companion.md#writes-acquisition-and-bibliography). Manuscript sources live under `docs/pse/latex/` and resolve the snapshot by a portable relative path.

For software packages, archived deposits, and dataset records not managed in Zotero, keep a sibling `software_references.bib` beside the read-only `references.bib` snapshot rather than editing `references.bib` by hand.

To verify BibTeX entries independently of Zotero Companion before submission, run:

```bash
python3 <plugin>/scripts/sources/verify_citations.py docs/pse/latex/references.bib [--annotate] [--json]
```

The verifier queries Crossref, DataCite, OpenAlex, and arXiv, checks title, first-author surname, and publication year rather than trusting HTTP 200 alone, and flags retracted works (`0` all verified, `1` mismatch, retracted, or unverified, `2` usage or lookup error). Passing `--annotate` idempotently inserts `% UNVERIFIED (...)`, `% RETRACTED (...)`, or `% MISMATCH (...)` comments above flagged entries without mutating entry bodies.

## Freshness check

**One recorded export.** A project with a Better BibTeX export records it in `docs/pse/CONTEXT.md` on its own line, so every check reads the same path:

```text
bibliography export: <export.bib>
```

`~` expands to the home directory and a relative path starts at the project root. Record the export that the snapshot synchronizes from, such as an automatic export of the project's collection (`sync_bibliography.py` strips local attachment fields such as `file`, `localfile`, and `bdsk-file-*`, and `--check` rejects unstripped snapshots). The full-library export never matches a snapshot of cited records. A project without this line is not checked.

**Check before delivery.** A stale snapshot carries superseded records into the document, so check it whenever the line is present. Run `sync_bibliography.py <export.bib> docs/pse/latex/references.bib --check` directly (and `submission_preflight.py` in `pse-visualize` when installed checks the same recorded export before packaging): a differing or missing snapshot is an error that names the refresh command, and a missing or unusable export is a warning that freshness was not checked.
