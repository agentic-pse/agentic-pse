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

from package_inventory import ROOT, package, runtime_payload, source_root

sys.path.insert(0, str(ROOT / "plugin/scripts/workflow"))
from install_pse_hooks import codex_app_server, migrate_user_registration


def claude_config_dirs() -> list[Path]:
    """Claude Code config homes in use; PSE_CLAUDE_CONFIG_DIRS (os.pathsep-separated) overrides."""
    value = os.environ.get("PSE_CLAUDE_CONFIG_DIRS")
    homes = value.split(os.pathsep) if value is not None else [
        # A session inside T3 sets CLAUDE_CONFIG_DIR; check the default profile too.
        os.environ.get("CLAUDE_CONFIG_DIR"),
        Path.home() / ".claude",
        Path.home() / ".t3/provider-homes/claude",
    ]
    return list(dict.fromkeys(Path(home).resolve() for home in homes if home and Path(home).is_dir()))


PLUGIN_ID = "pse@pse"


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

    # Marketplace and cache operations are shared. Each profile still owns
    # its user settings, including enablement and hooks.
    groups: dict[Path, list[Path]] = {}
    for home in claude_config_dirs():
        groups.setdefault((home / "plugins").resolve(), []).append(home)

    report = []
    for profiles in groups.values():
        home = profiles[0]
        markets = {item["name"]: item for item in json.loads(run(home, "marketplace", "list"))}
        entries = json.loads(run(home, "list"))
        marketplace = markets.get("pse")
        if marketplace:
            root = Path(marketplace.get("path") or marketplace.get("installLocation") or "").resolve()
            if root not in (ROOT, ROOT.parent):
                raise RuntimeError(f"Claude marketplace 'pse' in {home} is rooted at {root}, expected {ROOT} or {ROOT.parent}")
            if refresh:
                run(home, "marketplace", "update", "pse")
        else:
            for profile in profiles:
                report.append({"configDir": str(profile), "state": "pse marketplace not registered; skipped"})
                if refresh:
                    migrate_user_registration(Path.home(), "claude", profile / "settings.json")
            continue

        installed = {scope_key(entry): entry for entry in entries if entry.get("id") == PLUGIN_ID}
        for (scope, project_path), entry in installed.items():
            project = Path(project_path or ROOT)
            if not project.is_dir():
                report.append({"configDir": str(home), "scope": scope, "state": f"project {project} missing; skipped"})
                continue
            if refresh:
                run(home, "update", PLUGIN_ID, "--scope", scope, cwd=project)
            verify(entry, home)
        if refresh:
            for profile in profiles:
                migrate_user_registration(Path.home(), "claude", profile / "settings.json")
        for profile in profiles:
            for (scope, project_path), entry in installed.items():
                if Path(project_path or ROOT).is_dir():
                    report.append({"configDir": str(profile), "scope": scope, "installPath": entry["installPath"],
                                   "enabled": claude_enabled(profile, entry), "matchesSource": True})
    return report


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
    parser.add_argument("--refresh-claude", action="store_true", help="refresh Claude copies from this checkout")
    parser.add_argument("--codex-enabled", choices=("true", "false"), help="enabled state captured before refreshing Codex")
    args = parser.parse_args()
    refresh = args.refresh_claude
    codex = os.environ.get("PSE_CODEX_BIN", "codex")
    claude = os.environ.get("PSE_CLAUDE_BIN", "claude")
    codex_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    cache = codex_home / "plugins/cache/pse/pse/local"

    def run(*command: str) -> dict:
        return json.loads(subprocess.run([codex, "plugin", *command, "--json"], text=True,
                                         capture_output=True, check=True).stdout)

    try:
        listed = {entry["pluginId"]: entry for entry in run("list").get("installed", []) if entry.get("installed")}
        pse_ids = [identifier for identifier in listed if identifier.split("@", 1)[0] == "pse"]
        if pse_ids != [PLUGIN_ID]:
            raise RuntimeError(f"expected only {PLUGIN_ID} installed, found {pse_ids or 'none'}")
        entry = listed[PLUGIN_ID]
        marketplace = (entry.get("marketplaceSource") or {}).get("source")
        if not marketplace or Path(marketplace).resolve() not in (ROOT, ROOT.parent):
            raise RuntimeError(f"{PLUGIN_ID} comes from {marketplace}, expected {ROOT} or {ROOT.parent}")
        if runtime_payload(cache) != runtime_payload(source_root(package("pse"))):
            raise RuntimeError(f"{cache} differs from the source payload; run `codex plugin add {PLUGIN_ID}`")
        enabled = entry["enabled"]
        if refresh and args.codex_enabled is not None:
            desired = args.codex_enabled == "true"
            if enabled != desired:
                set_codex_enabled(codex, desired)
                enabled = next(item["enabled"] for item in run("list")["installed"] if item["pluginId"] == PLUGIN_ID)
                if enabled != desired:
                    raise RuntimeError(f"Codex did not preserve the enabled setting for {PLUGIN_ID}")
        claude_report = (claude_copies(claude, refresh) if shutil.which(claude)
                         else "Claude Code CLI absent; Claude copy not checked")
    except (OSError, RuntimeError, KeyError, StopIteration, subprocess.SubprocessError, ValueError) as exc:
        detail = f"{exc}: {exc.stderr.strip()}" if isinstance(exc, subprocess.CalledProcessError) and exc.stderr else exc
        print(f"PSE installed check failed: {detail}", file=sys.stderr)
        return 1
    print(json.dumps({"pluginId": PLUGIN_ID, "enabled": enabled, "marketplaceRoot": str(Path(marketplace).resolve()), "cache": str(cache),
                      "claude": claude_report, "activeTaskLoadedState": "unverified"}, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
