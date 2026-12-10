# Agentic PSE Sources

*Tool-agnostic BibTeX citation verification, bibliography snapshot synchronization, Zotero library and PDF evidence, and calibrated figure digitization for process systems engineering*

[![Validate PSE Sources](https://github.com/agentic-pse/pse-sources/actions/workflows/validate.yml/badge.svg)](https://github.com/agentic-pse/pse-sources/actions/workflows/validate.yml)

**Agentic PSE Sources** (`pse-sources`) is the bibliographic verification,
Zotero evidence, and figure-digitization plugin in the Agentic PSE modular
family, housing both the `pse-sources` plugin (`plugin/`) and the optional
`pse-zotero` Python companion (`pse-zotero/`). It works standalone (`cite` and
`digitize` require no Zotero installation) and interoperates softly with core
`pse` and `pse-visualize` when installed through the shared hash-locked
`plugin/kit/` agreement.

## Skills

| Skill (`pse-sources:<skill>`) | Purpose |
|---|---|
| `cite` | Tool-agnostic BibTeX verification (`verify_citations.py`, retraction/DOI/metadata checks) and Better BibTeX snapshot synchronization (`sync_bibliography.py`) |
| `zotero` | Live Zotero library queries, retained corpus navigation, bounded paper acquisition, and approved Mathpix PDF-to-Markdown transcription via `pse-zotero` |
| `digitize` | Calibrated XY, bar-chart, and ternary figure digitization into CSV with provenance and QA overlays |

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

```bash
git clone https://github.com/agentic-pse/pse-sources.git
cd pse-sources
python3 install.py --target ~/.local/share/pse-sources
# Or install in flat layout:
# python3 install.py --layout flat --target ~/.claude/skills --packs sources
```

## Documentation

- [Install and use Agentic PSE Sources](plugin/README.md)
- [Architecture and design decisions](docs/ARCHITECTURE.md)
- [Plugin contributor guide](docs/CONTRIBUTING.md)
- [PSE Zotero companion package](pse-zotero/README.md)
