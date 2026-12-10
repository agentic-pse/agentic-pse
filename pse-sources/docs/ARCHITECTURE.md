# Agentic PSE Sources architecture

This document owns the repository layout, skill and reference structure, and
architectural decisions for `pse-sources`. The
[plugin README](../plugin/README.md) owns installation and use; the
[contributor guide](CONTRIBUTING.md) owns validation.

## Repository and plugin layout

```text
.claude-plugin/marketplace.json   Root marketplace catalog (points to ./plugin)
install.py                        Stdlib installer (Linux, macOS, Windows): plugin or flat pack layouts
install.sh                        POSIX shim forwarding to install.py
kit.lock.json                     SHA-256 lockfile of payload and repository kit files
plugin/                           Installable payload (staged by scripts/package_inventory.py)
  .claude-plugin/ .codex-plugin/ .antigravity-plugin/   Host plugin metadata
  kit/                            Shared kit synchronized from agentic-pse core
  README.md                       Plugin user guide
  packs.json                      Single `sources` pack (`cite`, `zotero`, `digitize`)
  skills/<skill>/SKILL.md         Callable skills (pse-sources:<skill>) and agents/openai.yaml
  references/sources/             Bibliography snapshot rules, plot-type digitization, source operations, Zotero Companion
  scripts/sources/                Readiness check, citation verifier, bibliography sync, XY/bar/ternary digitizers
pse-zotero/                       Source-linked Zotero companion package and WebExtension
scripts/                          Offline validation, package inventory, kit lock check, local sync + wheel deployment
tests/                            Payload, trigger, citation-verifier, bibliography-sync, digitizer, and install tests
```

## Tool-agnostic citations and optional Zotero backend

`pse-sources:cite` owns `verify_citations.py` and `sync_bibliography.py` as
zero-dependency Python standard-library tools so any repository can verify
BibTeX entries and retraction state without Zotero. `pse-sources:zotero` layers
live Zotero retrieval, bounded paper acquisition, and approved Mathpix PDF
transcription on top when `pse-zotero` is installed.
