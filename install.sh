#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
SOURCE_DIR="$SCRIPT_DIR/pse-plugin/plugin"

PAYLOAD_ITEMS=(
  ".codex-plugin"
  ".claude-plugin"
  "BANNED.md"
  "LICENSE"
  "README.md"
  "assets"
  "references"
  "scripts"
  "skills"
)

MANAGED_ITEMS=(
  "${PAYLOAD_ITEMS[@]}"
  "pse-source-commit"
)

usage() {
  cat <<'EOF'
Usage: ./install.sh --target <dir> [--copy | --symlink] [--force] [--dry-run]

Install the Agentic PSE plugin payload (pse-plugin/plugin/) into a chosen
directory for any coding agent or IDE that reads SKILL.md and AGENTS.md.

Options:
  --target <dir>   Destination directory for the installed plugin (required).
  --copy           Copy the plugin payload into --target (default).
  --symlink        Create a symlink at --target pointing to pse-plugin/plugin/.
  --force          Replace an existing symlink (in --symlink mode) or replace
                   managed PSE payload entries in an existing PSE directory
                   (in --copy mode). Refuses targets containing unrelated files.
  --dry-run        Print planned actions without changing the filesystem.
  -h, --help       Show this help message and exit.

Common target examples:
  Shared local install:     ./install.sh --target ~/.local/share/agentic-pse
  Cursor workspace:         ./install.sh --target /path/to/project/.cursor/skills/pse
  Gemini CLI / Antigravity: ./install.sh --target /path/to/project/.gemini/skills/pse
  OpenCode workspace:       ./install.sh --target /path/to/project/.opencode/skills/pse
  Windsurf workspace:       ./install.sh --target /path/to/project/.windsurf/skills/pse
  GitHub Copilot workspace: ./install.sh --target /path/to/project/.github/skills/pse

Notes:
  - Copies the complete plugin/ directory so relative links from skills/ to
    references/, BANNED.md, and scripts/ remain intact.
  - Requires only standard bash and tar; no dependency on uv, Python,
    pse-zotero, or a host CLI.
EOF
}

die() {
  printf 'install.sh: %s\n' "$*" >&2
  exit 1
}

# Resolve a path without requiring GNU realpath -m (portable to macOS and Linux).
normalize_path() {
  local raw="$1"
  local candidate="$raw"
  if [[ "$candidate" != /* ]]; then
    candidate="$PWD/$candidate"
  fi
  # Strip trailing slashes except root '/'.
  while [[ "$candidate" != "/" && "$candidate" == */ ]]; do
    candidate="${candidate%/}"
  done

  local existing="$candidate"
  local suffix=""
  while [[ ! -e "$existing" && ! -L "$existing" ]]; do
    local base
    base="$(basename "$existing")"
    local parent
    parent="$(dirname "$existing")"
    if [[ "$parent" == "$existing" ]]; then
      break
    fi
    if [[ -z "$suffix" ]]; then
      suffix="$base"
    else
      suffix="$base/$suffix"
    fi
    existing="$parent"
  done

  local resolved_existing=""
  if [[ -d "$existing" && ! -L "$existing" ]]; then
    resolved_existing="$(cd "$existing" && pwd -P)"
  else
    local existing_parent
    existing_parent="$(dirname "$existing")"
    local existing_base
    existing_base="$(basename "$existing")"
    if [[ -d "$existing_parent" ]]; then
      resolved_existing="$(cd "$existing_parent" && pwd -P)"
      if [[ "$resolved_existing" == "/" ]]; then
        resolved_existing="/$existing_base"
      else
        resolved_existing="$resolved_existing/$existing_base"
      fi
    else
      resolved_existing="$existing"
    fi
  fi

  if [[ -z "$suffix" ]]; then
    printf '%s\n' "$resolved_existing"
  elif [[ "$resolved_existing" == "/" ]]; then
    printf '/%s\n' "$suffix"
  else
    printf '%s/%s\n' "$resolved_existing" "$suffix"
  fi
}

is_managed_name() {
  local name="$1"
  local item
  for item in "${MANAGED_ITEMS[@]}"; do
    if [[ "$name" == "$item" ]]; then
      return 0
    fi
  done
  return 1
}

check_safe_target() {
  local raw="$1"
  local abs="$2"

  [[ -n "$raw" ]] || die "--target must not be empty."
  [[ "$raw" != "." && "$raw" != ".." ]] || die "Refusing unsafe target: $raw"
  [[ "$abs" != "/" ]] || die "Refusing unsafe target: /"

  if [[ -n "${HOME:-}" ]]; then
    local abs_home
    abs_home="$(normalize_path "$HOME")"
    [[ "$abs" != "$abs_home" ]] || die "Refusing unsafe target: \$HOME ($abs_home)"
  fi

  [[ "$abs" != "$SCRIPT_DIR" ]] || die "Refusing target equal to repository root: $SCRIPT_DIR"
  [[ "$abs" != "$SCRIPT_DIR/pse-plugin" ]] || die "Refusing target equal to pse-plugin source directory."
  [[ "$abs" != "$SOURCE_DIR" ]] || die "Refusing target equal to plugin source directory: $SOURCE_DIR"

  case "$abs" in
    "$SOURCE_DIR"/*)
      die "Refusing target inside plugin source directory: $abs"
      ;;
  esac
  case "$SOURCE_DIR" in
    "$abs"/*)
      die "Refusing target that is an ancestor of the plugin source directory: $abs"
      ;;
  esac
}

TARGET=""
MODE="copy"
FORCE=0
DRY_RUN=0

while (( $# > 0 )); do
  case "$1" in
    --target)
      (( $# >= 2 )) || die "--target requires a directory argument."
      TARGET="$2"
      shift 2
      ;;
    --target=*)
      TARGET="${1#--target=}"
      shift
      ;;
    --copy)
      MODE="copy"
      shift
      ;;
    --symlink)
      MODE="symlink"
      shift
      ;;
    --force)
      FORCE=1
      shift
      ;;
    --dry-run)
      DRY_RUN=1
      shift
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      die "Unknown option: $1 (run with --help for usage)"
      ;;
  esac
done

[[ -n "$TARGET" ]] || die "Missing required --target <dir> option (run with --help for usage)."
[[ -d "$SOURCE_DIR/skills" && -d "$SOURCE_DIR/references" ]] || die "Plugin source payload not found at $SOURCE_DIR"

ABS_TARGET="$(normalize_path "$TARGET")"
check_safe_target "$TARGET" "$ABS_TARGET"

if [[ "$MODE" == "symlink" ]]; then
  if [[ -L "$ABS_TARGET" ]]; then
    if (( ! FORCE )); then
      die "Target symlink already exists: $ABS_TARGET (pass --force to replace it)"
    fi
    if (( DRY_RUN )); then
      printf '[dry-run] Would unlink existing symlink: %s\n' "$ABS_TARGET"
      printf '[dry-run] Would symlink %s -> %s\n' "$ABS_TARGET" "$SOURCE_DIR"
      exit 0
    fi
    unlink "$ABS_TARGET"
  elif [[ -e "$ABS_TARGET" ]]; then
    die "Target already exists and is not a symlink: $ABS_TARGET (refusing to replace a real file or directory in --symlink mode)"
  else
    if (( DRY_RUN )); then
      printf '[dry-run] Would create parent directory: %s\n' "$(dirname "$ABS_TARGET")"
      printf '[dry-run] Would symlink %s -> %s\n' "$ABS_TARGET" "$SOURCE_DIR"
      exit 0
    fi
    mkdir -p "$(dirname "$ABS_TARGET")"
  fi

  ln -s "$SOURCE_DIR" "$ABS_TARGET"
  printf 'Symlinked Agentic PSE plugin: %s -> %s\n' "$ABS_TARGET" "$SOURCE_DIR"
  exit 0
fi

# --copy mode
EXISTING_MANAGED=()
REMOVE_SYMLINK=0

if [[ -L "$ABS_TARGET" ]]; then
  if (( ! FORCE )); then
    die "Target already exists as a symlink: $ABS_TARGET (pass --force to replace it)"
  fi
  REMOVE_SYMLINK=1
elif [[ -e "$ABS_TARGET" && ! -d "$ABS_TARGET" ]]; then
  die "Target exists and is not a directory: $ABS_TARGET"
elif [[ -d "$ABS_TARGET" ]]; then
  shopt -s nullglob dotglob
  entries=("$ABS_TARGET"/*)
  shopt -u nullglob dotglob
  if (( ${#entries[@]} > 0 )); then
    if (( ! FORCE )); then
      die "Target directory is not empty: $ABS_TARGET (pass --force to replace an existing PSE install)"
    fi
    for entry in "${entries[@]}"; do
      base="$(basename "$entry")"
      if ! is_managed_name "$base"; then
        die "Refusing --force on $ABS_TARGET: unexpected non-PSE entry '$base' found"
      fi
      EXISTING_MANAGED+=("$entry")
    done
  fi
fi

if (( DRY_RUN )); then
  if (( REMOVE_SYMLINK )); then
    printf '[dry-run] Would unlink existing symlink: %s\n' "$ABS_TARGET"
  fi
  for entry in "${EXISTING_MANAGED[@]}"; do
    printf '[dry-run] Would replace managed entry: %s\n' "$entry"
  done
  printf '[dry-run] Would copy Agentic PSE payload from %s to %s\n' "$SOURCE_DIR" "$ABS_TARGET"
  exit 0
fi

if (( REMOVE_SYMLINK )); then
  unlink "$ABS_TARGET"
fi

for entry in "${EXISTING_MANAGED[@]}"; do
  if [[ -L "$entry" ]]; then
    unlink "$entry"
  elif [[ -d "$entry" ]]; then
    rm -r -- "$entry"
  elif [[ -e "$entry" ]]; then
    rm -- "$entry"
  fi
done

mkdir -p "$ABS_TARGET"
(cd "$SOURCE_DIR" && tar --exclude='__pycache__' --exclude='*.pyc' --exclude='*.pyo' -cf - "${PAYLOAD_ITEMS[@]}") | (cd "$ABS_TARGET" && tar -xf -)

printf 'Installed Agentic PSE plugin to %s\n' "$ABS_TARGET"
printf 'Next: run `python3 %s/scripts/workflow/check_readiness.py` or see %s/references/hosts/generic.md\n' "$ABS_TARGET" "$ABS_TARGET"
