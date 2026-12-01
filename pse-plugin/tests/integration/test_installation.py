from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tomllib
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[2]
PLUGIN_IGNORE = shutil.ignore_patterns(".git", ".runs", "__pycache__", ".pytest_cache")


class InstallationBehaviorTests(unittest.TestCase):
    def git_fixture(self, root: Path) -> None:
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "add", "-A"], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "fixture"], cwd=root, check=True)

    def test_sync_installs_from_repository_marketplace_and_rolls_back_on_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repository = root / "repository"
            source = repository / "pse-plugin"
            shutil.copytree(ROOT, source, ignore=PLUGIN_IGNORE)
            with (source / ".gitignore").open("a") as ignore:
                ignore.write("\n.idea/\n")
            validate = source / "scripts/validate.sh"
            validate.write_text("#!/usr/bin/env bash\nexit 0\n")
            validate.chmod(0o755)
            runtime = repository / "pse-zotero"
            (runtime / "src/zotero_companion" / "schemas/linkml").mkdir(parents=True)
            (runtime / "examples").mkdir()
            (runtime / "pyproject.toml").write_text(
                "[build-system]\nrequires = [\"setuptools>=68\"]\nbuild-backend = \"setuptools.build_meta\"\n"
                "[project]\nname = \"pse-zotero\"\nversion = \"1.0.0\"\nrequires-python = \">=3.11\"\n"
                "[project.scripts]\npse-zotero = \"zotero_companion.cli:main\"\n"
                "zotero-companion = \"zotero_companion.cli:main\"\n"
                "[tool.setuptools.packages.find]\nwhere = [\"src\"]\n"
            )
            (runtime / "src/zotero_companion/__init__.py").write_text("")
            (runtime / "src/zotero_companion/cli.py").write_text(
                "import json\nimport sys\n\n"
                "def main():\n"
                "    print(json.dumps({'ok': True, 'command': sys.argv[1] if len(sys.argv) > 1 else ''}))\n"
            )
            (runtime / "src/zotero_companion/schemas/linkml/thermophysical.yaml").write_text("id: controlled\n")
            (runtime / "examples/core-records.yaml").write_text("records: []\n")
            (runtime / "examples/thermophysical-record.yaml").write_text("records: []\n")
            self.git_fixture(repository)
            home = root / "home"
            old_runtime = home / ".local/share/pse/zotero"
            old_runtime.mkdir(parents=True)
            (old_runtime / "previous.txt").write_text("previous runtime\n")
            agent_build = old_runtime / "zotero-connector-agent/pse-agent-build.json"
            agent_build.parent.mkdir()
            agent_build.write_text('{"module_revision": 20}\n')
            old_bin = home / ".local/bin"
            old_bin.mkdir(parents=True)
            for command in ("pse-zotero", "zotero-companion"):
                (old_bin / command).write_text(f"previous {command}\n")
            command_dir = root / "bin"
            command_dir.mkdir()
            (command_dir / "codex").write_text(textwrap.dedent(
                """
                #!/usr/bin/env python3
                import json
                import os
                import shutil
                import sys
                from pathlib import Path

                home = Path(os.environ["HOME"])
                state_path = home / ".codex/fake-state.json"
                state = json.loads(state_path.read_text()) if state_path.exists() else {"marketplaces": {}, "installed": []}
                args = [token for token in sys.argv[1:] if token != "--json"]

                config = home / ".codex/config.toml"
                dangling = config.is_file() and "[marketplaces.cse]" in config.read_text()
                if dangling and args in (["plugin", "marketplace", "list"], ["plugin", "list"]):
                    raise SystemExit("legacy marketplace root does not contain a supported manifest")
                if args == ["plugin", "marketplace", "list"]:
                    print(json.dumps({"marketplaces": [{"name": name, "root": root} for name, root in state["marketplaces"].items()]}))
                    raise SystemExit
                if args == ["plugin", "list"]:
                    print(json.dumps({"installed": state["installed"]}))
                    raise SystemExit
                if args[:3] == ["plugin", "marketplace", "add"]:
                    source = str(Path(args[3]).resolve())
                    name = json.loads((Path(source) / ".claude-plugin/marketplace.json").read_text())["name"]
                    if state["marketplaces"].get(name, source) != source:
                        raise SystemExit(f"marketplace '{name}' is already added from a different source")
                    state["marketplaces"][name] = source
                elif args[:3] == ["plugin", "marketplace", "remove"]:
                    state["marketplaces"].pop(args[3])
                    if dangling and args[3] == "cse":
                        config.write_text(config.read_text().split("\\n\\n", 1)[1])
                elif args[:2] in (["plugin", "add"], ["plugin", "remove"]):
                    name, marketplace = args[2].split("@")
                    cache = home / ".codex/plugins/cache" / marketplace / name / "local"
                    shutil.rmtree(cache, ignore_errors=True)
                    state["installed"] = [item for item in state["installed"] if item["pluginId"] != args[2]]
                    if args == ["plugin", "remove", "cse@cse"] and config.is_file():
                        config.write_text(config.read_text().partition('[plugins."cse@cse"]')[0])
                    if args[1] == "add":
                        root = Path(state["marketplaces"][marketplace])
                        catalog = json.loads((root / ".claude-plugin/marketplace.json").read_text())
                        origin = root / next(item for item in catalog["plugins"] if item["name"] == name)["source"]
                        shutil.copytree(origin, cache)
                        state["installed"].append({
                            "pluginId": args[2], "installed": True, "enabled": True,
                            "source": {"source": "local", "path": str(origin)},
                            "marketplaceSource": {"sourceType": "local", "source": str(root)},
                        })
                else:
                    raise SystemExit("unsupported fake codex command")
                state_path.parent.mkdir(parents=True, exist_ok=True)
                state_path.write_text(json.dumps(state))
                if args == ["plugin", "remove", "cse@cse"] and os.getenv("FAULT_RETIRING_CSE"):
                    raise SystemExit("fault after legacy plugin removal")
                print(json.dumps({"ok": True}))
                """
            ).lstrip())
            (command_dir / "codex").chmod(0o755)
            fake_state = home / ".codex/fake-state.json"
            preserved = (old_runtime, old_bin)
            def snapshot_preserved():
                return {
                    path.relative_to(home).as_posix(): path.read_bytes()
                    for root_path in preserved
                    for path in root_path.rglob("*")
                    if path.is_file()
                }

            test_env = {
                **os.environ, "HOME": str(home), "CODEX_HOME": str(home / ".codex"),
                "CLAUDE_CONFIG_DIR": str(home / ".claude"), "PSE_CLAUDE_CONFIG_DIRS": str(home / ".claude"),
                "XDG_CONFIG_HOME": str(home / ".config"),
                "PATH": str(command_dir) + os.pathsep + os.environ["PATH"],
            }
            for name in ("PSE_CODEX_BIN", "CSE_CODEX_BIN", "PSE_FAIL_AT", "CSE_FAIL_AT"):
                test_env.pop(name, None)
            clean = subprocess.run(["git", "status", "--porcelain"], cwd=source, text=True, capture_output=True, check=True)
            self.assertEqual("", clean.stdout, clean.stderr)

            def sync_validate(**extra_env):
                return subprocess.run(
                    ["bash", "scripts/sync-live.sh", "--validate"],
                    cwd=source, env={**test_env, **extra_env}, text=True, capture_output=True, check=False,
                )

            fake_state.parent.mkdir(parents=True)
            fake_state.write_text(json.dumps({"marketplaces": {"pse": str(root / "elsewhere")}, "installed": []}))
            before = snapshot_preserved()
            refused = sync_validate()
            self.assertNotEqual(0, refused.returncode)
            self.assertIn("remove it with `codex plugin marketplace remove pse`", refused.stderr)
            self.assertEqual(before, snapshot_preserved())

            fake_state.write_text(json.dumps({"marketplaces": {}, "installed": [{"pluginId": "pse@personal", "installed": True}]}))
            duplicate = sync_validate()
            self.assertNotEqual(0, duplicate.returncode)
            self.assertIn("pse@personal", duplicate.stderr)
            self.assertEqual(before, snapshot_preserved())

            empty_state = {"marketplaces": {}, "installed": []}
            fake_state.write_text(json.dumps(empty_state))
            readme = source / "README.md"
            committed_readme = readme.read_text()
            readme.write_text(committed_readme + "uncommitted\n")
            dirty = sync_validate()
            self.assertNotEqual(0, dirty.returncode)
            self.assertIn("Refusing to deploy an uncommitted source tree.", dirty.stderr)
            self.assertEqual(before, snapshot_preserved())
            self.assertEqual(empty_state, json.loads(fake_state.read_text()))
            readme.write_text(committed_readme)
            # Untracked files beside the plugin are not deployed and must not block it.
            (runtime / "untracked-note.txt").write_text("local only\n")
            for variable, failure in (("CSE_FAIL_AT", "bin-backup:before:zotero-companion"),
                                      ("PSE_FAIL_AT", "late:after-install")):
                failed = sync_validate(**{variable: failure})
                self.assertNotEqual(0, failed.returncode)
                self.assertIn(f"Injected failure at {failure}", failed.stderr)
                self.assertEqual(before, snapshot_preserved())
                self.assertEqual(empty_state, json.loads(fake_state.read_text()), failure)
                self.assertFalse((home / ".codex/plugins/cache/pse/pse/local").exists())

            legacy_config = home / ".config/cse"
            legacy_config.mkdir(parents=True)
            (legacy_config / "config.toml").write_text('style = "SI"\n')
            (legacy_config / "manuscripts.toml").write_text("old")
            new_config = home / ".config/pse"
            new_config.mkdir()
            (new_config / "manuscripts.toml").write_text("new")
            legacy_cli = home / ".local/share/cse/zotero/bin/cse-zotero"
            legacy_cli.parent.mkdir(parents=True)
            (old_bin / "cse-zotero").symlink_to(legacy_cli)
            fake_state.write_text(json.dumps({
                "marketplaces": {"cse": str(root / "legacy")}, "installed": [
                    {"pluginId": "cse@cse", "installed": True, "enabled": True}
                ],
            }))
            interrupted = sync_validate(FAULT_RETIRING_CSE="1")
            self.assertNotEqual(0, interrupted.returncode)
            self.assertIn("fault after legacy plugin removal", interrupted.stderr)
            state = json.loads(fake_state.read_text())
            self.assertEqual(["pse@pse"], [item["pluginId"] for item in state["installed"]])
            self.assertEqual(str(source.resolve()), state["marketplaces"]["pse"])
            self.assertTrue((home / ".codex/plugins/cache/pse/pse/local/skills").is_dir())
            self.assertTrue((old_bin / "pse-zotero").resolve().is_file())
            self.assertIn("cse", state["marketplaces"])

            installed = sync_validate(PSE_CODEX_BIN=str(command_dir / "codex"), CSE_CODEX_BIN="missing-codex")
            self.assertEqual(0, installed.returncode, installed.stderr)
            identity = json.loads(next(line for line in installed.stdout.splitlines() if '"pluginCommit"' in line))
            self.assertEqual(40, len(identity["pluginCommit"]))
            self.assertEqual(identity["pluginCommit"], identity["zoteroCommit"])
            self.assertEqual(64, len(identity["payloadSha256"]))
            state = json.loads(fake_state.read_text())
            self.assertEqual({"pse": str(source.resolve())}, state["marketplaces"])
            self.assertEqual(["pse@pse"], [item["pluginId"] for item in state["installed"]])
            self.assertTrue((home / ".codex/plugins/cache/pse/pse/local/skills").is_dir())
            self.assertEqual('{"module_revision": 20}\n', agent_build.read_text())
            self.assertEqual((old_bin / "pse-zotero").resolve(), (old_bin / "cse-zotero").resolve())
            self.assertFalse((legacy_config / "config.toml").exists())
            self.assertEqual('style = "SI"\n', (new_config / "config.toml").read_text())
            self.assertEqual("new", (new_config / "manuscripts.toml").read_text())
            self.assertFalse((home / ".codex/plugins/pse").exists())
            self.assertFalse((home / ".agents/plugins/marketplace.json").exists())
            for command in ("pse-zotero", "zotero-companion"):
                entry = home / ".local/bin" / command
                self.assertTrue(entry.is_symlink())
                self.assertTrue(entry.resolve().is_file())

            # The merge removes the old catalog but leaves ignored caches in its
            # folder. The list commands reject it before they print JSON.
            config = fake_state.parent / "config.toml"
            missing = root / "Workspaces/Agentic-Coding/plugins/cse/cse-plugin"
            (missing / ".venv").mkdir(parents=True)
            config.write_text(f'[marketplaces.cse]\nsource_type = "local"\nsource = "{missing}"\n\n'
                              '[plugins."cse@cse"]\nenabled = true\n')
            fake_state.write_text(json.dumps({"marketplaces": {"cse": str(missing)}, "installed": []}))
            recovered = sync_validate()
            self.assertEqual(0, recovered.returncode, recovered.stderr)
            recovered_state = json.loads(fake_state.read_text())
            self.assertEqual({"pse": str(source)}, recovered_state["marketplaces"])
            self.assertEqual(["pse@pse"], [plugin["pluginId"] for plugin in recovered_state["installed"]])
            self.assertNotIn("cse@cse", tomllib.loads(config.read_text()).get("plugins", {}))
            self.assertIn("pse@pse", recovered.stdout)

    @unittest.skipUnless(shutil.which("codex") and shutil.which("claude"), "host CLIs are required")
    def test_host_migration_preserves_codex_enablement_and_claude_scopes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            home = root / "home"
            codex_home = home / ".codex"
            claude_home = home / ".claude"
            codex_home.mkdir(parents=True)
            claude_home.mkdir()
            t3_home = home / ".t3/provider-homes/claude"
            t3_home.mkdir(parents=True)
            project = root / "project"
            project.mkdir()
            subprocess.run(["git", "init", "-q", "-b", "main"], cwd=project, check=True)
            legacy = root / "legacy"
            catalog = legacy / ".claude-plugin/marketplace.json"
            catalog.parent.mkdir(parents=True)
            catalog.write_text(json.dumps({
                "name": "cse", "owner": {"name": "Fixture"}, "plugins": [{"name": "cse", "source": "./plugin"}],
            }))
            for host in ("claude", "codex"):
                manifest = legacy / f"plugin/.{host}-plugin/plugin.json"
                manifest.parent.mkdir(parents=True)
                manifest.write_text('{"name":"cse","description":"Legacy fixture"}')
            env = {
                **os.environ, "HOME": str(home), "CODEX_HOME": str(codex_home), "CLAUDE_CONFIG_DIR": str(claude_home),
                "PSE_CLAUDE_CONFIG_DIRS": os.pathsep.join(map(str, (claude_home, t3_home))), "XDG_CONFIG_HOME": str(home / ".config"),
                "XDG_CACHE_HOME": str(home / ".cache"), "XDG_DATA_HOME": str(home / ".local/share"),
            }
            env.pop("PSE_CODEX_BIN", None)
            env.pop("PSE_CLAUDE_BIN", None)
            env["CSE_CODEX_BIN"] = shutil.which("codex")
            env["CSE_CLAUDE_BIN"] = shutil.which("claude")

            def run(*command, cwd=project, expected=0):
                result = subprocess.run(command, cwd=cwd, env=env, capture_output=True, text=True, timeout=30)
                self.assertEqual(expected, result.returncode, result.stdout + result.stderr)
                return result.stdout

            for host in ("claude", "codex"):
                run(host, "plugin", "marketplace", "add", str(legacy), "--json")
            run("codex", "plugin", "add", "cse@cse", "--json")
            config = codex_home / "config.toml"
            config.write_text(config.read_text().replace("enabled = true", "enabled = false"))
            for scope in ("user", "project", "local"):
                run("claude", "plugin", "install", "cse@cse", "--scope", scope, "--json")
            run("claude", "plugin", "disable", "cse@cse", "--scope", "local", "--json")

            hooks = (ROOT / "plugin/assets/workflow/codex/hooks.json").read_text()
            legacy_hooks = json.loads(hooks.replace("pse", "cse"))["hooks"]
            settings_path = claude_home / "settings.json"
            settings = json.loads(settings_path.read_text())
            settings["hooks"] = legacy_hooks
            settings_path.write_text(json.dumps(settings))
            settings["enabledPlugins"]["cse@cse"] = False
            (t3_home / "settings.json").write_text(json.dumps(settings))
            (t3_home / "plugins").symlink_to(claude_home / "plugins", target_is_directory=True)

            # A local checkout may already have the renamed catalog on disk
            # while Codex still stores the legacy registration key.
            catalog.write_text(json.dumps({
                "name": "pse", "owner": {"name": "Fixture"}, "plugins": [],
            }))

            run("codex", "plugin", "marketplace", "add", str(ROOT), "--json")
            run("codex", "plugin", "add", "pse@pse", "--json")
            verifier = (sys.executable, str(ROOT / "scripts/check-installed.py"))
            run(*verifier, expected=1)
            run(*verifier, "--refresh-claude")
            checked = json.loads(run(*verifier))
            self.assertFalse(checked["enabled"])
            self.assertEqual({"user": True, "project": True, "local": False},
                             {item["scope"]: item["enabled"] for item in checked["claude"]
                              if item["configDir"] == str(claude_home)})
            saved = tomllib.loads(config.read_text())
            self.assertNotIn("cse@cse", saved["plugins"])
            self.assertNotIn("cse", saved["marketplaces"])
            self.assertEqual("pse", json.loads(run("claude", "plugin", "marketplace", "list", "--json"))[0]["name"])
            for path in (claude_home / "settings.json", project / ".claude/settings.json",
                         project / ".claude/settings.local.json"):
                self.assertNotIn("cse@cse", json.loads(path.read_text())["enabledPlugins"])
            for profile, enabled in ((claude_home, True), (t3_home, False)):
                settings = json.loads((profile / "settings.json").read_text())
                self.assertEqual({"pse@pse": enabled}, settings["enabledPlugins"])
                self.assertEqual({"pse"}, set(settings["extraKnownMarketplaces"]))
                self.assertEqual(set(legacy_hooks), set(settings["hooks"]))
                for groups in settings["hooks"].values():
                    command = groups[0]["hooks"][0]["command"]
                    self.assertIn("/pse/hooks/pse-test-gate.py", command)
                    self.assertNotIn("cse-test-gate.py", command)
                self.assertEqual(enabled, next(item["enabled"] for item in checked["claude"]
                                              if item["configDir"] == str(profile) and item["scope"] == "user"))
            run(*verifier, "--refresh-claude")

    def test_sync_check_exercises_data_handoff_in_the_installed_wheel(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repository = root / "repository"
            source = repository / "pse-plugin"
            shutil.copytree(ROOT, source, ignore=PLUGIN_IGNORE)
            zotero = subprocess.run(["git", "-C", str(ROOT.parent), "archive", "HEAD", "pse-zotero"], capture_output=True, check=True)
            subprocess.run(["tar", "-x", "-C", str(repository)], input=zotero.stdout, check=True)
            validate = source / "scripts/validate.sh"
            validate.write_text("#!/usr/bin/env bash\nexit 0\n")
            validate.chmod(0o755)
            self.git_fixture(repository)
            home = root / "home"
            home.mkdir()
            uv_cache = os.environ.get("UV_CACHE_DIR") or subprocess.run(
                ["uv", "cache", "dir"], text=True, capture_output=True, check=True,
            ).stdout.strip()
            result = subprocess.run(
                ["bash", "scripts/sync-live.sh", "--check"],
                cwd=source,
                env={**os.environ, "HOME": str(home), "UV_CACHE_DIR": uv_cache},
                text=True, capture_output=True, check=False,
            )

            self.assertEqual(0, result.returncode, result.stderr)
            identity = json.loads(next(line for line in result.stdout.splitlines() if "pluginCommit" in line))
            self.assertEqual(identity["pluginCommit"], identity["zoteroCommit"])
            self.assertIn("data-register/data-select/query lineage checks passed", identity["runtime"])
            self.assertFalse((home / ".codex/plugins/pse").exists())
            self.assertFalse((home / ".local/share/pse/zotero").exists())


if __name__ == "__main__":
    unittest.main()
