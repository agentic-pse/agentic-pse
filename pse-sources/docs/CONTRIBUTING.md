# Agentic PSE Sources contributor guide

This repository is the source for the `pse-sources` plugin and `pse-zotero/`.
The [plugin README](../plugin/README.md) owns installation and use.
[`docs/ARCHITECTURE.md`](ARCHITECTURE.md) owns repository layout and design
decisions. This guide owns contributor validation.

## Validation and contributor checks

- **Offline plugin validation:** prepare `.venv` as below, then run
  `./scripts/validate.sh`. It checks package inventory and `kit.lock.json`, runs
  all unit, payload, trigger, citation-verifier (with mocked network),
  bibliography-sync, and figure-digitization tests, enforces
  `plugin/kit/check_prose.py` across `plugin/`, scans for unresolved
  placeholders, runs `.github/check-public-hygiene.sh`, and syntax-checks
  tracked shell scripts with `bash -n`.
- **Offline `pse-zotero` validation:** `(cd pse-zotero && UV_LOCKED=1 ./scripts/validate.sh)`
- **Isolated installation check:**
  `python -m unittest discover -s tests/integration -p 'test_installation.py' -v`
- **Explicit reviewed installation:** `./scripts/sync-live.sh --validate`
  builds and deploys the `pse-zotero` wheel into `~/.local/share/pse/zotero`
  (`~/.local/bin/pse-zotero` and `zotero-companion`), installs
  `pse-sources@pse-sources` into Codex, and refreshes registered Claude Code
  copies with transactional rollback.

```bash
uv venv .venv --python 3.11
uv pip install --python .venv/bin/python -r requirements-validation.txt
./scripts/validate.sh
```

Do not run live installation while validating a change.
