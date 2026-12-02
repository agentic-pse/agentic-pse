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

from pse_hook_common import nearest_context
from setup_scientific_project import routing_report, source_commit


ROOT = Path(__file__).resolve().parents[2]
RUNTIME_SOURCE = ROOT / "scripts/workflow/pse-test-gate.py"
COMMON_SOURCE = ROOT / "scripts/workflow/pse_hook_common.py"
PROSE_SOURCE = ROOT / "scripts/workflow/check_prose.py"
MANUSCRIPT_SOURCE = PROSE_SOURCE.with_name("manuscript_text.py")
SETUP_SOURCE = PROSE_SOURCE.with_name("setup_scientific_project.py")
STANCE_SOURCE = ROOT / "assets/workflow/scientific-stance.txt"
ROUTING_SOURCE = ROOT / "assets/workflow/skill-routing.txt"
CONFIG_SOURCE = ROOT / "assets/workflow/codex/hooks.json"
EVENTS = {"SessionStart", "SubagentStart", "UserPromptSubmit", "Stop"}
FORBIDDEN = ("plugins/cache", "PLUGIN_ROOT", "CLAUDE_PLUGIN_ROOT")
RUNTIME_DIRECTORY = Path(".local/share/pse/hooks")
LEGACY_RUNTIME_DIRECTORY = Path(".local/share/cse/hooks")
CODEX_TIMEOUT = 30
NO_HOOKS_LISTED = "Codex lists no PSE hooks for this repository (project not trusted in Codex, or hooks disabled)"
SKIPPED_UNTRUSTED = "Codex will skip these hooks until they are trusted (run /hooks in the Codex TUI)"
CONFIG_PATHS = {"codex": Path(".codex/hooks.json"), "claude": Path(".claude/settings.json")}
# The same relative paths hold the user-level registration under $HOME (--user).


class InstallError(RuntimeError):
    pass


def validate_sources() -> None:
    for source in (RUNTIME_SOURCE, COMMON_SOURCE, PROSE_SOURCE, MANUSCRIPT_SOURCE, SETUP_SOURCE):
        compile(source.read_text(encoding="utf-8"), str(source), "exec")
    stance = STANCE_SOURCE.read_text(encoding="utf-8").strip()
    if not stance or len(stance.split()) > 180:
        raise InstallError("scientific stance must contain 1 to 180 words")
    if not ROUTING_SOURCE.read_text(encoding="utf-8").strip():
        raise InstallError("skill routing text must not be empty")
    config_text = CONFIG_SOURCE.read_text(encoding="utf-8")
    config = json.loads(config_text)
    hooks = config.get("hooks") if isinstance(config, dict) else None
    if not isinstance(hooks, dict) or set(hooks) != EVENTS:
        raise InstallError("project hook configuration does not define the four PSE events")
    for event, groups in hooks.items():
        if not isinstance(groups, list) or not groups:
            raise InstallError(f"invalid project hook configuration: {event}")
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                raise InstallError(f"invalid project hook group: {event}")
            for handler in group["hooks"]:
                if not isinstance(handler, dict) or handler.get("type") != "command" or not isinstance(handler.get("command"), str):
                    raise InstallError(f"invalid project hook handler: {event}")
    if any(term in config_text for term in FORBIDDEN):
        raise InstallError("project hook configuration depends on a plugin or cache path")
    if (ROOT / "hooks/hooks.json").exists():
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
    files = (
        (RUNTIME_SOURCE, directory / "pse-test-gate.py", 0o755),
        (COMMON_SOURCE, directory / "pse_hook_common.py", 0o644),
        (PROSE_SOURCE, directory / "check_prose.py", 0o644),
        (MANUSCRIPT_SOURCE, directory / MANUSCRIPT_SOURCE.name, 0o644),
        (SETUP_SOURCE, directory / SETUP_SOURCE.name, 0o644),
        *((ROOT / path, directory / path, 0o644) for path in
          ("assets/workflow/protocol.md", "assets/workflow/project/AGENTS.md")),
        (ROOT / "BANNED.md", directory / "pse-BANNED.md", 0o644),
        (STANCE_SOURCE, directory / "pse-scientific-stance.txt", 0o644),
        (ROUTING_SOURCE, directory / "pse-skill-routing.txt", 0o644),
    )
    return (
        *((source.read_bytes(), target, mode) for source, target, mode in files),
        ((source_commit() + "\n").encode("ascii"), directory / "pse-source-commit", 0o644),
    )


def install_runtime(home: Path, replace: bool) -> list[tuple[Path, str]]:
    files = runtime_files(home)
    # Check every target before replacing any shared runtime file.
    for content, target, _ in files:
        check_target(target)
        if target.exists() and target.read_bytes() != content and not replace:
            raise InstallError(f"stable hook differs: {target}; use --replace-runtime for a deliberate hook update")
    results = []
    for content, target, mode in files:
        if target.is_file() and target.read_bytes() == content:
            results.append((target, "unchanged"))
            continue
        atomic_write(target, content, mode)
        results.append((target, "installed"))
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
    return found.parents[2]


def configuration(agent: str) -> dict:
    config = json.loads(CONFIG_SOURCE.read_text(encoding="utf-8"))
    return {"hooks": config["hooks"]} if agent == "claude" else config


def owned_commands(event: str) -> dict[str, Path]:
    """Current guarded command plus earlier unguarded forms, so reinstalls replace them."""
    owned = {}
    for relative in (
        RUNTIME_DIRECTORY / "pse-test-gate.py",
        Path(".codex/hooks/pse-test-gate.py"),
        LEGACY_RUNTIME_DIRECTORY / "cse-test-gate.py",
        Path(".codex/hooks/cse-test-gate.py"),
    ):
        script = f'"$HOME/{relative.as_posix()}"'
        for python in ("python3", "/usr/bin/python3"):
            owned[f"{python} {script} {event}"] = relative
        owned[f"[ ! -f {script} ] || python3 {script} {event}"] = relative
    return owned


def merged_configuration(target: Path, agent: str, add: bool = True) -> dict:
    """The target's configuration with recognized PSE handlers replaced (add) or removed."""
    check_target(target)
    result = json.loads(target.read_text()) if target.exists() else {}
    if not isinstance(result, dict) or not isinstance(result.get("hooks", {}), dict):
        raise InstallError(f"invalid hook configuration: {target}")
    hooks = result.setdefault("hooks", {})
    for event, groups in list(hooks.items()):
        if not isinstance(groups, list):
            raise InstallError(f"invalid hook event: {event}")
        retained = []
        for group in groups:
            if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                raise InstallError(f"invalid hook group: {event}")
            owned = owned_commands(event)
            handlers = [h for h in group["hooks"] if not (
                isinstance(h, dict) and h.get("type") == "command" and h.get("command") in owned)]
            if handlers:
                retained.append({**group, "hooks": handlers})
        if retained:
            hooks[event] = retained
        else:
            del hooks[event]
    if not add:
        return result
    desired = configuration(agent)
    for event, groups in desired["hooks"].items():
        hooks.setdefault(event, []).extend(groups)
    if agent == "codex":
        legacy_description = desired["description"].replace("PSE", "CSE")
        if result.get("description") in (None, legacy_description):
            result["description"] = desired["description"]
    return result


def write_registration(target: Path, agent: str, add: bool) -> tuple[Path, str]:
    content = (json.dumps(merged_configuration(target, agent, add), indent=2) + "\n").encode()
    if target.is_file() and target.read_bytes() == content or not add and not target.exists():
        return target, "unchanged"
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


def codex_pse_hooks(root: Path, trust: bool, source: Path | tuple[Path, ...] | None = None,
                    trusted_keys: set[str] | None = None) -> tuple[list[dict], list[str]]:
    """List PSE hooks from one registration source or a selected set of sources.

    With trust=True, persist trust for the ones not yet trusted and return the refreshed
    list plus the keys newly trusted. Talks to `codex app-server` (JSON-RPC over stdio).
    """
    # PSE_CODEX_BIN selects the Codex CLI (as in sync-live.sh); trust lands in that CLI's CODEX_HOME.
    codex = shutil.which(os.environ.get("PSE_CODEX_BIN", os.environ.get("CSE_CODEX_BIN", "codex")))
    if codex is None:
        raise InstallError("codex CLI not found")
    sources = source if isinstance(source, tuple) else (source or root / CONFIG_PATHS["codex"],)
    targets = {path.resolve() for path in sources}
    owned = {command for event in EVENTS for command in owned_commands(event)}
    with codex_app_server(codex, "pse-hooks") as call:
        def listing() -> list[dict]:
            hooks = call("hooks/list", {"cwds": [str(root)]})["data"][0]["hooks"]
            return [h for h in hooks if Path(h["sourcePath"]).resolve() in targets and h["command"] in owned]

        hooks = listing()
        pending = [h for h in hooks if h["trustStatus"] != "trusted"
                   and (trusted_keys is None or h["key"] in trusted_keys)]
        if trust and pending:
            call("config/value/write", {
                "keyPath": "hooks.state", "mergeStrategy": "upsert", "filePath": None, "expectedVersion": None,
                "value": {h["key"]: {"trusted_hash": h["currentHash"]} for h in pending}})
            hooks = listing()
        return hooks, [h["key"] for h in pending] if trust else []


def user_config_dir(home: Path, agent: str, *, respect_env: bool = True) -> Path:
    if respect_env:
        override = os.environ.get("CODEX_HOME" if agent == "codex" else "CLAUDE_CONFIG_DIR")
        if override:
            return Path(override).expanduser().resolve()
    return (home.resolve() / CONFIG_PATHS[agent].parent).resolve()


def user_config_path(home: Path, agent: str, *, respect_env: bool = True) -> Path:
    return user_config_dir(home, agent, respect_env=respect_env) / CONFIG_PATHS[agent].name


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


def diagnose_configuration(target: Path, home: Path) -> dict:
    report = {"path": str(target), "exists": None, "registrations": [], "saved_pse_state": {}}
    try:
        check_target(target)
        report["exists"] = target.is_file()
        if not report["exists"]:
            return report
        text = target.read_text()
        data = tomllib.loads(text) if target.suffix == ".toml" else json.loads(text)
        hooks = data.get("hooks", {})
        if not isinstance(hooks, dict):
            raise ValueError("hooks must be an object")
        for key, state in hooks.get("state", {}).items():
            if key.startswith(("pse@", "cse@")) and isinstance(state, dict):
                report["saved_pse_state"][key] = {"enabled": state.get("enabled")}
        for event, groups in hooks.items():
            if event == "state":
                continue
            if not isinstance(groups, list):
                raise ValueError(f"invalid hook event: {event}")
            for group in groups:
                if not isinstance(group, dict) or not isinstance(group.get("hooks"), list):
                    raise ValueError(f"invalid hook group: {event}")
                for handler in group["hooks"]:
                    if not isinstance(handler, dict):
                        raise ValueError(f"invalid hook handler: {event}")
                    command = handler.get("command", "")
                    if not isinstance(command, str):
                        raise ValueError(f"invalid hook command: {event}")
                    if handler.get("type") != "command" or not any(name in command for name in ("pse-test-gate.py", "cse-test-gate.py")):
                        continue
                    relative = owned_commands(event).get(command)
                    entry = {"event": event, "command": command, "target": None,
                             "target_exists": None, "recognized": relative is not None}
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
    user_dir = user_config_dir(home, agent, respect_env=respect_env)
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
    paths = ([user_dir / "hooks.json", user_dir / "config.toml",
              root / ".codex/hooks.json", root / ".codex/config.toml"] if agent == "codex" else
             [user_dir / "settings.json", root / ".claude/settings.json", root / ".claude/settings.local.json"])
    sources = [diagnose_configuration(source, home) for source in paths]
    selected = next(source for source in sources if source["path"] == str(target))
    current = False
    if selected.get("exists") and "error" not in selected:
        try:
            current = json.loads(target.read_text()) == merged_configuration(target, agent)
        except (InstallError, OSError, ValueError) as exc:
            selected["error"] = str(exc)
    fresh_session_check = {
        "codex": "Fresh Codex check: open a new session in this repository, run /hooks, and verify SessionStart prints the PSE stance with the repository role, confirmed agent role, and AGENTS.md PSE Protocol pointer.",
        "claude": "Fresh Claude Code check: close the current session, open a new session in this repository with the plugin loaded, and verify SessionStart prints the PSE stance with the repository role, confirmed agent role, and AGENTS.md PSE Protocol pointer.",
    }[agent]
    trust = {"codex_hook_trust": codex_trust_report(root, home, user_dir=user_dir)} if agent == "codex" else {}
    return {**trust, "agent": agent, "project": str(root), "configuration": str(target),
            "configuration_current": current, "configuration_sources": sources,
            "inspection_home": str(home), "home_matches_environment": home == Path.home().resolve(),
            "runtime": runtime, "dependencies": {name: shutil.which(name) for name in (agent, "python3", "git")},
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
    """Rewrite installed legacy handlers in place and retain existing trust only."""
    check_target(target)
    if not target.is_file():
        return
    original = target.read_bytes()
    data = json.loads(original)
    current = configuration(agent)["hooks"]
    commands = {event: groups[0]["hooks"][0]["command"] for event, groups in current.items()}
    changed = False
    for event, groups in data.get("hooks", {}).items():
        if event not in commands:
            continue
        owned = owned_commands(event)
        for group in groups:
            for handler in group["hooks"]:
                path = owned.get(handler.get("command"))
                if handler.get("type") == "command" and path and path.name == "cse-test-gate.py":
                    handler["command"] = commands[event]
                    changed = True
    if not changed:
        return

    trusted = set()
    if agent == "codex":
        try:
            hooks, _ = codex_pse_hooks(Path.cwd().resolve(), trust=False, source=target)
            trusted = {hook["key"] for hook in hooks if hook["trustStatus"] == "trusted"}
        except InstallError as exc:
            # Keep the original configuration to permit a retry without losing
            # the trust information for its original command hashes.
            raise InstallError(f"cannot read legacy Codex hook trust: {exc}") from exc
    install_runtime(home, replace=True)
    atomic_write(target, (json.dumps(data, indent=2) + "\n").encode(), target.stat().st_mode & 0o777)
    if trusted:
        try:
            hooks, restored = codex_pse_hooks(Path.cwd().resolve(), trust=True, source=target, trusted_keys=trusted)
            if not trusted.issubset(hook["key"] for hook in hooks if hook["trustStatus"] == "trusted"):
                raise InstallError("Codex did not retain trust for all migrated user hooks")
            print(f"Restored Codex hook trust for {len(restored)} migrated handlers.")
        except InstallError:
            # The old trusted hashes still refer to these original bytes.
            atomic_write(target, original, target.stat().st_mode & 0o777)
            raise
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
                        help="rewrite existing legacy user hooks in place without adding new registrations")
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
                # User hooks are listed for any trusted working directory; list from this one.
                trust_codex_hooks(Path.cwd().resolve(), source=user)
    except (InstallError, OSError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        parser.exit(1, f"PSE hook installation failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
