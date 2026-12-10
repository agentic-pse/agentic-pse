from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest


ROOT = Path(__file__).resolve().parents[2]
PLUGIN_IGNORE = shutil.ignore_patterns(".git", ".runs", ".venv", "__pycache__", ".pytest_cache", "pse-zotero")


class SourcesInstallationTests(unittest.TestCase):
    def git_fixture(self, root: Path) -> None:
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "add", "-A"], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "fixture"], cwd=root, check=True)

    def test_sync_installs_zotero_wheel_and_plugin_and_rolls_back_on_failure(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            repository = root / "repository"
            source = repository
            shutil.copytree(ROOT, source, ignore=PLUGIN_IGNORE)
            validate = source / "scripts/validate.sh"
            validate.write_text("#!/usr/bin/env bash\nexit 0\n", encoding="utf-8")
            validate.chmod(0o755)
            runtime = repository / "pse-zotero"
            (runtime / "src/zotero_companion").mkdir(parents=True)
            (runtime / "pyproject.toml").write_text(
                "[build-system]\nrequires = [\"setuptools>=68\"]\nbuild-backend = \"setuptools.build_meta\"\n"
                "[project]\nname = \"pse-zotero\"\nversion = \"1.0.0\"\nrequires-python = \">=3.11\"\n"
                "[project.scripts]\npse-zotero = \"zotero_companion.cli:main\"\n"
                "zotero-companion = \"zotero_companion.cli:main\"\n"
                "[tool.setuptools.packages.find]\nwhere = [\"src\"]\n",
                encoding="utf-8",
            )
            (runtime / "src/zotero_companion/__init__.py").write_text("", encoding="utf-8")
            (runtime / "src/zotero_companion/cli.py").write_text(
                "import json\nimport sys\n\n"
                "def main():\n"
                "    print(json.dumps({'read_only': True, 'record': {'record_type': sys.argv[2] if len(sys.argv) > 2 else ''}}))\n",
                encoding="utf-8",
            )
            self.git_fixture(repository)

            home = root / "home"
            old_runtime = home / ".local/share/pse/zotero"
            old_runtime.mkdir(parents=True)
            (old_runtime / "previous.txt").write_text("previous runtime\n", encoding="utf-8")
            agent_build = old_runtime / "zotero-connector-agent/pse-agent-build.json"
            agent_build.parent.mkdir()
            agent_build.write_text('{"module_revision": 20}\n', encoding="utf-8")
            old_bin = home / ".local/bin"
            old_bin.mkdir(parents=True)
            for command in ("pse-zotero", "zotero-companion"):
                (old_bin / command).write_text(f"previous {command}\n", encoding="utf-8")

            command_dir = root / "bin"
            command_dir.mkdir()
            (command_dir / "codex").write_text(textwrap.dedent(
                """
                #!/usr/bin/env python3
                import json, os, shutil, sys
                from pathlib import Path
                home = Path(os.environ["HOME"])
                state_path = home / ".codex/fake-state.json"
                state = json.loads(state_path.read_text()) if state_path.exists() else {"marketplaces": {}, "installed": []}
                args = [token for token in sys.argv[1:] if token != "--json"]
                if args == ["plugin", "marketplace", "list"]:
                    print(json.dumps({"marketplaces": [{"name": n, "root": r} for n, r in state["marketplaces"].items()]}))
                    raise SystemExit
                if args == ["plugin", "list"]:
                    print(json.dumps({"installed": state["installed"]}))
                    raise SystemExit
                if args[:3] == ["plugin", "marketplace", "add"]:
                    src = str(Path(args[3]).resolve())
                    name = json.loads((Path(src) / ".claude-plugin/marketplace.json").read_text())["name"]
                    state["marketplaces"][name] = src
                elif args[:3] == ["plugin", "marketplace", "remove"]:
                    state["marketplaces"].pop(args[3], None)
                elif args[:2] in (["plugin", "add"], ["plugin", "remove"]):
                    name, marketplace = args[2].split("@")
                    cache = home / ".codex/plugins/cache" / marketplace / name / "local"
                    shutil.rmtree(cache, ignore_errors=True)
                    state["installed"] = [i for i in state["installed"] if i["pluginId"] != args[2]]
                    if args[1] == "add":
                        mroot = Path(state["marketplaces"][marketplace])
                        catalog = json.loads((mroot / ".claude-plugin/marketplace.json").read_text())
                        origin = mroot / next(i for i in catalog["plugins"] if i["name"] == name)["source"]
                        shutil.copytree(origin, cache)
                        state["installed"].append({
                            "pluginId": args[2], "installed": True, "enabled": True,
                            "source": {"source": "local", "path": str(origin)},
                            "marketplaceSource": {"sourceType": "local", "source": str(mroot)},
                        })
                state_path.parent.mkdir(parents=True, exist_ok=True)
                state_path.write_text(json.dumps(state))
                print(json.dumps({"ok": True}))
                """
            ).lstrip(), encoding="utf-8")
            (command_dir / "codex").chmod(0o755)
            fake_state = home / ".codex/fake-state.json"
            fake_state.parent.mkdir(parents=True)
            empty_state = {"marketplaces": {}, "installed": []}
            fake_state.write_text(json.dumps(empty_state), encoding="utf-8")

            preserved = (old_runtime, old_bin)

            def snapshot_preserved():
                return {
                    path.relative_to(home).as_posix(): path.read_bytes()
                    for root_path in preserved
                    for path in root_path.rglob("*")
                    if path.is_file()
                }

            before = snapshot_preserved()
            test_env = {
                **os.environ,
                "HOME": str(home),
                "CODEX_HOME": str(home / ".codex"),
                "CLAUDE_CONFIG_DIR": str(home / ".claude"),
                "PSE_CLAUDE_CONFIG_DIRS": str(home / ".claude"),
                "PSE_CLAUDE_BIN": "/nonexistent/claude",
                "XDG_CONFIG_HOME": str(home / ".config"),
                "PATH": str(command_dir) + os.pathsep + os.environ["PATH"],
            }
            for name in ("PSE_CODEX_BIN", "PSE_FAIL_AT"):
                test_env.pop(name, None)

            def sync_validate(**extra_env):
                return subprocess.run(
                    ["bash", "scripts/sync-live.sh", "--validate"],
                    cwd=source, env={**test_env, **extra_env}, text=True, capture_output=True, check=False,
                )

            (runtime / "untracked-note.txt").write_text("local only\n", encoding="utf-8")
            for failure in ("bin-backup:before:zotero-companion", "late:after-install"):
                failed = sync_validate(PSE_FAIL_AT=failure)
                self.assertNotEqual(0, failed.returncode)
                self.assertIn(f"Injected failure at {failure}", failed.stderr)
                self.assertEqual(before, snapshot_preserved())
                self.assertEqual(empty_state, json.loads(fake_state.read_text(encoding="utf-8")), failure)

            installed = sync_validate(PSE_CODEX_BIN=str(command_dir / "codex"))
            self.assertEqual(0, installed.returncode, installed.stderr)
            identity = json.loads(next(line for line in installed.stdout.splitlines() if '"pluginCommit"' in line))
            self.assertEqual(identity["pluginCommit"], identity["zoteroCommit"])
            state = json.loads(fake_state.read_text(encoding="utf-8"))
            self.assertEqual(["pse-sources@pse-sources"], [i["pluginId"] for i in state["installed"]])
            self.assertEqual('{"module_revision": 20}\n', agent_build.read_text(encoding="utf-8"))
            for command in ("pse-zotero", "zotero-companion"):
                entry = home / ".local/bin" / command
                self.assertTrue(entry.is_symlink())
                self.assertTrue(entry.resolve().is_file())

            # Upgrade-failure rollback: after rev1 is live, a failed rev2 upgrade after plugin install
            # must restore BOTH the Zotero runtime and the Codex plugin cache to rev1 (no mismatched revisions).
            codex_cache = home / ".codex/plugins/cache/pse-sources/pse-sources/local"
            def snapshot_tree(base_dir: Path) -> dict[str, bytes]:
                return {
                    p.relative_to(base_dir).as_posix(): p.read_bytes()
                    for p in sorted(base_dir.rglob("*"))
                    if p.is_file() and not p.is_symlink()
                }
            rev1_cache = snapshot_tree(codex_cache)
            rev1_runtime_probe = subprocess.check_output(
                [str(home / ".local/bin/pse-zotero"), "wiki-record-template", "equation", "--json"],
                text=True,
            )
            self.assertNotIn('"rev": 2', rev1_runtime_probe)

            (runtime / "untracked-note.txt").unlink()
            (source / "plugin/README.md").write_text(
                (source / "plugin/README.md").read_text(encoding="utf-8") + "\n<!-- rev2 -->\n",
                encoding="utf-8",
            )
            (runtime / "src/zotero_companion/cli.py").write_text(
                "import json\nimport sys\n\n"
                "def main():\n"
                "    print(json.dumps({'read_only': True, 'rev': 2, 'record': {'record_type': sys.argv[2] if len(sys.argv) > 2 else ''}}))\n",
                encoding="utf-8",
            )
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "add", "-A"], cwd=source, check=True)
            subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "rev2"], cwd=source, check=True)

            for fail_point in ("late:after-install", "late:after-check"):
                failed_upgrade = sync_validate(PSE_CODEX_BIN=str(command_dir / "codex"), PSE_FAIL_AT=fail_point)
                self.assertNotEqual(0, failed_upgrade.returncode)
                self.assertIn(f"Injected failure at {fail_point}", failed_upgrade.stderr)
                self.assertEqual(rev1_cache, snapshot_tree(codex_cache), fail_point)
                after_probe = subprocess.check_output(
                    [str(home / ".local/bin/pse-zotero"), "wiki-record-template", "equation", "--json"],
                    text=True,
                )
                self.assertEqual(rev1_runtime_probe, after_probe, fail_point)

            upgraded = sync_validate(PSE_CODEX_BIN=str(command_dir / "codex"))
            self.assertEqual(0, upgraded.returncode, upgraded.stderr)
            self.assertIn("<!-- rev2 -->", (codex_cache / "README.md").read_text(encoding="utf-8"))
            rev2_probe = subprocess.check_output(
                [str(home / ".local/bin/pse-zotero"), "wiki-record-template", "equation", "--json"],
                text=True,
            )
            self.assertEqual(2, json.loads(rev2_probe)["rev"])

    def test_flat_install_runs_readiness_cleanly(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            target = Path(directory) / "skills"
            env = {**os.environ, "HOME": directory, "USERPROFILE": directory}
            installed = subprocess.run(
                [sys.executable, str(ROOT / "install.py"), "--layout", "flat", "--packs", "all", "--target", str(target)],
                cwd=ROOT, env=env, text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, installed.returncode, installed.stderr)
            readiness = subprocess.run(
                [sys.executable, str(target / "pse-sources-shared/scripts/sources/check_readiness.py")],
                cwd=directory, env=env, text=True, capture_output=True, check=False, timeout=120,
            )
            self.assertEqual(0, readiness.returncode, readiness.stderr)
            self.assertIn("PSE Sources readiness", readiness.stdout)


if __name__ == "__main__":
    unittest.main()
