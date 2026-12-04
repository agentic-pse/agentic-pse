from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
INSTALLER = ROOT / "plugin/scripts/workflow/install_pse_hooks.py"

# Minimal stand-in for `codex app-server`: lists every hook in the repository's and the
# user's .codex/hooks.json plus one unrelated user-level hook, and keeps trust in FAKE_CODEX_STATE.
FAKE_CODEX = '''#!/usr/bin/env python3
import hashlib, json, os, sys
state = os.environ["FAKE_CODEX_STATE"]
trusted = json.load(open(state)) if os.path.exists(state) else {}
def entry(path, event, group, handler, command, status=""):
    key = f"{path}:{event}:{group}:{handler}"
    saved = trusted.get(key, {})
    current = "sha256:" + hashlib.sha256((command + status).encode()).hexdigest()
    return {"key": key, "sourcePath": path, "command": command, "enabled": saved.get("enabled", True),
            "trustStatus": "trusted" if saved.get("trusted_hash") == current else "untrusted", "currentHash": current}
for line in sys.stdin:
    message = json.loads(line)
    if "id" not in message:
        continue
    params, result = message.get("params", {}), {}
    if message["method"] == "hooks/list":
        with open(os.environ["FAKE_CODEX_LIST_CALLS"], "a") as calls:
            calls.write("list\\n")
        cwd = params["cwds"][0]
        hooks = [] if os.environ.get("FAKE_CODEX_EMPTY_LIST") else [entry("/user/hooks.json", "stop", 0, 0, "user hook")]
        if not os.environ.get("FAKE_CODEX_EMPTY_LIST"):
            for path in (os.path.join(cwd, ".codex/hooks.json"), os.environ["FAKE_CODEX_USER_HOOKS"]):
                for event, groups in (json.load(open(path))["hooks"] if os.path.exists(path) else {}).items():
                    hooks += [entry(path, event.lower(), i, j, h["command"], h.get("statusMessage", ""))
                              for i, g in enumerate(groups) for j, h in enumerate(g["hooks"])]
        result = {"data": [{"cwd": cwd, "hooks": hooks}]}
    elif message["method"] == "config/value/write":
        assert params["keyPath"] == "hooks.state" and params["mergeStrategy"] == "upsert"
        fail_marker = os.environ.get("FAKE_CODEX_FAIL_FIRST_WRITE")
        if fail_marker and not os.path.exists(fail_marker):
            open(fail_marker, "w").write("failed\\n")
            first_key, first_val = next(iter(params["value"].items()))
            trusted[first_key] = {**trusted.get(first_key, {}), **first_val}
            json.dump(trusted, open(state, "w"))
            print(json.dumps({"jsonrpc": "2.0", "id": message["id"],
                              "error": {"code": -32000, "message": "partial write"}}), flush=True)
            continue
        for key, value in params["value"].items():
            trusted[key] = {**trusted.get(key, {}), **value}
        json.dump(trusted, open(state, "w"))
        with open(state + ".writes", "a") as log:
            log.write("write\\n")
    print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "result": result}), flush=True)
'''


class CodexHookTrustTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.repo = self.root / "repo"
        (self.repo / "docs/scientific").mkdir(parents=True)
        (self.repo / "docs/scientific/CONTEXT.md").write_text("# Scientific context\n\nrepository role: analysis\n")
        (self.repo / ".codex").mkdir()
        (self.repo / ".codex/hooks.json").write_text(json.dumps(
            {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "other hook"}]}]}}))
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=self.repo, check=True)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "git").symlink_to(shutil.which("git"))
        self.state = self.root / "trust.json"

    def invoke(self, *arguments: str, extra_env: dict[str, str] | None = None):
        env = {**os.environ, "PATH": str(self.bin), "FAKE_CODEX_STATE": str(self.state),
               "FAKE_CODEX_USER_HOOKS": str(self.root / "home/.codex/hooks.json"),
               "FAKE_CODEX_LIST_CALLS": str(self.root / "list-calls"),
               "CODEX_HOME": str(self.root / "home/.codex"), "CLAUDE_CONFIG_DIR": str(self.root / "home/.claude"),
               "PSE_CODEX_BIN": "codex", **(extra_env or {})}
        return subprocess.run([sys.executable, str(INSTALLER), "--home", str(self.root / "home"), *arguments],
                              cwd=self.repo, env=env, text=True, capture_output=True, check=False)

    def install(self, *arguments: str, extra_env: dict[str, str] | None = None):
        return self.invoke("--repo", str(self.repo), *arguments, extra_env=extra_env)

    def install_fake_codex(self):
        fake = self.bin / "codex"
        fake.write_text(FAKE_CODEX.replace("/usr/bin/env python3", sys.executable, 1))
        fake.chmod(0o755)

    def older_hooks(self) -> dict:
        """An earlier PSE registration with one hook of the user's behind the PSE group."""
        command = 'python3 "$HOME/.codex/hooks/pse-test-gate.py"'
        hooks = {event: [{"hooks": [{"type": "command", "command": f"{command} {event}"}]}]
                 for event in ("SessionStart", "SubagentStart", "UserPromptSubmit", "Stop")}
        hooks["SessionStart"].append({"matcher": "startup", "hooks": [{"type": "command", "command": "user start"}]})
        return {"unrelated": True, "hooks": hooks}

    def trust_all(self, target: Path) -> None:
        self.state.write_text(json.dumps({
            f"{target}:{event.lower()}:{index}:0": {"trusted_hash": self.digest(**group["hooks"][0])}
            for event, groups in json.loads(target.read_text())["hooks"].items() for index, group in enumerate(groups)}))

    def digest(self, command: str, statusMessage: str = "", **_: object) -> str:
        """Codex hashes the whole handler, so a new status message alone also makes it untrusted."""
        return "sha256:" + hashlib.sha256((command + statusMessage).encode()).hexdigest()

    def test_migration_keeps_only_stop_and_the_trust_of_every_remaining_hook(self):
        self.install_fake_codex()
        home = self.root / "home"
        for agent, target in (("codex", home / ".codex/hooks.json"),
                              ("claude", home / ".claude/settings.json")):
            with self.subTest(agent=agent):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps(self.older_hooks()))
                if agent == "codex":
                    self.trust_all(target)
                retired = home / ".local/share/pse/hooks/pse-scientific-stance.txt"
                retired.parent.mkdir(parents=True, exist_ok=True)
                retired.write_text("from an earlier version")
                result = self.invoke("--agent", agent, "--migrate-user")
                self.assertEqual(result.returncode, 0, result.stderr)
                updated = json.loads(target.read_text())
                self.assertTrue(updated["unrelated"])
                self.assertEqual({"SessionStart", "Stop"}, set(updated["hooks"]))
                self.assertEqual([{"matcher": "startup", "hooks": [{"type": "command", "command": "user start"}]}],
                                 updated["hooks"]["SessionStart"])
                stop = updated["hooks"]["Stop"][0]["hooks"][0]
                self.assertTrue(stop["command"].startswith('[ ! -f "$HOME/.local/share/pse/hooks/pse-test-gate.py" ] || '))
                self.assertTrue((home / ".local/share/pse/hooks/pse-test-gate.py").is_file())
                self.assertFalse(retired.exists())
                if agent == "codex":
                    saved = json.loads(self.state.read_text())
                    self.assertEqual(self.digest("user start"), saved[f"{target}:sessionstart:0:0"]["trusted_hash"])
                    self.assertEqual(self.digest(**stop), saved[f"{target}:stop:0:0"]["trusted_hash"])
                self.assertEqual(self.invoke("--agent", agent, "--migrate-user").returncode, 0)
                self.assertEqual(json.loads(target.read_text()), updated)

    def test_migration_and_reinstall_refresh_retired_status_and_description_and_keep_trust(self):
        self.install_fake_codex()
        current = json.loads((ROOT / "plugin/assets/workflow/codex/hooks.json").read_text())
        handler = current["hooks"]["Stop"][0]["hooks"][0]
        old = {**handler, "statusMessage": "Checking scientific prose and test changes..."}
        user = (self.root / "home").resolve() / ".codex/hooks.json"
        user.parent.mkdir(parents=True)
        for arguments, target in ((("--migrate-user",), user),
                                  (("--repo", str(self.repo)), self.repo.resolve() / ".codex/hooks.json")):
            for before, after in (
                ("Check scientific prose and report test changes at Stop", current["description"]),
                ("Refresh the scientific stance; review completion and report prose/test changes at Stop",
                 current["description"]),
                ("My hook notes", "My hook notes"),
            ):
                with self.subTest(arguments=arguments[0], before=before):
                    target.write_text(json.dumps({"description": before, "hooks": {"Stop": [{"hooks": [old]}]}}))
                    self.trust_all(target)
                    result = self.invoke(*arguments)
                    self.assertEqual(0, result.returncode, result.stderr)
                    updated = json.loads(target.read_text())
                    self.assertEqual(after, updated["description"])
                    self.assertEqual([{"hooks": [handler]}], updated["hooks"]["Stop"])
                    self.assertEqual(self.digest(**handler),
                                     json.loads(self.state.read_text())[f"{target}:stop:0:0"]["trusted_hash"])

    def test_claude_migration_refreshes_the_handler_and_leaves_a_codex_description_alone(self):
        target = self.root / "home/.claude/settings.json"
        target.parent.mkdir(parents=True)
        description = "Check scientific prose and report test changes at Stop"
        target.write_text(json.dumps({**self.older_hooks(), "description": description}))
        result = self.invoke("--agent", "claude", "--migrate-user")
        self.assertEqual(0, result.returncode, result.stderr)
        updated = json.loads(target.read_text())
        self.assertEqual(description, updated["description"])
        self.assertEqual("Checking scientific prose...", updated["hooks"]["Stop"][0]["hooks"][0]["statusMessage"])

    def test_migration_does_not_trust_a_stop_hook_the_user_never_trusted(self):
        self.install_fake_codex()
        target = self.root / "home/.codex/hooks.json"
        target.parent.mkdir(parents=True)
        target.write_text(json.dumps(self.older_hooks()))
        result = self.invoke("--migrate-user")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual({"SessionStart", "Stop"}, set(json.loads(target.read_text())["hooks"]))
        self.assertFalse(self.state.exists())

    def test_reinstall_and_remove_drop_retired_events_and_keep_other_hooks_trusted(self):
        self.install_fake_codex()
        target = self.repo.resolve() / ".codex/hooks.json"
        for arguments, events in (((), {"SessionStart", "Stop"}), (("--remove",), {"SessionStart"})):
            with self.subTest(arguments=arguments):
                target.write_text(json.dumps(self.older_hooks()))
                self.trust_all(target)
                result = self.install(*arguments)
                self.assertEqual(0, result.returncode, result.stderr)
                hooks = json.loads(target.read_text())["hooks"]
                self.assertEqual(events, set(hooks))
                self.assertEqual("user start", hooks["SessionStart"][0]["hooks"][0]["command"])
                self.assertEqual(self.digest("user start"),
                                 json.loads(self.state.read_text())[f"{target}:sessionstart:0:0"]["trusted_hash"])

    def test_trusts_only_the_pse_hooks_and_diagnose_reports_them(self):
        self.install_fake_codex()
        result = self.install()
        self.assertEqual(0, result.returncode, result.stderr)
        registered = json.loads((self.repo / ".codex/hooks.json").read_text())["hooks"]
        path = str((self.repo / ".codex/hooks.json").resolve())
        expected = {
            f"{path}:{event.lower()}:{index}:0": {"trusted_hash": self.digest(**group["hooks"][0])}
            for event, groups in registered.items() for index, group in enumerate(groups)
            if "pse-test-gate.py" in group["hooks"][0]["command"]
        }
        self.assertEqual(1, len(expected))
        self.assertEqual(expected, json.loads(self.state.read_text()))

        self.assertEqual(0, self.install().returncode)
        self.assertEqual(1, len(Path(f"{self.state}.writes").read_text().splitlines()))
        report = json.loads(self.install("--diagnose").stdout)[0]["codex_hook_trust"]
        self.assertEqual("trusted", report["status"])
        self.assertEqual(1, len(report["hooks"]))

    def test_diagnose_reports_user_hooks_when_the_repository_file_has_no_pse_hooks(self):
        self.install_fake_codex()
        result = self.invoke("--user")
        self.assertEqual(0, result.returncode, result.stderr)
        user = str((self.root / "home/.codex/hooks.json").resolve())
        for project_config in (
            {"hooks": {}},
            {"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "other hook"}]}]}},
        ):
            with self.subTest(project_config=project_config):
                (self.repo / ".codex/hooks.json").write_text(json.dumps(project_config))
                report = json.loads(self.invoke("--diagnose").stdout)[0]["codex_hook_trust"]
                self.assertEqual(("trusted", [user]), (report["status"], report["sources"]))
                self.assertEqual(1, len(report["hooks"]))
                self.assertTrue(all(key.startswith(f"{user}:") for key in report["hooks"]), report["hooks"])

    def test_diagnose_aggregates_repo_and_user_sources_in_one_listing(self):
        self.install_fake_codex()
        result = self.install("--user")
        self.assertEqual(0, result.returncode, result.stderr)
        user = str((self.root / "home/.codex/hooks.json").resolve())
        project = str((self.repo / ".codex/hooks.json").resolve())
        calls = self.root / "list-calls"
        calls.write_text("")

        result = self.install("--diagnose")
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(result.stdout)[0]["codex_hook_trust"]
        self.assertEqual("trusted", report["status"])
        self.assertEqual(sorted([project, user]), report["sources"])
        self.assertEqual(2, len(report["hooks"]))
        self.assertEqual(["list"], calls.read_text().splitlines())

    def test_missing_codex_keeps_registration_and_warns_hooks_will_be_skipped(self):
        result = self.install()
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("pse-test-gate.py", (self.repo / ".codex/hooks.json").read_text())
        self.assertIn("will skip these hooks", result.stderr)
        report = json.loads(self.install("--diagnose").stdout)[0]["codex_hook_trust"]
        self.assertEqual("unknown", report["status"])

    def test_remove_preserves_disabled_state_and_per_slot_trust_for_duplicate_handlers(self):
        self.install_fake_codex()
        target = self.repo.resolve() / ".codex/hooks.json"
        pse_stop = '[ ! -f "$HOME/.local/share/pse/hooks/pse-test-gate.py" ] || python3 "$HOME/.local/share/pse/hooks/pse-test-gate.py" Stop'

        with self.subTest(case="disabled trusted hook shifted from index 1 to 0"):
            target.write_text(json.dumps({"hooks": {"Stop": [
                {"hooks": [{"type": "command", "command": pse_stop}]},
                {"hooks": [{"type": "command", "command": "user disabled"}]},
            ]}}))
            self.state.write_text(json.dumps({
                f"{target}:stop:0:0": {"trusted_hash": self.digest(pse_stop)},
                f"{target}:stop:1:0": {"trusted_hash": self.digest("user disabled"), "enabled": False},
            }))
            result = self.install("--remove")
            self.assertEqual(0, result.returncode, result.stderr)
            saved = json.loads(self.state.read_text())
            self.assertEqual(self.digest("user disabled"), saved[f"{target}:stop:0:0"]["trusted_hash"])
            self.assertIs(False, saved[f"{target}:stop:0:0"]["enabled"])

        for trusted_index, expected_trusted_after in ((1, 0), (2, 1)):
            with self.subTest(case=f"duplicate identical handlers with only slot {trusted_index} trusted"):
                target.write_text(json.dumps({"hooks": {"Stop": [
                    {"hooks": [{"type": "command", "command": pse_stop}]},
                    {"hooks": [{"type": "command", "command": "same command"}]},
                    {"hooks": [{"type": "command", "command": "same command"}]},
                ]}}))
                self.state.write_text(json.dumps({
                    f"{target}:stop:0:0": {"trusted_hash": self.digest(pse_stop)},
                    f"{target}:stop:{trusted_index}:0": {"trusted_hash": self.digest("same command")},
                }))
                result = self.install("--remove")
                self.assertEqual(0, result.returncode, result.stderr)
                saved = json.loads(self.state.read_text())
                untrusted_after = 1 - expected_trusted_after
                self.assertEqual(self.digest("same command"),
                                 saved[f"{target}:stop:{expected_trusted_after}:0"]["trusted_hash"])
                self.assertNotEqual(self.digest("same command"),
                                    saved.get(f"{target}:stop:{untrusted_after}:0", {}).get("trusted_hash"))

    def test_missing_codex_refuses_shifting_removal_without_mutating_file(self):
        target = self.repo.resolve() / ".codex/hooks.json"
        original_text = json.dumps(self.older_hooks())
        target.write_text(original_text)
        result = self.install("--remove")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("cannot carry over Codex hook trust", result.stderr)
        self.assertEqual(original_text, target.read_text())

        # When PSE is after the user hook (no shift), removal without Codex still succeeds.
        pse_stop = '[ ! -f "$HOME/.local/share/pse/hooks/pse-test-gate.py" ] || python3 "$HOME/.local/share/pse/hooks/pse-test-gate.py" Stop'
        target.write_text(json.dumps({"hooks": {"Stop": [
            {"hooks": [{"type": "command", "command": "other hook"}]},
            {"hooks": [{"type": "command", "command": pse_stop}]},
        ]}}))
        unshifted = self.install("--remove")
        self.assertEqual(0, unshifted.returncode, unshifted.stderr)
        self.assertEqual({"hooks": {"Stop": [{"hooks": [{"type": "command", "command": "other hook"}]}]}},
                         json.loads(target.read_text()))

    def test_empty_codex_hook_list_refuses_shifting_update_without_mutating_file(self):
        self.install_fake_codex()
        target = self.repo.resolve() / ".codex/hooks.json"
        original_text = json.dumps(self.older_hooks())
        target.write_text(original_text)
        self.trust_all(target)
        result = self.install("--remove", extra_env={"FAKE_CODEX_EMPTY_LIST": "1"})
        self.assertNotEqual(0, result.returncode)
        self.assertIn("cannot carry over Codex hook trust", result.stderr)
        self.assertEqual(original_text, target.read_text())

    def test_failed_user_migration_leaves_retired_assets_and_runtime_untouched(self):
        home = self.root / "home"
        target = home / ".codex/hooks.json"
        target.parent.mkdir(parents=True, exist_ok=True)
        original_text = json.dumps(self.older_hooks())
        target.write_text(original_text)
        runtime_dir = home / ".local/share/pse/hooks"
        runtime_dir.mkdir(parents=True, exist_ok=True)
        retired = runtime_dir / "pse-scientific-stance.txt"
        retired.write_text("retired asset")
        existing_runtime = runtime_dir / "pse-test-gate.py"
        existing_runtime.write_text("# old runtime\n")

        # Without fake codex installed, Codex trust carry-over fails; nothing on disk may change.
        result = self.invoke("--agent", "codex", "--migrate-user")
        self.assertNotEqual(0, result.returncode)
        self.assertIn("cannot carry over Codex hook trust", result.stderr)
        self.assertEqual(original_text, target.read_text())
        self.assertTrue(retired.is_file())
        self.assertEqual("retired asset", retired.read_text())
        self.assertEqual("# old runtime\n", existing_runtime.read_text())

    def test_partial_codex_state_write_failure_rolls_back_file_and_codex_state(self):
        self.install_fake_codex()
        target = self.repo.resolve() / ".codex/hooks.json"
        pse_stop = '[ ! -f "$HOME/.local/share/pse/hooks/pse-test-gate.py" ] || python3 "$HOME/.local/share/pse/hooks/pse-test-gate.py" Stop'
        original_text = json.dumps({"hooks": {"Stop": [
            {"hooks": [{"type": "command", "command": pse_stop}]},
            {"hooks": [{"type": "command", "command": "user disabled"}]},
            {"hooks": [{"type": "command", "command": "user enabled"}]},
        ]}})
        target.write_text(original_text)
        initial_state = {
            f"{target}:stop:0:0": {"trusted_hash": self.digest(pse_stop)},
            f"{target}:stop:1:0": {"trusted_hash": self.digest("user disabled"), "enabled": False},
            f"{target}:stop:2:0": {"trusted_hash": self.digest("user enabled")},
        }
        self.state.write_text(json.dumps(initial_state))
        fail_marker = self.root / "fail-first-write"

        result = self.install("--remove", extra_env={"FAKE_CODEX_FAIL_FIRST_WRITE": str(fail_marker)})
        self.assertNotEqual(0, result.returncode)
        self.assertIn("cannot carry over Codex hook trust", result.stderr)
        self.assertTrue(fail_marker.is_file())
        self.assertEqual(original_text, target.read_text())
        restored = json.loads(self.state.read_text())
        self.assertEqual(self.digest(pse_stop), restored[f"{target}:stop:0:0"]["trusted_hash"])
        self.assertIs(True, restored[f"{target}:stop:0:0"].get("enabled", True))
        self.assertEqual(self.digest("user disabled"), restored[f"{target}:stop:1:0"]["trusted_hash"])
        self.assertIs(False, restored[f"{target}:stop:1:0"]["enabled"])
        self.assertEqual(self.digest("user enabled"), restored[f"{target}:stop:2:0"]["trusted_hash"])


if __name__ == "__main__":
    unittest.main()
