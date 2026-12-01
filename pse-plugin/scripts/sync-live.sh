#!/usr/bin/env bash
set -euo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
runtime_target="$HOME/.local/share/pse/zotero"
runtime_bin_dir="$HOME/.local/bin"
runtime_commands=(pse-zotero zotero-companion)
legacy_runtime="$HOME/.local/share/cse/zotero"
# Keep commands in existing project scripts working when this installer owns
# the old entry point. Leave system or custom executables alone.
if [[ -L "$runtime_bin_dir/cse-zotero" && "$(readlink "$runtime_bin_dir/cse-zotero")" == "$legacy_runtime/bin/cse-zotero" ]]; then
  runtime_commands+=(cse-zotero)
fi
codex_bin="${PSE_CODEX_BIN-${CSE_CODEX_BIN-codex}}"

usage() {
  echo "Usage: $0 --check | $0 --validate" >&2
}

mode=""
case "${1:-}" in
  --check|--validate) [[ $# -eq 1 ]] || { usage; exit 2; }; mode="${1#--}" ;;
  *) usage; exit 2 ;;
esac

# The Zotero runtime is built from the sibling pse-zotero/ folder at the same
# commit as this plugin.
zotero_commit="$(git -C "$repository_root" rev-parse HEAD)"
if ! git -C "$repository_root/.." cat-file -e HEAD:pse-zotero/pyproject.toml 2>/dev/null; then
  echo "Zotero source capability unavailable: pse-zotero/pyproject.toml is not committed beside pse-plugin/." >&2
  exit 1
fi
command -v uv >/dev/null || { echo "Zotero runtime capability unavailable: uv is missing; install uv." >&2; exit 1; }
if [[ -z "${UV_CACHE_DIR:-}" ]]; then
  UV_CACHE_DIR="$(uv cache dir)"
fi
export UV_CACHE_DIR

if [[ "$mode" == validate && -n "$(git -C "$repository_root" status --porcelain -- .)" ]]; then
  echo "Refusing to deploy an uncommitted source tree." >&2
  exit 1
fi

if [[ "$mode" == validate ]]; then
  command -v "$codex_bin" >/dev/null || { echo "Codex plugin capability unavailable: supported codex CLI is missing." >&2; exit 1; }
  codex_state="$(python3 - "$repository_root" "$codex_bin" <<'PY'
import json, os, subprocess, sys, tomllib
from pathlib import Path
root = Path(sys.argv[1]).resolve()
config_path = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
config = tomllib.loads(config_path.read_text()) if config_path.is_file() else {}
registered = config.get("marketplaces", {})
plugins = config.get("plugins", {})

def codex(*args):
    return json.loads(subprocess.check_output([sys.argv[2], "plugin", *args, "--json"], text=True))

# Codex rejects listing any plugins when a registered local catalog is gone.
# Removing this unusable catalog leaves the legacy enablement for migration.
# The folder itself can outlive the catalog because ignored caches stay behind.
legacy = registered.get("cse", {})
source = legacy.get("source")
catalogs = (".claude-plugin/marketplace.json", ".agents/plugins/marketplace.json")
if legacy.get("source_type") == "local" and source and not any(
        (Path(source).expanduser() / catalog).is_file() for catalog in catalogs):
    codex("marketplace", "remove", "cse")

marketplaces = [item for item in codex("marketplace", "list").get("marketplaces", []) if item.get("name") == "pse"]
if marketplaces and Path(marketplaces[0].get("root", "")).resolve() not in (root, root.parent):
    raise SystemExit(f"Codex marketplace 'pse' is rooted at {marketplaces[0].get('root')}, not {root}; remove it with `codex plugin marketplace remove pse` first.")
entries = [entry for entry in codex("list").get("installed", []) if entry.get("installed")]
others = sorted({entry.get("pluginId") for entry in entries
                 if str(entry.get("pluginId", "")).split("@", 1)[0] == "pse" and entry.get("pluginId") != "pse@pse"})
if others:
    raise SystemExit(f"Another pse install would duplicate every skill: {others}; remove each with `codex plugin remove <id>` first.")
listed = {entry["pluginId"]: entry for entry in entries}
previous = next((plugins.get(name, listed.get(name)) for name in ("pse@pse", "cse@cse")
                 if name in plugins or name in listed), {})
# A local old registration may already report the new marketplace name if
# its source was updated in place. Only the TOML key identifies registration.
present = "pse" in registered if config_path.is_file() else bool(marketplaces)
print(int(present), int("pse@pse" in listed), str(previous.get("enabled", True)).lower())
PY
)"
  read -r marketplace_was_present pse_was_installed codex_enabled <<<"$codex_state"
fi

python3 "$repository_root/scripts/package_inventory.py" check pse
"$repository_root/scripts/validate.sh"

user_data_home="${XDG_DATA_HOME:-$HOME/.local/share}"
transaction="$(mktemp -d /tmp/pse-runtime.XXXXXX)"
export XDG_CACHE_HOME="$transaction/xdg-cache"
export XDG_DATA_HOME="$transaction/xdg-data"
runtime_source="$transaction/zotero-source"
runtime_wheels="$transaction/wheels"
runtime_venv="$transaction/venv"
unrelated="$transaction/unrelated"
mkdir -p "$runtime_source" "$runtime_wheels" "$unrelated"
trap 'rm -rf -- "$transaction"' EXIT

git -C "$repository_root/.." archive "$zotero_commit:pse-zotero" | tar -x -C "$runtime_source"

uv build --wheel --out-dir "$runtime_wheels" "$runtime_source" >/dev/null
uv venv "$runtime_venv" >/dev/null
uv pip install --python "$runtime_venv/bin/python" "$runtime_wheels"/*.whl >/dev/null
schema_result="$(cd "$unrelated" && "$runtime_venv/bin/pse-zotero" schema-validate "$runtime_source/examples/core-records.yaml" --json)"
python3 -c 'import json,sys; value=json.load(sys.stdin); raise SystemExit(0 if value.get("ok") is True else 1)' <<<"$schema_result"
alias_result="$(cd "$unrelated" && "$runtime_venv/bin/zotero-companion" schema-validate "$runtime_source/examples/core-records.yaml" --json)"
python3 -c 'import json,sys; value=json.load(sys.stdin); raise SystemExit(0 if value.get("ok") is True else 1)' <<<"$alias_result"
explicit_result="$(cd "$unrelated" && "$runtime_venv/bin/pse-zotero" schema-validate "$runtime_source/examples/thermophysical-record.yaml" --schema "$runtime_source/src/zotero_companion/schemas/linkml/thermophysical.yaml" --class ThermophysicalRecord --json)"
python3 -c 'import json,sys; value=json.load(sys.stdin); raise SystemExit(0 if value.get("ok") is True else 1)' <<<"$explicit_result"

plugin_commit="$(git -C "$repository_root" rev-parse HEAD)"
plugin_identity="$(python3 "$repository_root/scripts/package_inventory.py" stage pse "$transaction/pse" --commit "$plugin_commit")"
payload_sha256="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["runtimeTreeSha256"])' <<<"$plugin_identity")"
# Refresh the stable runtime and migrate only existing user registrations.
refresh_installed_hooks() {
  if [[ -d "$HOME/.local/share/pse/hooks" || -d "$HOME/.local/share/cse/hooks" ]]; then
    python3 "$repository_root/plugin/scripts/workflow/install_pse_hooks.py" --replace-runtime || return
  fi
  python3 "$repository_root/plugin/scripts/workflow/install_pse_hooks.py" --agent codex --migrate-user
}
identity_json() {
  python3 -c 'import json,sys; print(json.dumps({"payloadSha256":sys.argv[1],"pluginCommit":sys.argv[2],"runtime":sys.argv[3],"zoteroCommit":sys.argv[4]}, sort_keys=True))' "$payload_sha256" "$plugin_commit" "$1" "$zotero_commit"
}
if [[ "$mode" == check ]]; then
  registry_root="$transaction/data-registry/thermophysical/source/registry"
  analysis_dir="$transaction/analysis"
  mkdir -p "$registry_root"
  registration_result="$("$runtime_venv/bin/pse-zotero" data-register "$runtime_source/examples/data-register/package" --registry-root "$registry_root" --apply --json)"
  selection_result="$("$runtime_venv/bin/pse-zotero" data-select ds:registered-mea-density --resource observations.csv --analysis "$analysis_dir" --registry-root "$registry_root" --apply --json)"
  query_result="$("$runtime_venv/bin/pse-zotero" data-query "$analysis_dir/inputs/observations.csv" --sql "SELECT value, value_unit FROM records" --json)"
  python3 - "$registration_result" "$selection_result" "$query_result" "$analysis_dir" <<'PY'
import hashlib
import json
from pathlib import Path
import sys

registration, selection, query = (json.loads(value) for value in sys.argv[1:4])
analysis = Path(sys.argv[4])
input_path = analysis / "inputs/observations.csv"
lineage_path = analysis / "inputs/observations.csv.lineage.json"
if registration.get("mode") != "apply" or registration.get("record_id") != "ds:registered-mea-density":
    raise SystemExit("installed wheel did not register the repository fixture")
if selection.get("ok") is not True or selection.get("record_id") != "ds:registered-mea-density":
    raise SystemExit("installed wheel did not select the registered fixture")
if selection.get("input_path") != str(input_path) or selection.get("lineage_path") != str(lineage_path):
    raise SystemExit("installed wheel selected the fixture into an unexpected analysis path")
if query.get("table") != str(input_path) or query.get("rows") != [{"value": 1010.2, "value_unit": "kg/m3"}]:
    raise SystemExit("installed wheel query did not return the known fixture value")
if not input_path.is_file() or not lineage_path.is_file():
    raise SystemExit("installed wheel did not retain the selected input and lineage")
lineage = json.loads(lineage_path.read_text(encoding="utf-8"))
if lineage.get("record_id") != "ds:registered-mea-density":
    raise SystemExit("selected lineage has the wrong registered record")
if lineage.get("source", {}).get("locator") != {"kind": "table", "value": "Table 2, row 1"}:
    raise SystemExit("selected lineage lost the source table locator")
if lineage.get("composition_basis") != "pure component":
    raise SystemExit("selected lineage lost the composition basis")
if lineage.get("resource", {}).get("sha256") != hashlib.sha256(input_path.read_bytes()).hexdigest():
    raise SystemExit("selected lineage hash does not match the analysis input")
PY
  identity_json "installed wheel schema and data-register/data-select/query lineage checks passed"
  exit 0
fi

mkdir -p "$(dirname "$runtime_target")"
previous="$transaction/previous"
mkdir -p "$previous"
committed=0
runtime_swap_started=0
runtime_installed=0
acquired_bin_commands=()
marketplace_added=0
plugin_added=0

# Rollback restores the Zotero runtime and command entries, and undoes the
# Codex marketplace and pse@pse install only when this run created them. A local
# marketplace keeps no prior plugin snapshot, so a pse@pse that was already
# installed keeps the refreshed cache of this validated commit.
rollback() {
  local exit_status=$?
  if [[ "$committed" -eq 1 ]]; then
    rm -rf -- "$transaction"
    return "$exit_status"
  fi

  local rollback_failed=0
  if [[ "$runtime_installed" -eq 1 && ( -e "$runtime_target" || -L "$runtime_target" ) ]]; then
    if ! mv -- "$runtime_target" "$transaction/failed-runtime"; then
      echo "Rollback failed while preserving the installed Zotero runtime." >&2
      rollback_failed=1
    fi
  fi
  if [[ "$runtime_swap_started" -eq 1 && -e "$previous/runtime" ]]; then
    if ! mv -- "$previous/runtime" "$runtime_target"; then
      echo "Rollback failed while restoring the Zotero runtime." >&2
      rollback_failed=1
    fi
  fi

  if [[ "${#acquired_bin_commands[@]}" -gt 0 ]]; then
    mkdir -p "$transaction/failed-bin"
    for command in "${acquired_bin_commands[@]}"; do
      current="$runtime_bin_dir/$command"
      backup="$previous/bin/$command"
      if [[ -e "$current" || -L "$current" ]]; then
        if ! mv -- "$current" "$transaction/failed-bin/$command"; then
          echo "Rollback failed while preserving the new $command entry." >&2
          rollback_failed=1
          continue
        fi
      fi
      if [[ -e "$backup" || -L "$backup" ]]; then
        if ! mv -- "$backup" "$current"; then
          echo "Rollback failed while restoring the prior $command entry." >&2
          rollback_failed=1
        fi
      fi
    done
  fi

  if [[ "$plugin_added" -eq 1 && "$pse_was_installed" -eq 0 ]]; then
    if ! "$codex_bin" plugin remove pse@pse --json >/dev/null; then
      echo "Rollback failed while removing pse@pse." >&2
      rollback_failed=1
    fi
  elif [[ "$plugin_added" -eq 1 ]]; then
    echo "pse@pse was already installed; it stays installed with this commit's refreshed cache." >&2
  fi
  if [[ "$marketplace_added" -eq 1 ]]; then
    if ! "$codex_bin" plugin marketplace remove pse --json >/dev/null; then
      echo "Rollback failed while removing the pse marketplace registration." >&2
      rollback_failed=1
    fi
  fi

  if [[ "$rollback_failed" -ne 0 ]]; then
    echo "Rollback failed; transaction preserved at $transaction for recovery." >&2
    return "$exit_status"
  fi
  rm -rf -- "$transaction"
  return "$exit_status"
}
trap rollback EXIT

runtime_swap_started=1
if [[ -e "$runtime_target" || -L "$runtime_target" ]]; then
  mv -- "$runtime_target" "$previous/runtime"
else
  touch "$previous/runtime.absent"
fi
mkdir -p "$previous/bin" "$runtime_bin_dir"
for command in "${runtime_commands[@]}"; do
  if [[ "${PSE_FAIL_AT-${CSE_FAIL_AT-}}" == "bin-backup:before:$command" ]]; then
    echo "Injected failure at bin-backup:before:$command" >&2
    exit 1
  fi
  if [[ -e "$runtime_bin_dir/$command" || -L "$runtime_bin_dir/$command" ]]; then
    mv -- "$runtime_bin_dir/$command" "$previous/bin/$command"
  else
    touch "$previous/bin/$command.absent"
  fi
  acquired_bin_commands+=("$command")
done

runtime_installed=1
uv venv "$runtime_target" >/dev/null
# Chrome loads the unpacked agent Connector from inside the runtime; keep it.
if [[ -d "$previous/runtime/zotero-connector-agent" ]]; then
  cp -a -- "$previous/runtime/zotero-connector-agent" "$runtime_target/"
fi
uv pip install --python "$runtime_target/bin/python" "$runtime_wheels"/*.whl >/dev/null
for command in "${runtime_commands[@]}"; do
  entry_point="$command"
  [[ "$command" != "cse-zotero" ]] || entry_point="pse-zotero"
  [[ -x "$runtime_target/bin/$entry_point" ]] || {
    echo "Zotero runtime capability unavailable: installed $command entry point is missing." >&2
    exit 1
  }
  ln -s "$runtime_target/bin/$entry_point" "$runtime_bin_dir/$command"
  [[ -x "$runtime_bin_dir/$command" ]] || {
    echo "Zotero runtime capability unavailable: $runtime_bin_dir/$command is not executable." >&2
    exit 1
  }
done
installed_result="$(cd "$unrelated" && "$runtime_bin_dir/pse-zotero" schema-validate "$runtime_source/examples/core-records.yaml" --json)"
python3 -c 'import json,sys; value=json.load(sys.stdin); raise SystemExit(0 if value.get("ok") is True else 1)' <<<"$installed_result"
installed_alias_result="$(cd "$unrelated" && "$runtime_bin_dir/zotero-companion" schema-validate "$runtime_source/examples/core-records.yaml" --json)"
python3 -c 'import json,sys; value=json.load(sys.stdin); raise SystemExit(0 if value.get("ok") is True else 1)' <<<"$installed_alias_result"

# Codex reads this repository's marketplace; `plugin add` recopies the local
# `./plugin` source into the Codex cache, so it both installs and refreshes.
if [[ "$marketplace_was_present" -eq 0 ]]; then
  "$codex_bin" plugin marketplace add "$repository_root" --json >/dev/null
  marketplace_added=1
fi
plugin_added=1
"$codex_bin" plugin add pse@pse --json >/dev/null
if [[ "${PSE_FAIL_AT-${CSE_FAIL_AT-}}" == "late:after-install" ]]; then
  echo "Injected failure at late:after-install" >&2
  exit 1
fi

# Verify the replacements before retiring the old Codex registration. Once
# retirement can begin, rollback must keep the verified install usable.
python3 "$repository_root/scripts/check-installed.py" --refresh-claude --codex-enabled "$codex_enabled" --defer-codex-retirement
committed=1
if ! python3 "$repository_root/scripts/check-installed.py" --retire-legacy-codex; then
  echo "PSE installation verified; rerun sync-live.sh --validate to finish legacy Codex cleanup." >&2
  exit 1
fi
# Migrate known user-owned files only when there is no newer copy.
python3 - "$user_data_home" <<'PYTHON'
import os
import sys
from pathlib import Path

home = Path.home()
config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config")
for root, paths in (
    (config, ("config.toml", "manuscripts.toml")),
    (Path(sys.argv[1]), ("latex-manuals",)),
):
    for path in paths:
        old, new = root / "cse" / path, root / "pse" / path
        if old.exists() and not new.exists() and not new.is_symlink():
            new.parent.mkdir(parents=True, exist_ok=True)
            old.rename(new)
PYTHON
refresh_installed_hooks || echo "Installed PSE hook refresh failed (exit $?); installation itself succeeded." >&2
identity_json "installed wheel and schema checks passed"
echo "Installed pse@pse from the repository marketplace (Codex, and Claude Code where registered) and the Zotero runtime."
