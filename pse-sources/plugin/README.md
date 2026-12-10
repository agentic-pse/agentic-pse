# Agentic PSE Sources (`pse-sources`)

*Tool-agnostic BibTeX citation verification, bibliography snapshot synchronization, Zotero library and PDF evidence, and calibrated figure digitization for process systems engineering*

`pse-sources` equips any coding agent with verifiable bibliographic and
figure-extraction tools:

1. **Tool-agnostic citation verification and snapshot sync (`pse-sources:cite`):**
   verifies BibTeX entries (`verify_citations.py`) against Crossref, DataCite,
   OpenAlex, and arXiv for title, first-author surname, publication year, and
   retraction state without requiring Zotero, and synchronizes Better BibTeX
   exports into `docs/pse/latex/references.bib` (`sync_bibliography.py`).
2. **Zotero library, acquisition, and Mathpix PDF transcription (`pse-sources:zotero`):**
   queries the configured `pse-zotero` corpus and live Zotero library with exact
   locators, acquires identified papers under publisher/browser safety rules, and
   converts confirmed PDFs into source-linked Markdown transcriptions when
   approved.
3. **Calibrated figure digitization (`pse-sources:digitize`):** recovers
   calibrated XY, bar-chart, and ternary plot coordinates into provenance-tagged
   CSVs with QA overlays (`digitize_xy_plot.py`, `digitize_bar_chart.py`,
   `digitize_ternary_plot.py`).
4. **Companion plugins (when installed):** core `pse` supplies scientific source
   selection, retained `dataset.toml` checking, numerical analysis, and claim
   review (`pse:research`, `pse:data`, `pse:analyze`, `pse:review` when installed);
   `pse-visualize` supplies figure rendering, scientific writing, and manuscript
   preflight (`pse-visualize:plot`, `pse-visualize:write`, `pse-visualize:latex` when installed).

## Install

### Claude Code

```bash
claude plugin marketplace add https://github.com/agentic-pse/pse-sources.git
claude plugin install pse-sources@pse-sources
```

### Codex

```bash
codex plugin marketplace add https://github.com/agentic-pse/pse-sources.git
codex plugin add pse-sources@pse-sources
```

### Antigravity

```bash
git clone https://github.com/agentic-pse/pse-sources.git
agy plugin install ./pse-sources/plugin
```

### Any Agent / IDE (`SKILL.md` + `AGENTS.md`)

Clone the repository and run the root `install.py` helper (Python 3.11+
standard library only; `py install.py` on native Windows; `./install.sh`
forwards to it):

```bash
git clone https://github.com/agentic-pse/pse-sources.git
cd pse-sources
python3 install.py --target ~/.local/share/pse-sources
python3 install.py --layout flat --target ~/.claude/skills --packs sources
```

The `flat` layout writes `pse-sources-cite/`, `pse-sources-zotero/`,
`pse-sources-digitize/`, and `pse-sources-shared/` into a skills root.

## Check your machine

Run this from the installed plugin root (the directory with `skills/` and `scripts/`):

```bash
python3 scripts/sources/check_readiness.py
```

In a source checkout, run it from `plugin/`.

| Category | External tools | What you can do |
|---|---|---|
| Citations & snapshots | Python ≥ 3.11 (stdlib only) | `pse-sources:cite`, `verify_citations.py`, and `sync_bibliography.py` |
| Zotero & Mathpix | `pse-zotero` (`zotero-companion`) + Zotero; optional Mathpix | `pse-sources:zotero` corpus queries, paper acquisition, and approved PDF transcription |
| Figure digitization | OpenCV (`cv2`) and NumPy | `pse-sources:digitize` calibrated XY, bar, and ternary extraction with QA overlays |

## Standalone checks (zero external services required for local checks)

Run these directly from the plugin root:

- `python3 scripts/sources/sync_bibliography.py export.bib docs/pse/latex/references.bib --check`
  — checks byte-for-byte freshness of the committed bibliography snapshot
  against a stripped Better BibTeX export.
- `python3 scripts/sources/verify_citations.py docs/pse/latex/references.bib [--json] [--annotate]`
  — verifies BibTeX entries against Crossref, DataCite, OpenAlex, and arXiv and
  flags mismatches or retractions.

See [source operations](references/sources/source-operations.md),
[project bibliography snapshots](references/sources/bibliography.md),
[Zotero Companion](references/sources/zotero-companion.md),
[plot type coverage](references/sources/plot-types.md), and the
[cross-plugin shared agreement](kit/CONTRACT.md).
