#!/usr/bin/env python3
"""Install the stable PSE hook runtime and opt PSE repositories into it."""

from __future__ import annotations

import argparse
from contextlib import contextmanager
import hashlib
import json
import itertools
import os
from pathlib import Path
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import tomllib

from pse_hook_common import context_root, find_records_dir, nearest_context, render_protocol
from setup_scientific_project import routing_report


ROOT = Path(__file__).resolve().parents[2]
RUNTIME_SOURCE = ROOT / "scripts/workflow/pse-test-gate.py"
COMMON_SOURCE = ROOT / "scripts/workflow/pse_hook_common.py"
CONTRACT_SOURCE = ROOT / "kit/pse_contract.py"
PROSE_SOURCE = ROOT / "kit/check_prose.py"
MANUSCRIPT_SOURCE = ROOT / "kit/manuscript_text.py"
BANNED_SOURCE = ROOT / "kit/BANNED.md"
AUTHORITY_SOURCE = ROOT / "scripts/workflow/check_analysis_authority.py"
CONFIG_SOURCES = {
    "codex": ROOT / "assets/workflow/codex/hooks.json",
    "claude": ROOT / "assets/workflow/codex/hooks.json",
    "antigravity": ROOT / "assets/workflow/antigravity/hooks.json",
}
EVENT = "Stop"
ANTIGRAVITY_HOOK = "pse-test-gate"  # the one named hook PSE owns in an Antigravity hooks.json
FORBIDDEN = ("plugins/cache", "PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT")
RUNTIME_DIRECTORY = Path(".local/share/pse/hooks")
# Files earlier versions installed for the retired session-entry hooks.
RETIRED_RUNTIME = ("setup_scientific_project.py", "assets/workflow/protocol.md", "assets/workflow/project/AGENTS.md",
                   "pse-scientific-stance.txt", "pse-source-commit")
# Codex descriptions earlier versions wrote; any other text is the user's and stays.
RETIRED_DESCRIPTIONS = ("Check scientific prose and report test changes at Stop",
                        "Refresh the scientific stance; review completion and report prose/test changes at Stop")
CODEX_TIMEOUT = 30
NO_HOOKS_LISTED = "Codex lists no PSE hooks for this repository (project not trusted in Codex, or hooks disabled)"
SKIPPED_UNTRUSTED = "Codex will skip these hooks until they are trusted (run /hooks in the Codex TUI)"
CONFIG_PATHS = {"codex": Path(".codex/hooks.json"), "claude": Path(".claude/settings.json"),
                "antigravity": Path(".agents/hooks.json")}
# User-level registrations (--user), relative to $HOME.
USER_CONFIG_PATHS = {**CONFIG_PATHS, "antigravity": Path(".gemini/config/hooks.json")}
CONFIG_HOME_VARIABLES = {"codex": "CODEX_HOME", "claude": "CLAUDE_CONFIG_DIR"}


class InstallError(RuntimeError):
    pass


def handlers(data: dict, agent: str) -> list[tuple[str, dict]]:
    """Every (event, handler) in a host's hook configuration."""
    found = []
    if agent == "antigravity":  # {name: {"enabled": bool, event: [handler or {"matcher", "hooks"}]}}
        specifications = list(data.values())
    else:
        specifications = [{event: groups for event, groups in data.get("hooks", {}).items() if event != "state"}]
    for specification in specifications:
        if not isinstance(specification, dict):
            raise ValueError("hooks must be an object")
        for event, entries in specification.items():
            if agent == "antigravity" and event == "enabled":
                continue
            if not isinstance(entries, list):
                raise ValueError(f"invalid hook event: {event}")
            for entry in entries:
                flat = agent == "antigravity" and isinstance(entry, dict) and "hooks" not in entry
                group = [entry] if flat else entry.get("hooks") if isinstance(entry, dict) else None
                if not isinstance(group, list) or not all(isinstance(handler, dict) for handler in group):
                    raise ValueError(f"invalid hook group: {event}")
                found += [(event, handler) for handler in group]
    return found


def validate_sources() -> None:
    for source in (RUNTIME_SOURCE, COMMON_SOURCE, CONTRACT_SOURCE, PROSE_SOURCE, MANUSCRIPT_SOURCE, AUTHORITY_SOURCE):
        compile(source.read_text(encoding="utf-8"), str(source), "exec")
    render_protocol("analysis", "scientist")  # the protocol template and skill routes must be readable
    for agent, source in CONFIG_SOURCES.items():
        text = source.read_text(encoding="utf-8")
        try:
            registered = [(event, handler.get("type"), handler.get("command")) for event, handler in handlers(json.loads(text), agent)]
        except (AttributeError, ValueError) as exc:
            raise InstallError(f"invalid {agent} hook configuration: {exc}") from exc
        if registered != [(EVENT, "command", guarded_command(EVENT))]:
            raise InstallError(f"{agent} hook configuration must register only the guarded PSE {EVENT} command")
        if any(term in text for term in FORBIDDEN):
            raise InstallError(f"{agent} hook configuration depends on a plugin or cache path")
    if (ROOT / "hooks/hooks.json").exists() or (ROOT / "hooks.json").exists():
        raise InstallError("plugin-bundled hooks must remain absent")


def check_target(target: Path) -> None:
    if any(path.is_symlink() for path in (target, *target.parents)):
        raise InstallError(f"refusing symlink hook target: {target}")
    if target.exists() and not target.is_file():
        raise InstallError(f"hook target is not a file: {target}")


def atomic_write(target: Path, content: bytes, mode: int) -> None:
    check_target(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary_name = tempfile.mkstemp(prefix=f".{target.name}.", dir=target.parent)
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
            stream.flush()
            os.fsync(stream.fileno())
        temporary.chmod(mode)
        os.replace(temporary, target)
    finally:
        temporary.unlink(missing_ok=True)


def runtime_files(home: Path):
    directory = home.resolve() / RUNTIME_DIRECTORY
    sources = [
        (RUNTIME_SOURCE, "pse-test-gate.py", 0o755),
        (COMMON_SOURCE, "pse_hook_common.py", 0o644),
        (CONTRACT_SOURCE, "pse_contract.py", 0o644),
        (PROSE_SOURCE, "check_prose.py", 0o644),
        (MANUSCRIPT_SOURCE, MANUSCRIPT_SOURCE.name, 0o644),
        (AUTHORITY_SOURCE, AUTHORITY_SOURCE.name, 0o644),
        (BANNED_SOURCE, "pse-BANNED.md", 0o644),
        (ROOT / "assets/workflow/protocol.md", "pse-protocol.md", 0o644),
        (ROOT / "assets/workflow/skill-routing.txt", "pse-skill-routing.txt", 0o644),
        (ROOT / "packs.json", "pse-packs.json", 0o644),
    ]
    flat_manifest = ROOT / ".pse-install-manifest.json"
    if flat_manifest.is_file():
        sources.append((flat_manifest, "pse-install-manifest.json", 0o644))
    return tuple((source.read_bytes(), directory / name, mode) for source, name, mode in sources)


def check_runtime_targets(home: Path, replace: bool):
    files = runtime_files(home)
    # Check every target before replacing any shared runtime file.
    for content, target, _ in files:
        check_target(target)
        if target.exists() and target.read_bytes() != content and not replace:
            raise InstallError(f"stable hook differs: {target}; use --replace-runtime for a deliberate hook update")
    directory = home.resolve() / RUNTIME_DIRECTORY
    retired_names = list(RETIRED_RUNTIME)
    if not (ROOT / ".pse-install-manifest.json").is_file():
        retired_names.append("pse-install-manifest.json")
    retired = [directory / name for name in retired_names if replace and (directory / name).exists()]
    for target in retired:
        check_target(target)
    return files, directory, retired


def install_runtime(home: Path, replace: bool) -> list[tuple[Path, str]]:
    files, directory, retired = check_runtime_targets(home, replace)
    results = []
    for content, target, mode in files:
        if target.is_file() and target.read_bytes() == content:
            results.append((target, "unchanged"))
            continue
        atomic_write(target, content, mode)
        results.append((target, "installed"))
    for target in retired:
        target.unlink()
        results.append((target, "removed"))
        for parent in target.parents:
            if parent == directory or any(parent.iterdir()):
                break
            parent.rmdir()
    return results


def project_root(path: Path) -> Path:
    path = path.resolve()
    result = subprocess.run(
        ["git", "-C", str(path), "rev-parse", "--show-toplevel"],
        capture_output=True, text=True, check=False, timeout=5,
    )
    if result.returncode:
        raise InstallError(f"not a Git repository: {path}")
    repository = Path(result.stdout.strip()).resolve()
    found = nearest_context(path, repository)
    if found is None:
        raise InstallError(f"no PSE context at or above: {path}")
    return context_root(found)


def configuration(agent: str) -> dict:
    config = json.loads(CONFIG_SOURCES[agent].read_text(encoding="utf-8"))
    return {"hooks": config["hooks"]} if agent == "claude" else config


def guarded_command(event: str) -> str:
    script = f'"$HOME/{(RUNTIME_DIRECTORY / "pse-test-gate.py").as_posix()}"'
    return f"[ ! -f {script} ] || python3 {script} {event}"


def owned_commands(event: str) -> dict[str, Path]:
    """Current guarded command plus earlier unguarded forms, so reinstalls replace them."""
    owned = {}
    for relative in (
        RUNTIME_DIRECTORY / "pse-test-gate.py",
        Path(".codex/hooks/pse-test-gate.py"),
    ):
        script = f'"$HOME/{relative.as_posix()}"'
        for python in ("python3", "/usr/bin/python3"):
            owned[f"{python} {script} {event}"] = relative
        owned[f"[ ! -f {script} ] || python3 {script} {event}"] = relative
    return owned


def is_owned(event: str, handler: object) -> bool:
    return isinstance(handler, dict) and handler.get("type") == "command" and handler.get("command") in owned_commands(event)


def drop_owned(hooks: dict, keep: str | None = None) -> None:
    """Remove recognized PSE handlers from every event but keep, and the groups and events that leaves empty."""
    for event, groups in list(hooks.items()):
        if not isinstance(groups, list):
            raise InstallError(f"invalid hook event: {event}")
        retained = []
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                raise InstallError(f"invalid hook group: {event}")
            remaining = [h for h in group["hooks"] if event == keep or not is_owned(event, h)]
            if remaining:
                retained.append({**group, "hooks": remaining})
        if retained:
            hooks[event] = retained
        else:
            del hooks[event]


def read_configuration(target: Path) -> dict:
    check_target(target)
    result = json.loads(target.read_text()) if target.exists() else {}
    if not isinstance(result, dict):
        raise InstallError(f"invalid hook configuration: {target}")
    return result


def merged_configuration(target: Path, agent: str, add: bool = True) -> dict:
    """The target's configuration with recognized PSE handlers replaced (add) or removed."""
    result = read_configuration(target)
    desired = configuration(agent)
    if agent == "antigravity":
        previous = result.get(ANTIGRAVITY_HOOK)
        if not add:
            result.pop(ANTIGRAVITY_HOOK, None)
            return result
        # Reinstalling refreshes the command; it does not turn a hook the user switched off back on.
        switched = {"enabled": previous["enabled"]} if isinstance(previous, dict) and "enabled" in previous else {}
        return {**result, ANTIGRAVITY_HOOK: {**switched, **desired[ANTIGRAVITY_HOOK]}}
    if not isinstance(result.get("hooks", {}), dict):
        raise InstallError(f"invalid hook configuration: {target}")
    hooks = result.setdefault("hooks", {})
    drop_owned(hooks)
    if not add:
        return result
    for event, groups in desired["hooks"].items():
        hooks.setdefault(event, []).extend(groups)
    if agent == "codex" and result.get("description") in (None, *RETIRED_DESCRIPTIONS):
        result["description"] = desired["description"]
    return result


def write_registration(target: Path, agent: str, add: bool) -> tuple[Path, str]:
    content = (json.dumps(merged_configuration(target, agent, add), indent=2) + "\n").encode()
    if target.is_file() and target.read_bytes() == content or not add and not target.exists():
        return target, "unchanged"
    if agent == "codex":
        write_keeping_codex_trust(target, content, 0o644)
    else:
        atomic_write(target, content, 0o644)
    return target, "installed" if add else "removed"


def install_repository(path: Path, agent: str = "codex", add: bool = True) -> tuple[Path, str]:
    return write_registration(project_root(path) / CONFIG_PATHS[agent], agent, add)


@contextmanager
def codex_app_server(codex: str, client_name: str):
    deadline = time.monotonic() + CODEX_TIMEOUT
    try:
        proc = subprocess.Popen([codex, "app-server"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, text=True)
    except OSError as exc:
        raise InstallError(f"codex app-server could not start: {exc}") from exc
    lines: queue.Queue = queue.Queue()
    threading.Thread(target=lambda: ([lines.put(line) for line in proc.stdout], lines.put(None)),
                     daemon=True).start()
    identifiers = itertools.count(1)

    def send(message: dict) -> None:
        proc.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
        proc.stdin.flush()

    def call(method: str, params: dict) -> dict:
        identifier = next(identifiers)
        send({"id": identifier, "method": method, "params": params})
        while True:
            try:
                line = lines.get(timeout=max(deadline - time.monotonic(), 0))
            except queue.Empty:
                raise InstallError(f"codex app-server timed out after {CODEX_TIMEOUT} s") from None
            if line is None:
                raise InstallError("codex app-server exited early")
            try:
                reply = json.loads(line)
            except ValueError:
                continue
            if reply.get("id") == identifier:
                if "error" in reply:
                    raise InstallError(f"codex app-server rejected {method}: {reply['error']}")
                return reply["result"]

    try:
        call("initialize", {"clientInfo": {"name": client_name, "version": "0"}})
        send({"method": "initialized"})
        yield call
    except (OSError, KeyError, IndexError, TypeError) as exc:
        raise InstallError(f"unexpected codex app-server exchange: {exc!r}") from exc
    finally:
        proc.kill()
        proc.wait()


def codex_cli() -> str:
    # PSE_CODEX_BIN selects the Codex CLI (as in sync-live.sh); trust lands in that CLI's CODEX_HOME.
    codex = shutil.which(os.environ.get("PSE_CODEX_BIN", "codex"))
    if codex is None:
        raise InstallError("codex CLI not found")
    return codex


def codex_hooks(call, root: Path, sources: tuple[Path, ...]) -> list[dict]:
    targets = {path.resolve() for path in sources}
    return [hook for hook in call("hooks/list", {"cwds": [str(root)]})["data"][0]["hooks"]
            if Path(hook["sourcePath"]).resolve() in targets]


def record_codex_state(call, updates: dict[str, dict[str, object]]) -> None:
    call("config/value/write", {
        "keyPath": "hooks.state", "mergeStrategy": "upsert", "filePath": None, "expectedVersion": None,
        "value": updates})


def record_codex_trust(call, hooks: list[dict]) -> None:
    record_codex_state(call, {hook["key"]: {"trusted_hash": hook["currentHash"]} for hook in hooks})


def codex_pse_hooks(root: Path, trust: bool, source: Path | tuple[Path, ...] | None = None) -> tuple[list[dict], list[str]]:
    """List PSE hooks from one registration source or a selected set of sources.

    With trust=True, persist trust for the ones not yet trusted and return the refreshed
    list plus the keys newly trusted. Talks to `codex app-server` (JSON-RPC over stdio).
    """
    sources = source if isinstance(source, tuple) else (source or root / CONFIG_PATHS["codex"],)
    owned = owned_commands(EVENT)
    with codex_app_server(codex_cli(), "pse-hooks") as call:
        def listing() -> list[dict]:
            return [hook for hook in codex_hooks(call, root, sources) if hook["command"] in owned]

        hooks = listing()
        pending = [hook for hook in hooks if hook["trustStatus"] != "trusted"]
        if trust and pending:
            record_codex_trust(call, pending)
            hooks = listing()
        return hooks, [hook["key"] for hook in pending] if trust else []


def other_hook_positions(data: dict) -> dict[tuple[str, int, int], object]:
    return {(event, i, j): handler for event, groups in data.get("hooks", {}).items()
            for i, group in enumerate(groups) for j, handler in enumerate(group["hooks"]) if not is_owned(event, handler)}


def normalize_event(name: str) -> str:
    return name.replace("_", "").lower()


def hooks_by_slot(hooks: list[dict]) -> dict[tuple[str, int, int], dict]:
    by_slot: dict[tuple[str, int, int], dict] = {}
    for hook in hooks:
        parts = hook.get("key", "").rsplit(":", 3)
        if len(parts) != 4:
            continue
        try:
            by_slot[(normalize_event(parts[1]), int(parts[2]), int(parts[3]))] = hook
        except ValueError:
            continue
    return by_slot


def surviving_slot_map(before: dict, after: dict) -> dict[tuple[str, int, int], tuple[str, int, int]]:
    """Map each surviving handler needing state carry-over from its new slot to its pre-write slot."""
    mapping: dict[tuple[str, int, int], tuple[str, int, int]] = {}
    old_hooks, new_hooks = before.get("hooks", {}), after.get("hooks", {})
    for event in set(old_hooks) & set(new_hooks):
        norm = normalize_event(event)
        for owned_flag in (False, True):
            old_slots = [((norm, i, j), handler) for i, group in enumerate(old_hooks[event])
                         for j, handler in enumerate(group["hooks"]) if is_owned(event, handler) is owned_flag]
            new_slots = [((norm, i, j), handler) for i, group in enumerate(new_hooks[event])
                         for j, handler in enumerate(group["hooks"]) if is_owned(event, handler) is owned_flag]
            for (new_slot, new_handler), (old_slot, old_handler) in zip(new_slots, old_slots):
                if new_slot != old_slot or old_handler != new_handler:
                    mapping[new_slot] = old_slot
    return mapping


def codex_state_updates(
    before: dict[tuple[str, int, int], dict],
    after: dict[tuple[str, int, int], dict],
    slot_map: dict[tuple[str, int, int], tuple[str, int, int]],
) -> dict[str, dict[str, object]]:
    """State entries needed so each surviving handler keeps its pre-write trust and enabled state."""
    updates: dict[str, dict[str, object]] = {}
    for new_slot, old_slot in slot_map.items():
        old, new = before.get(old_slot), after.get(new_slot)
        if old is None or new is None:
            raise InstallError(NO_HOOKS_LISTED if not before or not after else "Codex did not list every surviving hook")
        old_trusted, new_trusted = old["trustStatus"] == "trusted", new["trustStatus"] == "trusted"
        old_enabled, new_enabled = bool(old.get("enabled", True)), bool(new.get("enabled", True))
        if old_trusted == new_trusted and old_enabled == new_enabled:
            continue
        entry: dict[str, object] = {}
        if old_trusted:
            entry["trusted_hash"] = new["currentHash"]
        elif new_trusted:
            # Clear a stale hash inherited from an earlier handler that occupied this slot.
            entry["trusted_hash"] = ""
        if not old_enabled or old_enabled != new_enabled:
            entry["enabled"] = old_enabled
        updates[new["key"]] = entry
    return updates


def write_keeping_codex_trust(target: Path, content: bytes, mode: int, *, required: bool = False) -> None:
    """Write a Codex hook file and carry over each surviving hook's trust and enabled state.

    Codex keys hook state by position, so removing or shifting a PSE group would leave a later
    user hook untrusted or inherit another slot's enabled/trust state. Fail cleanly (without
    mutating target) whenever a shift or migration cannot be carried over in Codex.
    """
    original = target.read_bytes() if target.is_file() else None
    old_data = json.loads(original) if original is not None else None
    new_data = json.loads(content)
    shifted = old_data is not None and other_hook_positions(old_data) != other_hook_positions(new_data)
    if not required and not shifted:
        atomic_write(target, content, mode)
        return
    slot_map = surviving_slot_map(old_data or {}, new_data)
    if not slot_map:
        atomic_write(target, content, mode)
        return
    root = target.resolve().parent.parent
    written = False
    before: dict[tuple[str, int, int], dict] = {}
    attempted_updates: dict[str, dict[str, object]] = {}
    try:
        with codex_app_server(codex_cli(), "pse-hooks") as call:
            before = hooks_by_slot(codex_hooks(call, root, (target,)))
            if any(old_slot not in before for old_slot in slot_map.values()):
                raise InstallError(NO_HOOKS_LISTED if not before else "Codex did not list every surviving hook")
            atomic_write(target, content, mode)
            written = True
            updates = codex_state_updates(before, hooks_by_slot(codex_hooks(call, root, (target,))), slot_map)
            if updates:
                attempted_updates = updates
                record_codex_state(call, updates)
                if codex_state_updates(before, hooks_by_slot(codex_hooks(call, root, (target,))), slot_map):
                    raise InstallError("Codex did not retain state for every hook")
                print(f"Restored Codex hook state for {len(updates)} handlers.")
    except InstallError as exc:
        if written and original is not None:
            atomic_write(target, original, mode)
        if attempted_updates:
            # Best-effort restore of pre-write Codex state on any slot mutated before the failure.
            before_by_key = {hook["key"]: hook for hook in before.values()}
            restore = {
                key: (
                    {
                        "trusted_hash": old["currentHash"] if old["trustStatus"] == "trusted" else "",
                        "enabled": bool(old.get("enabled", True)),
                    }
                    if (old := before_by_key.get(key)) is not None
                    else {"trusted_hash": "", "enabled": True}
                )
                for key in attempted_updates
            }
            try:
                with codex_app_server(codex_cli(), "pse-hooks") as restore_call:
                    record_codex_state(restore_call, restore)
            except InstallError:
                pass
        raise InstallError(f"cannot carry over Codex hook trust: {exc}") from exc


def user_config_path(home: Path, agent: str, *, respect_env: bool = True) -> Path:
    path = home.resolve() / USER_CONFIG_PATHS[agent]
    override = os.environ.get(CONFIG_HOME_VARIABLES.get(agent, "")) if respect_env else None
    return (Path(override).expanduser() if override else path.parent).resolve() / path.name


def codex_trust_report(root: Path, home: Path, *, user_dir: Path | None = None) -> dict:
    """Read-only trust status of PSE hooks registered at repository or user level."""
    user_hooks = (user_dir or (home / ".codex")) / "hooks.json"
    sources = tuple(path for path in (root / CONFIG_PATHS["codex"], user_hooks) if path.is_file())
    if not sources:
        return {"status": "unknown", "sources": [], "reason": "no repository or user hook registration"}
    try:
        hooks, _ = codex_pse_hooks(root, trust=False, source=sources)
    except InstallError as exc:
        return {"status": "unknown", "sources": [str(path) for path in sources], "reason": str(exc)}
    if not hooks:
        return {"status": "unknown", "sources": [str(path) for path in sources], "reason": NO_HOOKS_LISTED}
    status = "trusted" if all(h["trustStatus"] == "trusted" for h in hooks) else "untrusted"
    sources = sorted({h["sourcePath"] for h in hooks})
    return {"status": status, "sources": sources, "hooks": {h["key"]: h["trustStatus"] for h in hooks}}


def diagnose_configuration(target: Path, home: Path, agent: str) -> dict:
    report = {"path": str(target), "exists": None, "registrations": [], "saved_pse_state": {}}
    try:
        check_target(target)
        report["exists"] = target.is_file()
        if not report["exists"]:
            return report
        text = target.read_text()
        data = tomllib.loads(text) if target.suffix == ".toml" else json.loads(text)
        if agent == "antigravity":
            if "enabled" in data.get(ANTIGRAVITY_HOOK, {}):
                report["saved_pse_state"][ANTIGRAVITY_HOOK] = {"enabled": data[ANTIGRAVITY_HOOK]["enabled"]}
        else:
            for key, state in data.get("hooks", {}).get("state", {}).items():
                if key.startswith("pse@") and isinstance(state, dict):
                    report["saved_pse_state"][key] = {"enabled": state.get("enabled")}
        for event, handler in handlers(data, agent):
            command = handler.get("command", "")
            if not isinstance(command, str):
                raise ValueError(f"invalid hook command: {event}")
            if handler.get("type", "command") != "command" or "pse-test-gate.py" not in command:
                continue
            relative = owned_commands(event).get(command)
            entry = {"event": event, "command": command, "target": None,
                     "target_exists": None, "recognized": relative is not None, "retired": event != EVENT}
            if relative is not None:
                installed = home / relative
                entry["target"] = str(installed)
                entry["legacy"] = relative.parent != RUNTIME_DIRECTORY
                try:
                    check_target(installed)
                    entry["target_exists"] = installed.is_file()
                except InstallError as exc:
                    entry["error"] = str(exc)
            report["registrations"].append(entry)
    except (InstallError, OSError, ValueError, AttributeError, TypeError) as exc:
        report["error"] = str(exc)
    return report


def diagnose(path: Path, home: Path, agent: str, *, respect_env: bool = True) -> dict:
    root = project_root(path)
    home = home.resolve()
    user = user_config_path(home, agent, respect_env=respect_env)
    user_dir = user.parent
    routing = routing_report(root)
    target = root / CONFIG_PATHS[agent]
    runtime = []
    for content, installed, _ in runtime_files(home):
        try:
            check_target(installed)
        except InstallError as exc:
            runtime.append({"path": str(installed), "matches_source": False,
                            "sha256": None, "error": str(exc)})
            continue
        runtime.append({"path": str(installed), "matches_source": installed.is_file()
                        and installed.read_bytes() == content,
                        "sha256": hashlib.sha256(installed.read_bytes()).hexdigest() if installed.is_file() else None})
    paths = {
        "codex": [user, user_dir / "config.toml", target, root / ".codex/config.toml"],
        "claude": [user, target, root / ".claude/settings.local.json"],
        "antigravity": [user, target],
    }[agent]
    sources = [diagnose_configuration(source, home, agent) for source in paths]
    selected = next(source for source in sources if source["path"] == str(target))
    current = False
    if selected.get("exists") and "error" not in selected:
        try:
            current = json.loads(target.read_text()) == merged_configuration(target, agent)
        except (InstallError, OSError, ValueError) as exc:
            selected["error"] = str(exc)
    opened = {
        "codex": "Fresh Codex check: open a new session in this repository, run /hooks, confirm the PSE Stop hook is listed and trusted",
        "claude": "Fresh Claude Code check: open a new session in this repository, run /hooks, confirm the PSE Stop hook is listed",
        "antigravity": "Fresh Antigravity check: open a new conversation in this repository",
    }[agent]
    fresh_session_check = (f"{opened}, then have the agent create a new scratch file "
                           f"{find_records_dir(root).as_posix()}/pse-hook-check-<random>.md, never an existing path, containing `The schema "
                           "changed.` and finish its turn. The Stop hook returns the agent to work with \"avoid "
                           "'schema'\"; then delete only that scratch file.")
    trust = {"codex_hook_trust": codex_trust_report(root, home, user_dir=user_dir)} if agent == "codex" else {}
    return {**trust, "agent": agent, "project": str(root), "configuration": str(target),
            "configuration_current": current, "configuration_sources": sources,
            "inspection_home": str(home), "home_matches_environment": home == Path.home().resolve(),
            "runtime": runtime, "dependencies": {name: shutil.which(name) for name in ("agy" if agent == "antigravity" else agent, "python3", "git")},
            "managed_protocol": {
                "block": routing["block"],
                "repository_role": routing["repository_role"],
                "agent_role": routing["agent_role"] or "missing",
                "missing": routing["missing"],
                "satisfied": routing["satisfied"],
            },
            "trust_and_activation": "unverified: installed files and registrations do not prove host trust, active-session loading, or observed hook execution",
            "fresh_session_check": fresh_session_check,
            "not_inspected": ["plugin-bundled hooks", "managed and ancestor configuration", "active task loaded state"],
            "scope": "on-disk files only; command targets use inspection_home, while execution uses the host's HOME; saved plugin disables do not disable project hooks"}


def trust_codex_hooks(root: Path, source: Path | None = None) -> None:
    """Best effort: the registration stays in place if Codex trust cannot be recorded."""
    try:
        hooks, newly = codex_pse_hooks(root, trust=True, source=source)
    except InstallError as exc:
        print(f"warning: could not record Codex hook trust: {exc}. {SKIPPED_UNTRUSTED}", file=sys.stderr)
        return
    for hook in hooks:
        label = "trusted" if hook["key"] in newly else "already " + hook["trustStatus"]
        print(f"{label}: {hook['key']}")
    if not hooks or any(h["trustStatus"] != "trusted" for h in hooks):
        print(f"warning: {NO_HOOKS_LISTED if not hooks else 'some PSE hooks are not trusted'}. {SKIPPED_UNTRUSTED}",
              file=sys.stderr)


def migrate_user_registration(home: Path, agent: str, target: Path) -> None:
    """Refresh an installed Stop handler in place, drop retired PSE events, and add no registration."""
    if agent == "antigravity" or not target.is_file():
        return  # PSE never registered an earlier Antigravity form
    data = read_configuration(target)
    before = json.dumps(data)
    hooks = data.get("hooks", {})
    if not isinstance(hooks, dict):
        raise InstallError(f"invalid hook configuration: {target}")
    drop_owned(hooks, keep=EVENT)
    current = configuration(agent)["hooks"][EVENT][0]["hooks"][0]
    for group in hooks.get(EVENT, []):
        for handler in group["hooks"]:
            if is_owned(EVENT, handler):
                handler.update(current)
                if agent == "codex" and data.get("description") in RETIRED_DESCRIPTIONS:
                    data["description"] = configuration(agent)["description"]
    if json.dumps(data) == before:
        return
    check_runtime_targets(home, replace=True)
    content, mode = (json.dumps(data, indent=2) + "\n").encode(), target.stat().st_mode & 0o777
    if agent == "codex":
        write_keeping_codex_trust(target, content, mode, required=True)
    else:
        atomic_write(target, content, mode)
    install_runtime(home, replace=True)
    print(f"migrated: {target}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, default=None)
    parser.add_argument("--replace-runtime", action="store_true")
    parser.add_argument("--repo", type=Path, action="append", default=[])
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--agent", choices=tuple(CONFIG_PATHS), default="codex")
    parser.add_argument("--diagnose", action="store_true", help="read-only installation report; does not run hooks")
    parser.add_argument("--user", action="store_true",
                        help="register in the user configuration under --home, active in every PSE repository")
    parser.add_argument("--migrate-user", action="store_true",
                        help="refresh an existing user Stop hook in place and drop retired PSE events, adding no registration")
    parser.add_argument("--remove", action="store_true",
                        help="remove the PSE registrations from --repo targets or the user configuration")
    args = parser.parse_args()
    explicit_home = args.home is not None
    home = (args.home if explicit_home else Path.home()).resolve()
    respect_env = not explicit_home
    try:
        validate_sources()
        if args.diagnose:
            print(json.dumps([diagnose(repo, home, args.agent, respect_env=respect_env)
                              for repo in (args.repo or [Path.cwd()])], indent=2))
            return 0
        if args.check:
            print("PSE hook sources validated")
            return 0
        user = user_config_path(home, args.agent, respect_env=respect_env)
        if args.migrate_user:
            migrate_user_registration(home, args.agent, user)
            return 0
        for repository in args.repo:
            merged_configuration(project_root(repository) / CONFIG_PATHS[args.agent], args.agent)
        if args.user:
            merged_configuration(user, args.agent)
        if args.remove:
            targets = [*(project_root(r) / CONFIG_PATHS[args.agent] for r in args.repo), *([user] if args.user else [])]
            for target in targets:
                target, status = write_registration(target, args.agent, add=False)
                print(f"{status}: {target}")
            return 0
        for target, status in install_runtime(home, args.replace_runtime):
            print(f"{status}: {target}")
        for repository in args.repo:
            target, status = install_repository(repository, args.agent)
            print(f"{status}: {target}")
            if args.agent == "codex":
                trust_codex_hooks(project_root(repository))
        if args.user:
            target, status = write_registration(user, args.agent, add=True)
            print(f"{status}: {target}")
            if args.agent == "codex":
                # User hooks are listed for any working directory; list from this one.
                trust_codex_hooks(Path.cwd().resolve(), source=user)
    except (InstallError, OSError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"PSE hook installation failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
