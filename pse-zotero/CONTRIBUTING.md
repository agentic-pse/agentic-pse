# Contributing to PSE Zotero

## Edit the right owner

- Python CLI and library behavior: `src/zotero_companion/`
- Packaged JSON schemas: `src/zotero_companion/schemas/json/`
- Native Zotero add-on: `zotero-plugin/`
- Build and validation entry points: `scripts/`
- Source-use guidance: `.agents/skills/`; acquisition eligibility and
  publisher/browser boundaries: `ZOTERO_ACQUISITION.md` (the single owner of
  that protocol)

The configured `wiki/` tree, and any legacy `data/` tree, represent retained or
generated corpus state. They are not package fixtures. Zotero remains the bibliographic
authority, and no software check should require a personal library or corpus.
A paper the user requests, or one an agent finds relevant and missing, routes
through the bounded `pse-zotero acquire` command; the contract documents that workflow and its
eligibility rules.

## Offline checks

From the `pse-zotero/` folder, run:

```bash
scripts/validate.sh
```

This validates Python behavior, the packaged schemas, and the native add-on without contacting Zotero, reading the configured corpus,
assuming a registry row count, or calling a model. Use
`scripts/check-library.sh` separately for explicit live-library/corpus checks;
it reports missing prerequisites before running them.

For a focused change, use the smallest relevant existing test, for example:

```bash
uv run pytest -q tests/test_wiki.py
uv run node --test tests/test_plugin_plan.mjs
```

## Package and add-on checks

The runtime has no third-party dependencies; `pytest` and `jsonschema` are
development-only. Build the add-on with:

```bash
uv run python scripts/build_plugin.py
```

Keep the add-on manifest and XPI identity unchanged when editing
`zotero-plugin/`. Do not install it or mutate Zotero as part of routine tests.
