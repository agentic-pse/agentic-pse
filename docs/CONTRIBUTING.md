# Agentic PSE contributor guide

This repository is the source for the `pse` core plugin. The
[plugin README](../plugin/README.md) owns installation and use, including the
standalone [checks](../plugin/README.md#standalone-checks-zero-external-services-required)
and the [readiness report](../plugin/README.md#check-your-machine).
[`docs/ARCHITECTURE.md`](ARCHITECTURE.md) owns the repository layout, skill
and reference structure, and design decisions. This guide owns contributor
validation. Private evaluation harnesses outside this repository own live
model-backed workflow and routing evaluation; they are never part of plugin
validation.

## Validation and contributor checks

- **Offline source validation:** prepare the ignored `.venv` as documented
  below, then run `./scripts/validate.sh`. It checks package inventory and
  `kit.lock.json`, runs all unit, payload, doctrine, example, and offline BM25
  skill-trigger + 12 KB skill byte-cap tests (`tests/test_skill_triggers.py`),
  validates hook templates and the heptane dataset example, enforces
  `plugin/kit/check_prose.py` with zero terminology violations across `plugin/`,
  scans for unresolved placeholders, runs public hygiene, and syntax-checks
  tracked shell scripts with `bash -n`.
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
