#!/usr/bin/env bash
set -euo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
runtime_target="$HOME/.local/share/pse/zotero"
runtime_bin_dir="$HOME/.local/bin"
runtime_commands=(pse-zotero zotero-companion)
codex_bin="${PSE_CODEX_BIN-codex}"

usage() {
  echo "Usage: $0 --check | $0 --validate" >&2
}

mode=""
case "${1:-}" in
  --check|--validate) [[ $# -eq 1 ]] || { usage; exit 2; }; mode="${1#--}" ;;
  *) usage; exit 2 ;;
esac

# The Zotero runtime is built from the pse-zotero/ folder at the same
# commit as this plugin.
zotero_commit="$(git -C "$repository_root" rev-parse HEAD)"
if ! git -C "$repository_root" cat-file -e HEAD:pse-zotero/pyproject.toml 2>/dev/null; then
  echo "Zotero source capability unavailable: pse-zotero/pyproject.toml is not committed in this repository." >&2
  exit 1
fi
command -v uv >/dev/null || { echo "Zotero runtime capability unavailable: uv is missing; install uv." >&2; exit 1; }
if [[ -z "${UV_CACHE_DIR:-}" ]]; then
  UV_CACHE_DIR="$(uv cache dir)"
fi
export UV_CACHE_DIR

if [[ "$mode" == validate && ( -n "$(git -C "$repository_root" status --porcelain --untracked-files=no)" || -n "$(git -C "$repository_root" status --porcelain -- plugin scripts .claude-plugin)" ) ]]; then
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

marketplaces = [item for item in codex("marketplace", "list").get("marketplaces", []) if item.get("name") == "pse"]
if marketplaces and Path(marketplaces[0].get("root", "")).resolve() != root:
    raise SystemExit(f"Codex marketplace 'pse' is rooted at {marketplaces[0].get('root')}, not {root}; remove it with `codex plugin marketplace remove pse` first.")
entries = [entry for entry in codex("list").get("installed", []) if entry.get("installed")]
others = sorted({entry.get("pluginId") for entry in entries
                 if str(entry.get("pluginId", "")).split("@", 1)[0] == "pse" and entry.get("pluginId") != "pse@pse"})
if others:
    raise SystemExit(f"Another pse install would duplicate every skill: {others}; remove each with `codex plugin remove <id>` first.")
listed = {entry["pluginId"]: entry for entry in entries}
previous = plugins.get("pse@pse", listed.get("pse@pse", {}))
present = "pse" in registered if config_path.is_file() else bool(marketplaces)
print(int(present), int("pse@pse" in listed), str(previous.get("enabled", True)).lower())
PY
)"
  read -r marketplace_was_present pse_was_installed codex_enabled <<<"$codex_state"
fi

python3 "$repository_root/scripts/package_inventory.py" check pse
"$repository_root/scripts/validate.sh"

transaction="$(mktemp -d /tmp/pse-runtime.XXXXXX)"
export XDG_CACHE_HOME="$transaction/xdg-cache"
export XDG_DATA_HOME="$transaction/xdg-data"
runtime_source="$transaction/zotero-source"
runtime_wheels="$transaction/wheels"
runtime_venv="$transaction/venv"
unrelated="$transaction/unrelated"
mkdir -p "$runtime_source" "$runtime_wheels" "$unrelated"
trap 'rm -rf -- "$transaction"' EXIT

git -C "$repository_root" archive "$zotero_commit:pse-zotero" | tar -x -C "$runtime_source"

uv build --wheel --out-dir "$runtime_wheels" "$runtime_source" >/dev/null
uv venv "$runtime_venv" >/dev/null
uv pip install --python "$runtime_venv/bin/python" "$runtime_wheels"/*.whl >/dev/null
# Probe both entry points from an unrelated directory with a read-only command.
probe_runtime() {
  local command result
  for command in pse-zotero zotero-companion; do
    result="$(cd "$unrelated" && "$1/$command" wiki-record-template equation --json)"
    python3 -c 'import json,sys; value=json.load(sys.stdin); raise SystemExit(0 if value.get("read_only") is True and value.get("record", {}).get("record_type") == "equation" else 1)' <<<"$result"
  done
}
probe_runtime "$runtime_venv/bin"

plugin_commit="$(git -C "$repository_root" rev-parse HEAD)"
plugin_identity="$(python3 "$repository_root/scripts/package_inventory.py" stage pse "$transaction/pse" --commit "$plugin_commit")"
payload_sha256="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["runtimeTreeSha256"])' <<<"$plugin_identity")"
# Refresh the stable runtime and migrate only existing user registrations.
refresh_installed_hooks() {
  if [[ -d "$HOME/.local/share/pse/hooks" ]]; then
    python3 "$repository_root/plugin/scripts/workflow/install_pse_hooks.py" --replace-runtime || return
  fi
  python3 "$repository_root/plugin/scripts/workflow/install_pse_hooks.py" --agent codex --migrate-user
}
identity_json() {
  python3 -c 'import json,sys; print(json.dumps({"payloadSha256":sys.argv[1],"pluginCommit":sys.argv[2],"runtime":sys.argv[3],"zoteroCommit":sys.argv[4]}, sort_keys=True))' "$payload_sha256" "$plugin_commit" "$1" "$zotero_commit"
}
if [[ "$mode" == check ]]; then
  identity_json "installed wheel wiki-record-template checks passed"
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
  if [[ "${PSE_FAIL_AT-}" == "bin-backup:before:$command" ]]; then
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
  [[ -x "$runtime_target/bin/$command" ]] || {
    echo "Zotero runtime capability unavailable: installed $command entry point is missing." >&2
    exit 1
  }
  ln -s "$runtime_target/bin/$command" "$runtime_bin_dir/$command"
  [[ -x "$runtime_bin_dir/$command" ]] || {
    echo "Zotero runtime capability unavailable: $runtime_bin_dir/$command is not executable." >&2
    exit 1
  }
done
probe_runtime "$runtime_bin_dir"

# Codex reads this repository's marketplace; `plugin add` recopies the local
# `./plugin` source into the Codex cache, so it both installs and refreshes.
if [[ "$marketplace_was_present" -eq 0 ]]; then
  "$codex_bin" plugin marketplace add "$repository_root" --json >/dev/null
  marketplace_added=1
fi
plugin_added=1
"$codex_bin" plugin add pse@pse --json >/dev/null
if [[ "${PSE_FAIL_AT-}" == "late:after-install" ]]; then
  echo "Injected failure at late:after-install" >&2
  exit 1
fi

python3 "$repository_root/scripts/check-installed.py" --refresh-claude --codex-enabled "$codex_enabled"
committed=1
refresh_installed_hooks || echo "Installed PSE hook refresh failed (exit $?); installation itself succeeded." >&2
identity_json "installed wheel and wiki-record-template checks passed"
echo "Installed pse@pse from the repository marketplace (Codex, and Claude Code where registered) and the Zotero runtime."
