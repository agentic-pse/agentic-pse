#!/usr/bin/env bash
set -euo pipefail

repository_root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
runtime_target="$HOME/.local/share/pse/zotero"
runtime_bin_dir="$HOME/.local/bin"
runtime_commands=(pse-zotero zotero-companion)
codex_bin="${PSE_CODEX_BIN-codex}"
plugin_name="pse-sources"
marketplace_name="pse-sources"
plugin_id="${plugin_name}@${marketplace_name}"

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
repo_prefix="$(git -C "$repository_root" rev-parse --show-prefix)"
zotero_tree="${zotero_commit}:${repo_prefix}pse-zotero"
if ! git -C "$repository_root" cat-file -e "${zotero_tree}/pyproject.toml" 2>/dev/null; then
  echo "Zotero source capability unavailable: pse-zotero/pyproject.toml is not committed in this repository." >&2
  exit 1
fi
command -v uv >/dev/null || { echo "Zotero runtime capability unavailable: uv is missing; install uv." >&2; exit 1; }
if [[ -z "${UV_CACHE_DIR:-}" ]]; then
  UV_CACHE_DIR="$(uv cache dir)"
fi
export UV_CACHE_DIR

if [[ "$mode" == validate && ( -n "$(git -C "$repository_root" status --porcelain --untracked-files=no -- .)" || -n "$(git -C "$repository_root" status --porcelain -- plugin scripts .claude-plugin)" ) ]]; then
  echo "Refusing to deploy an uncommitted source tree." >&2
  exit 1
fi

if [[ "$mode" == validate ]]; then
  command -v "$codex_bin" >/dev/null || { echo "Codex plugin capability unavailable: supported codex CLI is missing." >&2; exit 1; }
  codex_state="$(python3 - "$repository_root" "$codex_bin" "$plugin_name" "$marketplace_name" <<'PY'
import json, os, subprocess, sys, tomllib
from pathlib import Path
root = Path(sys.argv[1]).resolve()
plugin_name, marketplace_name = sys.argv[3], sys.argv[4]
plugin_id = f"{plugin_name}@{marketplace_name}"
config_path = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "config.toml"
config = tomllib.loads(config_path.read_text()) if config_path.is_file() else {}
registered = config.get("marketplaces", {})
plugins = config.get("plugins", {})

def codex(*args):
    return json.loads(subprocess.check_output([sys.argv[2], "plugin", *args, "--json"], text=True))

marketplaces = [item for item in codex("marketplace", "list").get("marketplaces", []) if item.get("name") == marketplace_name]
if marketplaces and Path(marketplaces[0].get("root", "")).resolve() != root:
    raise SystemExit(f"Codex marketplace '{marketplace_name}' is rooted at {marketplaces[0].get('root')}, not {root}; remove it with `codex plugin marketplace remove {marketplace_name}` first.")
entries = [entry for entry in codex("list").get("installed", []) if entry.get("installed")]
others = sorted({entry.get("pluginId") for entry in entries
                 if str(entry.get("pluginId", "")).split("@", 1)[0] == plugin_name and entry.get("pluginId") != plugin_id})
if others:
    raise SystemExit(f"Another {plugin_name} install would duplicate every skill: {others}; remove each with `codex plugin remove <id>` first.")
listed = {entry["pluginId"]: entry for entry in entries}
previous = plugins.get(plugin_id, listed.get(plugin_id, {}))
present = marketplace_name in registered if config_path.is_file() else bool(marketplaces)
print(int(present), int(plugin_id in listed), str(previous.get("enabled", True)).lower())
PY
)"
  read -r marketplace_was_present plugin_was_installed codex_enabled <<<"$codex_state"
fi

python3 "$repository_root/scripts/package_inventory.py" check "$plugin_name"
"$repository_root/scripts/validate.sh"

transaction="$(mktemp -d /tmp/pse-sources-runtime.XXXXXX)"
export XDG_CACHE_HOME="$transaction/xdg-cache"
export XDG_DATA_HOME="$transaction/xdg-data"
runtime_source="$transaction/zotero-source"
runtime_wheels="$transaction/wheels"
runtime_venv="$transaction/venv"
unrelated="$transaction/unrelated"
mkdir -p "$runtime_source" "$runtime_wheels" "$unrelated"
trap 'rm -rf -- "$transaction"' EXIT

git -C "$repository_root" archive "$zotero_tree" | tar -x -C "$runtime_source"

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
plugin_identity="$(python3 "$repository_root/scripts/package_inventory.py" stage "$plugin_name" "$transaction/$plugin_name" --commit "$plugin_commit")"
payload_sha256="$(python3 -c 'import json,sys; print(json.load(sys.stdin)["runtimeTreeSha256"])' <<<"$plugin_identity")"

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
codex_cache_dir="${CODEX_HOME:-$HOME/.codex}/plugins/cache/$marketplace_name/$plugin_name/local"
committed=0
runtime_swap_started=0
runtime_installed=0
acquired_bin_commands=()
marketplace_added=0
plugin_added=0
claude_refresh_started=0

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

  if [[ "$plugin_added" -eq 1 && "$plugin_was_installed" -eq 0 ]]; then
    if ! "$codex_bin" plugin remove "$plugin_id" --json >/dev/null; then
      echo "Rollback failed while removing $plugin_id." >&2
      rollback_failed=1
    fi
  elif [[ "$plugin_added" -eq 1 ]]; then
    if [[ -d "$previous/codex-cache" ]]; then
      if [[ -e "$codex_cache_dir" || -L "$codex_cache_dir" ]]; then
        if ! mv -- "$codex_cache_dir" "$transaction/failed-codex-cache"; then
          echo "Rollback failed while preserving the new $plugin_id cache." >&2
          rollback_failed=1
        fi
      fi
      if [[ ! -e "$codex_cache_dir" && ! -L "$codex_cache_dir" ]]; then
        mkdir -p "$(dirname "$codex_cache_dir")"
        if ! mv -- "$previous/codex-cache" "$codex_cache_dir"; then
          echo "Rollback failed while restoring the prior $plugin_id cache." >&2
          rollback_failed=1
        fi
      fi
    else
      echo "Rollback failed: prior $plugin_id cache backup is missing." >&2
      rollback_failed=1
    fi
  fi
  if [[ "$claude_refresh_started" -eq 1 && -f "$previous/claude-caches/manifest.json" ]]; then
    if ! python3 - "$previous/claude-caches/manifest.json" "$transaction/failed-claude-caches" <<'PY'
import json, shutil, sys
from pathlib import Path
records = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
failed_root = Path(sys.argv[2])
failed_root.mkdir(parents=True, exist_ok=True)
for idx, item in enumerate(records):
    if item.get("slot") and item.get("target"):
        slot, target = Path(item["slot"]), Path(item["target"])
        if target.exists() or target.is_symlink():
            shutil.move(str(target), str(failed_root / str(idx)))
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(slot), str(target))
    reg_slot = item.get("registry_slot")
    reg_target = item.get("registry_target")
    if reg_slot and reg_target and Path(reg_slot).is_file():
        shutil.copy2(reg_slot, reg_target)
PY
    then
      echo "Rollback failed while restoring the prior Claude Code $plugin_id cache." >&2
      rollback_failed=1
    fi
  fi
  if [[ "$marketplace_added" -eq 1 ]]; then
    if ! "$codex_bin" plugin marketplace remove "$marketplace_name" --json >/dev/null; then
      echo "Rollback failed while removing the $marketplace_name marketplace registration." >&2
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

if [[ "$marketplace_was_present" -eq 0 ]]; then
  "$codex_bin" plugin marketplace add "$repository_root" --json >/dev/null
  marketplace_added=1
fi
if [[ "$plugin_was_installed" -eq 1 && -d "$codex_cache_dir" ]]; then
  cp -a -- "$codex_cache_dir" "$previous/codex-cache"
fi
plugin_added=1
"$codex_bin" plugin add "$plugin_id" --json >/dev/null
if [[ "${PSE_FAIL_AT-}" == "late:after-install" ]]; then
  echo "Injected failure at late:after-install" >&2
  exit 1
fi

claude_bin="${PSE_CLAUDE_BIN-claude}"
if command -v "$claude_bin" >/dev/null 2>&1; then
  python3 - "$claude_bin" "$plugin_id" "$previous/claude-caches" <<'PY'
import json, os, shutil, subprocess, sys
from pathlib import Path
claude, plugin_id, backup_root = sys.argv[1], sys.argv[2], Path(sys.argv[3])
raw = os.environ.get("PSE_CLAUDE_CONFIG_DIRS")
homes = raw.split(os.pathsep) if raw is not None else [os.environ.get("CLAUDE_CONFIG_DIR"), str(Path.home() / ".claude")]
seen_paths = set()
seen_regs = set()
records = []
for home in [Path(h).resolve() for h in homes if h and Path(h).is_dir()]:
    reg_target = home / "plugins" / "installed_plugins.json"
    if reg_target.is_file() and reg_target not in seen_regs:
        seen_regs.add(reg_target)
        reg_slot = backup_root / f"installed_plugins_{len(records)}.json"
        reg_slot.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(reg_target, reg_slot)
        records.append({"registry_slot": str(reg_slot), "registry_target": str(reg_target)})
    proc = subprocess.run([claude, "plugin", "list", "--json"], env=os.environ | {"CLAUDE_CONFIG_DIR": str(home)}, text=True, capture_output=True)
    if proc.returncode != 0:
        continue
    try:
        entries = json.loads(proc.stdout)
    except ValueError:
        continue
    for entry in entries if isinstance(entries, list) else []:
        install_path = entry.get("installPath") if isinstance(entry, dict) and entry.get("id") == plugin_id else None
        if not install_path:
            continue
        target = Path(install_path).resolve()
        if target in seen_paths or not target.is_dir():
            continue
        seen_paths.add(target)
        slot = backup_root / str(len(records))
        slot.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(target, slot, symlinks=True)
        records.append({"slot": str(slot), "target": str(target)})
if records:
    backup_root.mkdir(parents=True, exist_ok=True)
    (backup_root / "manifest.json").write_text(json.dumps(records), encoding="utf-8")
PY
fi
claude_refresh_started=1
python3 "$repository_root/scripts/check-installed.py" --plugin "$plugin_name" --marketplace "$marketplace_name" --refresh-claude --codex-enabled "$codex_enabled"
if [[ "${PSE_FAIL_AT-}" == "late:after-check" ]]; then
  echo "Injected failure at late:after-check" >&2
  exit 1
fi
committed=1
identity_json "installed wheel and wiki-record-template checks passed"
echo "Installed $plugin_id from the repository marketplace (Codex, and Claude Code where registered) and the Zotero runtime."
