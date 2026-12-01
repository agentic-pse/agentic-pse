# Contributing to PSE Zotero

## Edit the right owner

- Python CLI and library behavior: `src/zotero_companion/`
- Packaged LinkML and JSON schemas: `src/zotero_companion/schemas/`
- Controlled package examples: `examples/`
- Native Zotero add-on: `zotero-plugin/`
- Build and validation entry points: `scripts/`
- Source-use guidance: `.agent/skills/`; acquisition eligibility and
  publisher/browser boundaries: `ZOTERO_ACQUISITION.md` (the single owner of
  that protocol)

The configured `wiki/` and `data/` trees represent retained or generated
corpus state. They are not package fixtures. Zotero remains the bibliographic
authority, and no software check should require a personal library or corpus.
A paper the user requests, or one an agent finds relevant and missing, routes
through the bounded `pse-zotero acquire` command; the contract documents that workflow and its
eligibility rules.

## Offline checks

From the `pse-zotero/` folder, run:

```bash
scripts/validate.sh
```

This validates packaged schemas, controlled examples, Python behavior, and
the native add-on without contacting Zotero, reading the configured corpus,
assuming a registry row count, or calling a model. Use
`scripts/check-library.sh` separately for explicit live-library/corpus checks;
it reports missing prerequisites before running them.

For a focused change, use the smallest relevant existing test, for example:

```bash
uv run pytest -q tests/test_scientific_data.py
uv run node --test tests/test_plugin_plan.mjs
```

## Package and add-on checks

The CLI default schema is packaged and works from any working directory:

```bash
uv run pse-zotero schema-validate examples/core-records.yaml --json
uv run pse-zotero schema-validate examples/thermophysical-record.yaml \
  --schema src/zotero_companion/schemas/linkml/thermophysical.yaml \
  --class ThermophysicalRecord --json
uv run python scripts/build_plugin.py
```

Keep the add-on manifest and XPI identity unchanged when editing
`zotero-plugin/`. Do not install it or mutate Zotero as part of routine tests.

## Zotero update feed transition

Publish the same JSON at `pse-zotero/zotero-plugin/updates.json` and the
[legacy feed path](../cse-zotero/zotero-plugin/updates.json). Installed add-ons
use the path baked into their manifest to discover updates. Retire the legacy
feed once every supported installed build has had a supported upgrade path to
an add-on that advertises the new URL and the legacy builds are out of support.
