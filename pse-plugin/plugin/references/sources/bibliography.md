# Project bibliography snapshot

When writing is selected, the committed bibliography snapshot lives at `docs/scientific/latex/references.bib`. Refresh it only through the approved `pse:zotero` route when PSE source and Zotero Companion are available. Synchronize cited project records one way, omit local attachment paths, and never edit the snapshot by hand.

When synchronizing a Better BibTeX export into the repository snapshot, run:

```bash
python3 <plugin>/scripts/sources/sync_bibliography.py <export.bib> docs/scientific/latex/references.bib
```

Pass `--check` to verify whether the committed snapshot matches the export without modifying files (exits 0 when current, 1 when it differs).

If Companion is unavailable, use the snapshot read-only under the [Companion fallback rule](zotero-companion.md#writes-acquisition-and-bibliography). Manuscript sources live under `docs/scientific/latex/` and resolve the snapshot by a portable relative path.

For software packages, archived deposits, and dataset records not managed in Zotero, keep a sibling `software_references.bib` beside the read-only `references.bib` snapshot rather than editing `references.bib` by hand.

To verify BibTeX entries independently of Zotero Companion before submission, run:

```bash
python3 <plugin>/scripts/sources/verify_citations.py docs/scientific/latex/references.bib [--annotate] [--json]
```

The verifier queries Crossref, DataCite, OpenAlex, and arXiv, checks title, first-author surname, and publication year rather than trusting HTTP 200 alone, and flags retracted works (`0` all verified, `1` mismatch, retracted, or unverified, `2` usage or lookup error). Passing `--annotate` idempotently inserts `% UNVERIFIED (...)`, `% RETRACTED (...)`, or `% MISMATCH (...)` comments above flagged entries without mutating entry bodies.

## Freshness check

**One recorded export.** A project with a Better BibTeX export records it in `docs/scientific/CONTEXT.md` on its own line, so every check reads the same path:

```text
bibliography export: <export.bib>
```

`~` expands to the home directory and a relative path starts at the project root. Record the export that the snapshot copies byte for byte, such as an automatic export of the project's collection. The full-library export never matches a snapshot of cited records. A project without this line is not checked.

**Check before delivery.** A stale snapshot carries superseded records into the document, so check it whenever the line is present. `submission_preflight.py` reads the line from the nearest project above its target and runs the `--check` comparison against `docs/scientific/latex/references.bib` (and against a distinct `references.bib` inside the submission directory if one is bundled): a differing or missing snapshot is an error that names the refresh command, and a missing or unusable export is a warning that freshness was not checked. `--bib-source <export.bib>` overrides the recorded path; outside a PSE project it compares the `references.bib` in the target directory. Without a submission to preflight, run the `--check` command on the recorded export and the snapshot.
