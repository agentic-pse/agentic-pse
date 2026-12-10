# Agentic PSE contributor guide

This repository is the source for the 10-skill `pse` core plugin (`core`,
`study`, and `idaes` packs) and the canonical shared `plugin/kit/`. Sibling
organization repositories own visualization and manuscript skills
([`agentic-pse/pse-visualize`](https://github.com/agentic-pse/pse-visualize))
and bibliographic, Zotero, and digitization skills
([`agentic-pse/pse-sources`](https://github.com/agentic-pse/pse-sources)). The
[plugin README](../plugin/README.md) owns installation and use, including the
standalone [checks](../plugin/README.md#standalone-checks-zero-external-services-required)
and the [readiness report](../plugin/README.md#check-your-machine).
[`docs/ARCHITECTURE.md`](ARCHITECTURE.md) owns the repository layout, skill
and reference structure, and design decisions. This guide owns contributor
validation. Public evaluation methodology lives in
[`agentic-pse/benchmarks`](https://github.com/agentic-pse/benchmarks); private
evaluation harnesses outside public repositories own live model-backed workflow
and routing evaluation and are never part of plugin validation.

## Validation and contributor checks

- **Offline source validation:** prepare the ignored `.venv` as documented
  below, then run `./scripts/validate.sh`. It checks package inventory and
  `kit.lock.json`, runs all unit, payload, doctrine, example, and offline BM25
  skill-trigger + 12 KB skill byte-cap tests (`tests/test_skill_triggers.py`),
  validates hook templates and the heptane dataset example, enforces
  `plugin/kit/check_prose.py` with zero terminology violations across `plugin/`,
  scans for unresolved placeholders, runs public hygiene, and syntax-checks
  tracked shell scripts with `bash -n`.
- **Shared kit lock and companion propagation:** `python3 scripts/sync-kit.py --check-lock`
  verifies that canonical `plugin/kit/` and repository-level kit helpers match
  `kit.lock.json`. When intentionally modifying a shared kit file in core,
  update `kit.lock.json` with `python3 scripts/sync-kit.py --write-lock` and
  propagate one-way to companion checkouts with
  `python3 scripts/sync-kit.py --sync-to <pse-visualize-checkout> --sync-to <pse-sources-checkout>`.
- **Public hygiene check:** `./.github/check-public-hygiene.sh` rejects local
  home paths and references to non-public repositories in tracked files.
- **Isolated installation check:**
  `python -m unittest discover -s tests/integration -p 'test_installation.py' -v`
- **Codex staging check:** `./scripts/sync-live.sh --check` stages the payload
  and verifies source identity without modifying host installations.
- **Explicit reviewed installation:** `./scripts/sync-live.sh --validate`
  installs `pse@pse` from this repository's marketplace into Codex, refreshes
  registered Claude Code copies from the same catalog, and refreshes existing
  user Stop-hook registrations in place. Antigravity copies are not touched;
  rerun the [install command](../plugin/references/hosts/antigravity.md). For
  repository-scoped hooks, rerun the
  [hook installer](../plugin/references/hosts/stop-hooks.md#install-move-and-diagnose)
  with `--repo` and the relevant `--agent`. Run `pse:setup` to reconcile the
  managed protocol in an existing project.

Prepare source-validation dependencies once without changing host state:

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements-validation.txt
./scripts/validate.sh
```

Do not run live installation while validating a change.
