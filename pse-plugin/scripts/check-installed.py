#!/usr/bin/env python3
"""Verify that Codex and Claude Code have pse@pse installed from this repository's marketplace.

With --refresh-claude, first refresh each Claude Code copy from this checkout.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib

from package_inventory import ROOT, package, runtime_payload, source_root

sys.path.insert(0, str(ROOT / "plugin/scripts/workflow"))
from install_pse_hooks import codex_app_server, migrate_user_registration


def claude_config_dirs() -> list[Path]:
    """Claude Code config homes in use; PSE_CLAUDE_CONFIG_DIRS (os.pathsep-separated) overrides."""
    value = os.environ.get("PSE_CLAUDE_CONFIG_DIRS", os.environ.get("CSE_CLAUDE_CONFIG_DIRS"))
    homes = value.split(os.pathsep) if value is not None else [
        os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude",
        Path.home() / ".t3/provider-homes/claude",
    ]
    seen, result = set(), []
    for home in map(Path, homes):
        # Homes that share one plugins directory hold one copy.
        if home.is_dir() and (home / "plugins").resolve() not in seen:
            seen.add((home / "plugins").resolve())
            result.append(home)
    return result


PLUGIN_ID = "pse@pse"
LEGACY_ID = "cse@cse"


def claude_enabled(home: Path, entry: dict) -> bool:
    scope = entry["scope"]
    if scope == "user":
        settings = home / "settings.json"
    else:
        filename = {"project": "settings.json", "local": "settings.local.json"}[scope]
        settings = Path(entry["projectPath"]) / ".claude" / filename
    data = json.loads(settings.read_text()) if settings.is_file() else {}
    return data.get("enabledPlugins", {}).get(entry["id"], entry.get("enabled", True))


def claude_copies(claude: str, refresh: bool) -> list[dict]:
    def run(home: Path, *args: str, cwd: Path = ROOT) -> str:
        return subprocess.run([claude, "plugin", *args, "--json"], cwd=cwd,
                              env=os.environ | {"CLAUDE_CONFIG_DIR": str(home)},
                              text=True, capture_output=True, check=True).stdout

    source = runtime_payload(source_root(package("pse")))

    def verify(entry: dict, home: Path) -> None:
        installed = runtime_payload(Path(entry["installPath"]))
        # Claude leaves this marker in caches that it refreshes in place.
        installed.pop(".orphaned_at", None)
        if installed != source:
            raise RuntimeError(f"Claude copy {entry['installPath']} ({home}, {entry['scope']}) differs from the source payload")

    def scope_key(entry: dict) -> tuple[str, str | None]:
        return entry["scope"], entry.get("projectPath")

    report = []
    for home in claude_config_dirs():
        if refresh:
            migrate_user_registration(Path.home(), "claude", home / "settings.json")
        markets = {item["name"]: item for item in json.loads(run(home, "marketplace", "list"))}
        entries = json.loads(run(home, "list"))
        legacy = [entry for entry in entries if entry.get("id") == LEGACY_ID]
        if not refresh and (legacy or "cse" in markets):
            raise RuntimeError(f"Claude Code still has a legacy registration in {home}; run sync-live.sh --validate")
        marketplace = markets.get("pse")
        if marketplace:
            root = Path(marketplace.get("path") or marketplace.get("installLocation") or "").resolve()
            if root not in (ROOT, ROOT.parent):
                raise RuntimeError(f"Claude marketplace 'pse' in {home} is rooted at {root}, expected {ROOT} or {ROOT.parent}")
            if refresh:
                run(home, "marketplace", "update", "pse")
        elif legacy or "cse" in markets:
            run(home, "marketplace", "add", str(ROOT))
        else:
            report.append({"configDir": str(home), "state": "pse marketplace not registered; skipped"})
            continue

        installed = {scope_key(entry): entry for entry in entries if entry.get("id") == PLUGIN_ID}
        # Migrate independently scoped settings. The CLI's effective enabled flag
        # reflects its cwd, so read each scope's setting directly.
        for entry in legacy:
            scope, project_path = scope_key(entry)
            project = Path(project_path or ROOT)
            if not project.is_dir():
                raise RuntimeError(f"Cannot migrate Claude {scope} install in {home}: project {project} is missing")
            if (scope, project_path) not in installed:
                enabled = claude_enabled(home, entry)
                run(home, "install", PLUGIN_ID, "--scope", scope, cwd=project)
                if not enabled:
                    run(home, "disable", PLUGIN_ID, "--scope", scope, cwd=project)

        entries = json.loads(run(home, "list"))
        installed = {scope_key(entry): entry for entry in entries if entry.get("id") == PLUGIN_ID}
        for (scope, project_path), entry in installed.items():
            project = Path(project_path or ROOT)
            if not project.is_dir():
                report.append({"configDir": str(home), "scope": scope, "state": f"project {project} missing; skipped"})
                continue
            if refresh:
                run(home, "update", PLUGIN_ID, "--scope", scope, cwd=project)
            verify(entry, home)
            report.append({"configDir": str(home), "scope": scope, "installPath": entry["installPath"],
                           "enabled": claude_enabled(home, entry), "matchesSource": True})
        for entry in legacy:
            scope, project_path = scope_key(entry)
            if (scope, project_path) not in installed:
                raise RuntimeError(f"Claude installed check did not find the migrated {scope} scope in {home}")
            run(home, "uninstall", LEGACY_ID, "--scope", scope, cwd=Path(project_path or ROOT))
        if "cse" in markets:
            run(home, "marketplace", "remove", "cse")
    return report


def codex_config(home: Path) -> dict:
    config = home / "config.toml"
    return tomllib.loads(config.read_text()) if config.is_file() else {}


def set_codex_enabled(codex: str, enabled: bool) -> None:
    # The plugin CLI installs and removes plugins. Use the host config API
    # to transfer a prior enabled setting without rewriting the TOML file.
    with codex_app_server(codex, "pse-install") as call:
        result = call("config/value/write", {
            "keyPath": f'plugins."{PLUGIN_ID}".enabled', "value": enabled, "mergeStrategy": "replace",
            "filePath": None, "expectedVersion": None,
        })
        if result.get("status") != "ok":
            raise RuntimeError(f"Codex did not save the enabled setting for {PLUGIN_ID}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--refresh-claude", action="store_true", help="refresh Claude copies and complete the legacy migration")
    parser.add_argument("--codex-enabled", choices=("true", "false"), help="enabled state captured before refreshing Codex")
    args = parser.parse_args()
    refresh = args.refresh_claude
    codex = os.environ.get("PSE_CODEX_BIN", os.environ.get("CSE_CODEX_BIN", "codex"))
    claude = os.environ.get("PSE_CLAUDE_BIN", os.environ.get("CSE_CLAUDE_BIN", "claude"))
    codex_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    cache = codex_home / "plugins/cache/pse/pse/local"

    def run(*command: str) -> dict:
        return json.loads(subprocess.run([codex, "plugin", *command, "--json"], text=True,
                                         capture_output=True, check=True).stdout)

    try:
        config = codex_config(codex_home)
        plugins = config.get("plugins", {})
        listed = {entry["pluginId"]: entry for entry in run("list").get("installed", []) if entry.get("installed")}
        pse_ids = [identifier for identifier in listed if identifier.split("@", 1)[0] == "pse"]
        if pse_ids != [PLUGIN_ID]:
            raise RuntimeError(f"expected only {PLUGIN_ID} installed, found {pse_ids or 'none'}")
        entry = listed[PLUGIN_ID]
        legacy = LEGACY_ID in listed or LEGACY_ID in plugins
        legacy_market = "cse" in config.get("marketplaces", {}) or any(
            item["name"] == "cse" for item in run("marketplace", "list").get("marketplaces", []))
        if not refresh and (legacy or legacy_market):
            raise RuntimeError("Codex still has a legacy registration; run sync-live.sh --validate")
        marketplace = (entry.get("marketplaceSource") or {}).get("source")
        if not marketplace or Path(marketplace).resolve() not in (ROOT, ROOT.parent):
            raise RuntimeError(f"{PLUGIN_ID} comes from {marketplace}, expected {ROOT} or {ROOT.parent}")
        if runtime_payload(cache) != runtime_payload(source_root(package("pse"))):
            raise RuntimeError(f"{cache} differs from the source payload; run `codex plugin add {PLUGIN_ID}`")
        enabled = entry["enabled"]
        if refresh:
            desired = (args.codex_enabled == "true" if args.codex_enabled is not None
                       else plugins.get(LEGACY_ID, listed.get(LEGACY_ID, {})).get("enabled", enabled))
            if enabled != desired:
                set_codex_enabled(codex, desired)
                enabled = next(item["enabled"] for item in run("list")["installed"] if item["pluginId"] == PLUGIN_ID)
                if enabled != desired:
                    raise RuntimeError(f"Codex did not preserve the enabled setting for {PLUGIN_ID}")
        claude_report = (claude_copies(claude, refresh) if shutil.which(claude)
                         else "Claude Code CLI absent; Claude copy not checked")
        if legacy_market:
            run("marketplace", "remove", "cse")
        if legacy:
            run("remove", LEGACY_ID)
    except (OSError, RuntimeError, KeyError, StopIteration, subprocess.SubprocessError, ValueError) as exc:
        detail = f"{exc}: {exc.stderr.strip()}" if isinstance(exc, subprocess.CalledProcessError) and exc.stderr else exc
        print(f"PSE installed check failed: {detail}", file=sys.stderr)
        return 1
    print(json.dumps({"pluginId": PLUGIN_ID, "enabled": enabled, "marketplaceRoot": str(Path(marketplace).resolve()), "cache": str(cache),
                      "claude": claude_report, "activeTaskLoadedState": "unverified"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
