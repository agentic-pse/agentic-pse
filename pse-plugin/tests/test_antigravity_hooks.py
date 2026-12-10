from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
GATE = ROOT / "plugin/scripts/workflow/pse-test-gate.py"
INSTALLER = ROOT / "plugin/scripts/workflow/install_pse_hooks.py"
NOW = int(time.time())
BEFORE_SESSION = {**os.environ, "GIT_COMMITTER_DATE": f"@{NOW - 3600} +0000", "GIT_AUTHOR_DATE": f"@{NOW - 3600} +0000"}
sys.path.insert(0, str(GATE.parent))
from pse_hook_common import render_protocol  # noqa: E402


class AntigravityHookTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name).resolve()
        self.home = self.root / "home"
        self.project = self.root / "project"
        (self.project / "docs/pse").mkdir(parents=True)
        (self.project / "docs/pse/CONTEXT.md").write_text("# Scientific context\n\nrepository role: analysis\n")
        (self.project / "analyses").mkdir()
        # A current block keeps setup-drift notices out of the other behaviors under test.
        (self.project / "AGENTS.md").write_text(render_protocol("analysis", None) + "\n")
        git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com"]
        for command in (["git", "init", "-q", "-b", "main"], [*git, "add", "-A"], [*git, "commit", "-qm", "fixture"]):
            subprocess.run(command, cwd=self.project, check=True, env=BEFORE_SESSION)
        self.logs = self.root / "brain/conversation/.system_generated/logs"
        self.logs.mkdir(parents=True)

    def transcript(self, *calls: dict, full: bool = True) -> None:
        """Both transcript files as Antigravity writes them: the compact one JSON-encodes and truncates arguments."""
        def write(name: str, encode) -> None:
            records = [
                {"step_index": 0, "source": "USER_EXPLICIT", "type": "USER_INPUT", "status": "DONE",
                 "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 1800)), "content": "Write it."},
                {"step_index": 1, "source": "MODEL", "type": "PLANNER_RESPONSE", "status": "DONE",
                 "created_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(NOW - 1700)),
                 "tool_calls": [{"name": call["name"], "args": {key: encode(value) for key, value in call["args"].items()}}
                                for call in calls]},
            ]
            (self.logs / name).write_text("".join(json.dumps(record) + "\n" for record in records))

        def compact(value):
            text = json.dumps(value)
            return value if not isinstance(value, str) else text if len(text) < 400 else text[:400] + "\n<truncated 99 bytes>"

        write("transcript.jsonl", compact)
        (self.logs / "transcript_full.jsonl").unlink(missing_ok=True)
        if full:
            write("transcript_full.jsonl", lambda value: value)

    def stop(self, **values) -> tuple[dict, str]:
        payload = {"hookEventName": "Stop", "conversationId": "c-1", "cwd": str(self.project),
                   "workspacePaths": [str(self.project)], "transcriptPath": str(self.logs / "transcript.jsonl"),
                   "executionNum": 0, "terminationReason": "NO_TOOL_CALL", "fullyIdle": True, **values}
        result = subprocess.run([sys.executable, str(GATE), "Stop"], input=json.dumps(payload), cwd=self.root,
                                text=True, capture_output=True, check=False)
        self.assertEqual(0, result.returncode, result.stderr)
        output = json.loads(result.stdout)
        self.assertLessEqual(set(output), {"decision", "reason"})  # the only fields Antigravity's Stop result has
        return output, result.stderr

    def write_paper(self, name: str = "paper.md") -> Path:
        paper = self.project / "analyses" / name
        paper.write_text("The schema changed.\n")
        return paper

    def test_prose_written_by_each_write_tool_continues_the_agent_once(self):
        cases = {
            "write_file": lambda paper: {"Path": str(paper), "Content": "The schema changed.\n", "Overwrite": True},
            "edit_file": lambda paper: {"Path": str(paper), "Target": "a", "Replacement": "b"},
            "write_to_file": lambda paper: {"TargetFile": str(paper), "CodeContent": "The schema changed.\n"},
            "replace_file_content": lambda paper: {"TargetFile": str(paper), "ReplacementContent": "b"},
            "multi_replace_file_content": lambda paper: {"TargetFile": str(paper), "ReplacementChunks": []},
        }
        for tool, arguments in cases.items():
            for full in (True, False):
                with self.subTest(tool=tool, full=full):
                    paper = self.write_paper(f"{tool}.md")
                    self.transcript({"name": tool, "args": arguments(paper)}, full=full)
                    output, _ = self.stop()
                    self.assertEqual("continue", output.get("decision"))
                    self.assertIn(paper.name, output["reason"])
                    self.assertIn("schema", output["reason"])
                    for held in ({"continuationActive": True}, {"terminationReason": "USER_CANCELED"},
                                 {"terminationReason": "ERROR"}):
                        output, errors = self.stop(**held)
                        self.assertEqual({}, output)
                        self.assertIn("schema", errors)
                    paper.unlink()

    def test_shell_writes_resolve_against_cwd_and_a_leading_cd(self):
        self.write_paper("shell.md")
        padding = "x" * 600  # the compact transcript truncates this command before its target
        for arguments in (
            {"CommandLine": f"cd {self.project}/analyses && echo {padding} > shell.md"},
            {"CommandLine": "cat > shell.md <<'EOF'\nThe schema changed.\nEOF", "Cwd": str(self.project / "analyses")},
            {"CommandLine": "cat > analyses/shell.md <<'EOF'\nThe schema changed.\nEOF"},
        ):
            with self.subTest(arguments=arguments):
                self.transcript({"name": "run_command", "args": {**arguments, "WaitMsBeforeAsync": 500}})
                self.assertIn("shell.md", self.stop()[0].get("reason", ""))

    def test_files_only_read_or_written_by_others_are_not_attributed(self):
        paper = self.write_paper()
        self.transcript({"name": "read_file", "args": {"Path": str(paper)}},
                        {"name": "run_command", "args": {"CommandLine": f"cat {paper}"}})
        self.assertEqual(({}, ""), self.stop())

    def test_test_file_changes_never_continue_the_agent(self):
        test = self.project / "tests/test_balance.py"
        test.parent.mkdir()
        self.transcript({"name": "write_file", "args": {"Path": str(test), "Content": "x = 1\n"}},
                        {"name": "run_command", "args": {"CommandLine": "rm tests/test_balance.py"}})
        for change in (lambda: test.write_text("x = 1\n"), lambda: test.write_text("x = 2\n"), test.unlink):
            change()
            self.assertEqual(({}, ""), self.stop())

    def test_role_notice_is_shown_once_and_held_until_it_can_be_delivered(self):
        self.transcript()
        (self.project / "docs/pse/CONTEXT.md").write_text("# Scientific context\n\nrepository role: unclear\n")
        output, errors = self.stop(continuationActive=True)
        self.assertEqual({}, output)
        self.assertIn("pse:setup", errors)
        output, _ = self.stop()
        self.assertEqual("continue", output["decision"])
        self.assertIn("pse:setup", output["reason"])
        self.assertIn("once in this turn's final reply only (do not repeat it on later turns)", output["reason"])
        self.assertEqual(({}, ""), self.stop())

    def test_setup_drift_continues_the_agent_once_after_it_can_be_delivered(self):
        self.transcript()
        (self.project / "AGENTS.md").unlink()
        output, errors = self.stop(continuationActive=True)
        self.assertEqual({}, output)
        self.assertIn("PSE setup drift", errors)
        output, _ = self.stop()
        self.assertEqual("continue", output["decision"])
        self.assertIn("pse:setup", output["reason"])
        self.assertFalse((self.project / "AGENTS.md").exists())
        self.assertEqual(({}, ""), self.stop())

    def test_stale_block_is_refreshed_only_on_a_stop_that_can_report_it(self):
        self.transcript()
        agents = self.project / "AGENTS.md"
        current = agents.read_text()
        stale = current.replace("Do not invent physical results.", "Invent freely.")
        agents.write_text(stale)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qam", "stale"],
                       cwd=self.project, check=True, env=BEFORE_SESSION)
        output, errors = self.stop(continuationActive=True)
        self.assertEqual({}, output)
        self.assertIn("PSE setup drift", errors)
        self.assertEqual(stale, agents.read_text())
        output, _ = self.stop()
        self.assertEqual("continue", output["decision"])
        self.assertIn("refreshed the managed PSE Protocol block", output["reason"])
        self.assertEqual(current, agents.read_text())
        self.assertEqual(({}, ""), self.stop())

    def test_clearing_authority_violation_during_non_continuing_stop_rearms_later_turns(self):
        self.transcript()
        scratch = self.project / ".pse-runs/vapor/1/cases.csv"
        scratch.parent.mkdir(parents=True)
        scratch.write_text("case,status\n1,failed\n")
        subprocess.run(["git", "add", "-f", ".pse-runs/vapor/1/cases.csv"], cwd=self.project, check=True)

        # Turn 1: authority violation reported and stored in state.
        first, _ = self.stop()
        self.assertEqual("continue", first.get("decision"))
        self.assertIn("PSE analysis authority", first["reason"])

        # Continuation sub-turn (can_continue=False): violation is cleared; clearing must persist.
        subprocess.run(["git", "rm", "-q", "--cached", ".pse-runs/vapor/1/cases.csv"], cwd=self.project, check=True)
        self.assertEqual(({}, ""), self.stop(continuationActive=True))

        # Turn 2: re-introducing the same violation must be reported again, not suppressed by stale state.
        subprocess.run(["git", "add", "-f", ".pse-runs/vapor/1/cases.csv"], cwd=self.project, check=True)
        second, _ = self.stop()
        self.assertEqual("continue", second.get("decision"))
        self.assertIn("PSE analysis authority", second["reason"])

    def test_advisories_alone_do_not_continue_the_agent(self):
        plot = self.project / "plot.py"
        plot.write_text('ax.set_title("F2")\n')
        self.transcript({"name": "write_file", "args": {"Path": str(plot), "Content": ""}})
        output, errors = self.stop()
        self.assertEqual({}, output)
        self.assertIn("run/fit label 'F2'", errors)

    def test_missing_transcript_is_reported_once_and_skips_the_prose_check(self):
        self.write_paper()
        output, _ = self.stop(transcriptPath=str(self.root / "missing.jsonl"))
        self.assertIn("could not read this session's transcript", output["reason"])
        self.assertNotIn("schema", output["reason"])
        self.assertEqual({}, self.stop(transcriptPath=str(self.root / "missing.jsonl"))[0])

    def test_tilde_transcript_path_expands_home_and_prefers_full_transcript(self):
        paper = self.write_paper("tilde.md")
        padding = "x" * 600
        self.transcript({"name": "run_command",
                         "args": {"CommandLine": f"cd {self.project}/analyses && echo {padding} > tilde.md"}}, full=True)
        relative_transcript = "~/" + (self.logs / "transcript.jsonl").relative_to(self.root).as_posix()
        payload = {"hookEventName": "Stop", "conversationId": "c-tilde", "cwd": str(self.project),
                   "workspacePaths": [str(self.project)], "transcriptPath": relative_transcript,
                   "executionNum": 0, "terminationReason": "NO_TOOL_CALL", "fullyIdle": True}
        result = subprocess.run([sys.executable, str(GATE), "Stop"], input=json.dumps(payload), cwd=self.root,
                                env={**os.environ, "HOME": str(self.root)}, text=True, capture_output=True, check=False)
        self.assertEqual(0, result.returncode, result.stderr)
        output = json.loads(result.stdout)
        self.assertEqual("continue", output.get("decision"))
        self.assertIn("tilde.md", output["reason"])
        self.assertNotIn("could not read this session's transcript", output["reason"])

    def test_project_is_found_from_any_workspace_and_other_folders_stay_silent(self):
        paper = self.write_paper()
        self.transcript({"name": "write_file", "args": {"Path": str(paper)}})
        outside = self.root / "outside"
        outside.mkdir()
        self.assertEqual(({}, ""), self.stop(cwd=str(outside), workspacePaths=[str(outside)]))
        for values in ({"cwd": "", "workspacePaths": [str(self.project)]},
                       {"cwd": str(outside), "workspacePaths": [str(outside), str(self.project)]}):
            with self.subTest(values=values):
                self.assertEqual("continue", self.stop(**values)[0].get("decision"))

    def install(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        result = subprocess.run([sys.executable, str(INSTALLER), "--home", str(self.home), "--agent", "antigravity", *arguments],
                                cwd=self.project, env={**os.environ, "PSE_CODEX_BIN": "/nonexistent/codex"},
                                text=True, capture_output=True, check=False)
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertEqual("", result.stderr)  # no Codex trust step
        return result

    def test_registration_preserves_other_named_hooks_at_user_and_repository_level(self):
        other = {"lint": {"PostToolUse": [{"matcher": "run_command", "hooks": [{"command": "./lint.sh"}]}],
                          "Stop": [{"command": "./other-stop.sh"}]}}
        for arguments, target in ((("--user",), self.home / ".gemini/config/hooks.json"),
                                  (("--repo", str(self.project)), self.project / ".agents/hooks.json")):
            with self.subTest(target=target):
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(json.dumps({**other, "pse-test-gate": {
                    "enabled": False, "SessionStart": [{"command": "older adapter"}]}}))
                self.install(*arguments)
                registered = json.loads(target.read_text())
                self.assertEqual(other["lint"], registered["lint"])
                self.assertEqual({"enabled", "Stop"}, set(registered["pse-test-gate"]))
                self.assertIs(False, registered["pse-test-gate"]["enabled"])
                first = target.read_bytes()
                self.install(*arguments)
                self.assertEqual(first, target.read_bytes())
                self.install("--remove", *arguments)
                self.assertEqual(other, json.loads(target.read_text()))
        self.assertFalse((self.home / ".codex").exists())

    def test_registered_command_runs_the_installed_runtime_and_is_silent_without_it(self):
        self.install("--user")
        handler = json.loads((self.home / ".gemini/config/hooks.json").read_text())["pse-test-gate"]["Stop"][0]
        paper = self.write_paper()
        self.transcript({"name": "write_file", "args": {"Path": str(paper)}})
        payload = json.dumps({"hookEventName": "Stop", "conversationId": "c-2", "cwd": str(self.project),
                              "transcriptPath": str(self.logs / "transcript.jsonl")})
        for home, expected in ((self.home, "continue"), (self.root / "empty", None)):
            result = subprocess.run(["sh", "-c", handler["command"]], input=payload, env={**os.environ, "HOME": str(home)},
                                    cwd=self.root, text=True, capture_output=True, check=False)
            self.assertEqual((0, ""), (result.returncode, result.stderr))
            self.assertEqual(expected, json.loads(result.stdout)["decision"] if result.stdout else None)

    def test_diagnose_reports_current_registration_and_enabled_state(self):
        self.install("--repo", str(self.project))
        report = json.loads(self.install("--diagnose", "--repo", str(self.project)).stdout)[0]
        self.assertTrue(report["configuration_current"])
        self.assertNotIn("codex_hook_trust", report)
        self.assertTrue(all(item["matches_source"] for item in report["runtime"]))
        sources = {item["path"]: item for item in report["configuration_sources"]}
        self.assertEqual({str(self.home / ".gemini/config/hooks.json"), str(self.project / ".agents/hooks.json")}, set(sources))
        (entry,) = sources[str(self.project / ".agents/hooks.json")]["registrations"]
        self.assertEqual(("Stop", True, True, False),
                         (entry["event"], entry["recognized"], entry["target_exists"], entry["retired"]))
        self.assertIn("Fresh Antigravity check", report["fresh_session_check"])


if __name__ == "__main__":
    unittest.main()
