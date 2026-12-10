import contextlib
import importlib.util
import io
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
SPEC = importlib.util.spec_from_file_location("check_installed", ROOT / "scripts/check-installed.py")
check_installed = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_installed)


class ClaudeConfigDirsTests(unittest.TestCase):
    def test_default_profile_is_kept_when_a_session_sets_claude_config_dir(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            default, active, other = home / ".claude", home / "active-profile", home / "other-profile"
            for profile in (default, active, other):
                profile.mkdir()
            environ = {key: value for key, value in os.environ.items()
                       if key != "PSE_CLAUDE_CONFIG_DIRS"}
            environ["CLAUDE_CONFIG_DIR"] = str(active)
            with mock.patch.dict(os.environ, environ, clear=True), mock.patch.object(Path, "home", return_value=home):
                self.assertEqual([active.resolve(), default.resolve()], check_installed.claude_config_dirs())
                os.environ["PSE_CLAUDE_CONFIG_DIRS"] = os.pathsep.join(map(str, (default, other)))
                self.assertEqual([default.resolve(), other.resolve()], check_installed.claude_config_dirs())


FAKE_CLI = """import json, os, sys
home = os.environ.get("CLAUDE_CONFIG_DIR") or os.environ["FAKE_CLI_STATE"]
with open(os.path.join(home, "calls.log"), "a") as log:
    log.write(" ".join(sys.argv[1:]) + "\\n")
state = json.load(open(os.path.join(home, "fake-cli.json")))
print(json.dumps(state.get(" ".join(sys.argv[2:-1]), {})))
"""


class InstallationCheckTests(unittest.TestCase):
    """Installed copies are compared file by file with the source payload, per host and profile."""

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.source = self.root / "source"
        (self.source / "skills/build").mkdir(parents=True)
        (self.source / "skills/build/SKILL.md").write_text("---\nname: build\n---\n")
        (self.source / "references.md").write_text("doctrine\n")
        self.cli = self.root / "fake-cli"
        self.cli.write_text(f"#!{sys.executable}\n{FAKE_CLI}")
        self.cli.chmod(0o755)
        patcher = mock.patch.object(check_installed, "source_root", return_value=self.source)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.addCleanup(self.temporary.cleanup)

    def copy(self, name: str) -> Path:
        destination = self.root / name
        shutil.copytree(self.source, destination)
        return destination

    def fake_state(self, directory: Path, state: dict) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        (directory / "fake-cli.json").write_text(json.dumps(state))

    def run_main(self, listed: list[dict]) -> tuple[int, str, str]:
        codex_home = self.root / "codex"
        if not (codex_home / "plugins/cache/pse/pse/local").exists():
            shutil.copytree(self.source, codex_home / "plugins/cache/pse/pse/local")
        self.fake_state(codex_home, {"list": {"installed": listed}})
        environ = {"PSE_CODEX_BIN": str(self.cli), "PSE_CLAUDE_BIN": str(self.root / "no-claude"),
                   "CODEX_HOME": str(codex_home), "FAKE_CLI_STATE": str(codex_home)}
        stdout, stderr = io.StringIO(), io.StringIO()
        with mock.patch.dict(os.environ, environ), mock.patch.object(sys, "argv", ["check-installed.py"]), \
                contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            code = check_installed.main()
        return code, stdout.getvalue(), stderr.getvalue()

    def codex_entry(self, plugin_id: str = "pse@pse", source: Path | None = None) -> dict:
        return {"pluginId": plugin_id, "installed": True, "enabled": True,
                "marketplaceSource": {"source": str(source or check_installed.ROOT)}}

    def test_codex_install_must_come_from_this_marketplace_and_match_the_payload(self):
        code, out, err = self.run_main([self.codex_entry()])
        self.assertEqual(0, code, err)
        report = json.loads(out)
        self.assertTrue(report["enabled"])
        self.assertEqual("Claude Code CLI absent; Claude copy not checked", report["claude"])

        cache = self.root / "codex/plugins/cache/pse/pse/local"
        for change, damage in (("edited file", lambda: (cache / "references.md").write_text("stale\n")),
                               ("missing file", lambda: (cache / "references.md").unlink()),
                               ("extra file", lambda: (cache / "retired.md").write_text("old\n"))):
            with self.subTest(change):
                shutil.rmtree(cache)
                shutil.copytree(self.source, cache)
                damage()
                code, _, err = self.run_main([self.codex_entry()])
                self.assertEqual(1, code)
                self.assertIn("differs from the source payload", err)

        shutil.rmtree(cache)
        for listed, message in (([], "expected only pse@pse installed, found none"),
                                ([self.codex_entry(), self.codex_entry("pse@fork")], "expected only pse@pse"),
                                ([self.codex_entry(source=self.root)], "comes from")):
            with self.subTest(message):
                code, _, err = self.run_main(listed)
                self.assertEqual(1, code)
                self.assertIn(message, err)

    def test_claude_profiles_share_one_cache_check_but_keep_their_own_enablement(self):
        main_profile, shared_profile, bare_profile = (self.root / name for name in ("main", "shared", "bare"))
        good = self.copy("claude-copy")
        (good / ".orphaned_at").write_text("1")  # Claude's in-place refresh marker is not payload
        entry = {"id": "pse@pse", "scope": "user", "installPath": str(good)}
        self.fake_state(main_profile, {"marketplace list": [{"name": "pse", "path": str(check_installed.ROOT)}],
                                       "list": [entry]})
        (main_profile / "plugins").mkdir()
        (main_profile / "settings.json").write_text(json.dumps({"enabledPlugins": {"pse@pse": False}}))
        shared_profile.mkdir()
        (shared_profile / "plugins").symlink_to(main_profile / "plugins")
        self.fake_state(bare_profile, {"marketplace list": []})
        dirs = os.pathsep.join(map(str, (main_profile, shared_profile, bare_profile)))

        with mock.patch.dict(os.environ, {"PSE_CLAUDE_CONFIG_DIRS": dirs}):
            report = check_installed.claude_copies(str(self.cli), refresh=False)
            self.assertEqual(
                [(str(main_profile.resolve()), False, True), (str(shared_profile.resolve()), True, True)],
                [(item["configDir"], item["enabled"], item["matchesSource"]) for item in report if "enabled" in item])
            self.assertIn({"configDir": str(bare_profile.resolve()), "state": "pse marketplace not registered; skipped"}, report)
            # The shared plugin cache is listed once, through the first profile.
            self.assertFalse((shared_profile / "calls.log").exists())

            (good / "references.md").write_text("stale\n")
            with self.assertRaisesRegex(RuntimeError, "differs from the source payload"):
                check_installed.claude_copies(str(self.cli), refresh=False)

            self.fake_state(main_profile, {"marketplace list": [{"name": "pse", "path": str(self.root)}], "list": [entry]})
            with self.assertRaisesRegex(RuntimeError, "rooted at"):
                check_installed.claude_copies(str(self.cli), refresh=False)

            missing_project = {**entry, "scope": "project", "projectPath": str(self.root / "gone")}
            self.fake_state(main_profile, {"marketplace list": [{"name": "pse", "path": str(check_installed.ROOT)}],
                                           "list": [missing_project]})
            report = check_installed.claude_copies(str(self.cli), refresh=False)
            self.assertEqual([f"project {self.root / 'gone'} missing; skipped"],
                             [item["state"] for item in report if item.get("scope") == "project"])


if __name__ == "__main__":
    unittest.main()
