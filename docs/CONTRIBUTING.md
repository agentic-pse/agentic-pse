# Agentic PSE contributor guide

This repository is the source for the `pse` plugin. The
[plugin README](../plugin/README.md) owns installation and use, including the
standalone [publishing and QA checks](../plugin/README.md#standalone-publishing-and-qa-checks-zero-zotero-required)
and the [readiness report](../plugin/README.md#check-your-machine).
[`docs/ARCHITECTURE.md`](ARCHITECTURE.md) owns the repository layout, skill
and reference structure, and design decisions. This guide owns contributor
validation. Private evaluation harnesses outside this repository own live
model-backed workflow and routing evaluation; they are never part of plugin
validation.

## Validation and contributor checks

- **Offline source validation:** prepare the ignored `.venv` as documented
  below, then run `./scripts/validate.sh`. It checks package inventory and
  `kit.lock.json`, runs all unit, doctrine, example, and offline BM25
  skill-trigger + 12 KB skill byte-cap tests (`tests/test_skill_triggers.py`),
  validates hook templates, enforces `plugin/kit/check_prose.py` with zero
  terminology violations across `plugin/`, scans for unresolved placeholders,
  and syntax-checks every tracked shell script in the repository with `bash -n`.
  It uses `.venv/bin/python` when present and `python3` otherwise; set
  `PSE_VALIDATION_PYTHON` to override. It does not invoke a host CLI, package
  resolver, or model. Tests that need an optional tool (OpenCV for digitizing
  CLIs; `pdflatex` and MuPDF for the visual-QA fixtures) skip with the missing
  tool named.
- **Public hygiene check:** `./.github/check-public-hygiene.sh` rejects local
  home paths and references to non-public repositories in tracked files.
- **Isolated installation check** (needs `uv`; host CLI cases skip when the CLI
  is absent):
  `python -m unittest discover -s tests/integration -p 'test_installation.py' -v`
- **Selected rendering check:** builds the Beamer starter, the Typst
  flowsheet gallery, the Matplotlib house style, and the Quarto article and
  deck fixture in `tests/fixtures/quarto-chemical-engineering/`; each case
  skips when its toolchain is absent. CI installs the Typst, Matplotlib,
  OpenCV, Poppler, MuPDF, and LaTeX tools for every case except Beamer and
  Quarto.
  `python -m unittest discover -s tests/integration -p 'test_rendering.py' -v`
- **Codex runtime check:** `./scripts/sync-live.sh --check` builds a task-owned
  Zotero wheel and verifies its CLI interfaces. It is not the offline source
  command.
- **Explicit reviewed installation:** `./scripts/sync-live.sh --validate`
  installs the Zotero runtime and `pse@pse` from this repository's marketplace
  into Codex, and refreshes registered Claude Code copies from the same
  catalog. Upgrading an earlier install replaces legacy registrations while
  retaining their enabled settings and Claude scopes. Registered user hooks
  refresh in place and lose retired events. Antigravity copies are not touched;
  rerun the [install command](../plugin/references/hosts/antigravity.md). For repository-scoped hooks, rerun the
  [hook installer](../plugin/references/hosts/stop-hooks.md#install-move-and-diagnose) with `--repo` and the
  relevant `--agent`. Run `pse:setup` to reconcile the managed protocol in an
  existing project.

Prepare source-validation dependencies once without changing host state:

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements-validation.txt
./scripts/validate.sh
```

Do not run live Zotero or corpus checks or live installation while validating
a change.
