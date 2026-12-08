#!/usr/bin/env bash
set -euo pipefail

repo_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$repo_root"

PYTHONDONTWRITEBYTECODE=1 uv run pytest -q -p no:cacheprovider \
  -m 'not live'

plugin_package="$(mktemp --suffix=.xpi)"
trap 'rm -f -- "$plugin_package"' EXIT
uv run python scripts/build_plugin.py --output "$plugin_package" >/dev/null
node --test tests/test_plugin_plan.mjs

echo "PSE Zotero validation passed."
