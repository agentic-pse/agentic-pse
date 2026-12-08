---
name: mathpix
description: Use when extracting a Zotero PDF attachment is likely to be better as Markdown or Mathpix Markdown than raw text extraction, especially scientific articles, equations, tables, figures, or scanned pages.
---

# Mathpix

This is the Mathpix workflow used by PSE Zotero.

Use `pse-zotero mathpix-convert`, which runs the official Mathpix `mpx` CLI
through the signed-in Snip account, to convert difficult PDFs into
Markdown-like companion files only when an authoritative companion does not
already exist. Prefer this workflow when equations, tables, figures, scanned
text, or article structure matter.

## Non-negotiable Zotero companion gate

For a PDF that came from Zotero, conversion is a last resort. Before invoking
the converter:

1. Identify the Zotero parent and PDF attachment.
2. Run `pse-zotero zotero-children PARENT --json` and inspect all child
   attachments.
3. For every `.md` or `.mmd` child, resolve its path with
   `pse-zotero zotero-attachment-path ATTACHMENTKEY --json` and use that
   existing file. If a repository copy is needed, copy it byte-for-byte into
   the evidence bundle and record the child attachment key and hash.
4. Invoke Mathpix only after confirming that no usable Markdown companion
   exists.

The child filename need not match the PDF filename, and Zotero may store the
child in a different storage directory. Therefore, a same-stem check beside
the PDF is useful but is not a substitute for inspecting Zotero children. The
command checks both: Zotero children and same-stem `.md`/`.mmd` files beside
the source PDF.
Never convert a PDF merely because the PDF is present or because a repository
copy is desired.

## Conversion

Preview first, review the plan, then add `--apply`:

```bash
pse-zotero mathpix-convert PARENT_KEY PDF_KEY --json
pse-zotero mathpix-convert PARENT_KEY PDF_KEY --apply --json
```

The default output is a `.mmd` file (preferred for Mathpix equations) in the
parent's evidence bundle in the configured corpus, with a hashed
`pending_attachment` manifest. `--out PATH` selects another `.mmd` or `.md`
destination; outside the default bundle no manifest is written.

The command refuses to convert when:

- library consent is not recorded in the PSE Zotero configuration; consent is
  the investigator's choice, so never grant it yourself;
- the parent carries a denied tag or sits in a denied collection;
- the parent already has a `.md`/`.mmd` child (there is no override);
- a same-stem `.md`/`.mmd` file (any letter case) sits beside the source PDF
  (there is no override; use that file);
- `PDF_KEY` is not a PDF child of the parent;
- the destination, or a manifest in the default bundle, already exists.

It accepts only a PDF child of a Zotero item, not images or loose files.

With `--apply` it also refuses when `MATHPIX_OCR_API_KEY` is configured,
because that can route the conversion through OCR API-key billing. It requires
both parts of the Snip-token configuration established by `mpx login`, read
from the environment or `~/.mpx/config`:

- `MATHPIX_SNIP_AUTH_TOKEN`
- `MATHPIX_SNIP_PRICING_AGREE`

Do not edit Mathpix auth files manually or print their values. If auth is
missing, run `mpx login` in a real terminal.

For an older bundle holding exactly one transcription and no manifest, declare
it pending without converting or writing to Zotero:

```bash
pse-zotero mathpix-repair PARENT_KEY --json
```

Review the plan before adding `--apply`.

## Zotero workflow

1. Run `pse-zotero zotero-search QUERY --json` and identify the parent item and
   PDF attachment key.
2. List the parent's children and resolve any Markdown companion path before
   considering conversion.
3. Use or copy an existing `.md`/`.mmd` child exactly. Do not convert that PDF.
4. If no usable companion exists, preview `mathpix-convert`, then apply it.
5. Inspect the beginning of newly converted output and search it for equations, tables,
   figure captions, and limitations.
6. Record the parent Zotero key, attachment key, source format, and output
   path in an evidence README or manifest.

The source PDF and Zotero database remain immutable. Creating a repository
companion file does not attach it back into Zotero. Making the companion a
visible Zotero child attachment is a separate, explicit Zotero write action.

## Retention boundary

Generated evidence indexes and source metadata can be rebuilt from the
retained companion and Zotero. Curated briefs, interpretations, relations,
classification decisions, and user-owned data cannot. Pushing the runtime
repository does not back up Zotero attachments or the selected project data
authority. Use that project's existing ordinary copy/versioning mechanism;
verify an isolated copy with `sha256sum` and a read-only query before treating
it as recovered. Do not add a backup product or scheduler to this workflow.

## Agent reading rules

- Read the whole converted article when making a paper-level synthesis; chunk
  long documents without silently skipping sections.
- Preserve exact quotes and page/section locations for claims.
- Treat Mathpix output as source transcription, not as proof that OCR or
  equation parsing is perfect.
- Keep figures and remote Mathpix image references attributable to the source;
  download local copies only when a reproducible artifact requires them.
- Report absolute input/output paths and whether the Snip-token route was used.
