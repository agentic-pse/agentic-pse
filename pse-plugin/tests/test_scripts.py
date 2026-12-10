from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest


ROOT = Path(__file__).resolve().parents[1]
NOW = int(time.time())
# Fixture commits predate the session, so its start can be read back from the reflog's whole seconds.
BEFORE_SESSION = {**os.environ, "GIT_COMMITTER_DATE": f"@{NOW - 3600} +0000", "GIT_AUTHOR_DATE": f"@{NOW - 3600} +0000"}
SESSION_START = {"type": "user", "timestamp": time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(NOW - 1800))}
sys.path.insert(0, str(ROOT / "plugin/scripts/workflow"))
from pse_hook_common import context_root, find_records_dir, nearest_context, project_settings, render_protocol  # noqa: E402


def setUpModule() -> None:
    # Offline tests: the Codex installer must not start the host Codex CLI (trust has its own test).
    previous = os.environ.get("PSE_CODEX_BIN")
    os.environ["PSE_CODEX_BIN"] = "/nonexistent/codex"
    unittest.addModuleCleanup(lambda: os.environ.pop("PSE_CODEX_BIN") if previous is None
                              else os.environ.__setitem__("PSE_CODEX_BIN", previous))


class ScriptBehaviorTests(unittest.TestCase):
    def test_validation_prefers_the_prepared_venv_unless_overridden(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            script = root / "scripts/validate.sh"
            script.parent.mkdir()
            shutil.copy(ROOT / "scripts/validate.sh", script)
            # Each stand-in fails the prerequisite probe and names itself.
            for name in (".venv/bin/python", "bin/python3", "bin/override"):
                python = root / name
                python.parent.mkdir(parents=True, exist_ok=True)
                python.write_text(f"#!/bin/sh\necho 'picked {name}'\nexit 1\n")
                python.chmod(0o755)
            env = {**os.environ, "PATH": f"{root / 'bin'}{os.pathsep}{os.environ['PATH']}"}
            env.pop("PSE_VALIDATION_PYTHON", None)

            def picked(**extra):
                return subprocess.run(["bash", str(script)], env={**env, **extra}, text=True, capture_output=True).stderr

            self.assertIn("picked .venv/bin/python", picked())
            self.assertIn("picked bin/override", picked(PSE_VALIDATION_PYTHON="bin/override"))
            (root / ".venv/bin/python").unlink()
            self.assertIn("picked bin/python3", picked())

    def test_retired_events_are_silent_successes(self):
        # Registrations from earlier versions outlive an upgrade, and exit 2 at UserPromptSubmit blocks the prompt.
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.hook_fixture(project, "tool")
            for event in ("SessionStart", "SubagentStart", "UserPromptSubmit"):
                self.assertEqual({}, self.run_hook(project, event, prompt="Act as the review sub-agent for this task."))
            self.assertFalse((project / ".git/pse-test-advisory").exists())

    def test_installed_hook_identifier_advisories_never_block(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.hook_fixture(root, 'tool')
            result = self.run_script('plugin/scripts/workflow/install_pse_hooks.py', '--home', str(root / 'home'), '--repo', str(root), '--agent', 'claude')
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            hook = root / 'home/.local/share/pse/hooks/pse-test-gate.py'
            transcript = root / 'session.jsonl'
            def record_writes(*paths: Path):
                self.write_claude_transcript(transcript, root, list(paths))
            def event(name):
                payload = {'cwd': str(root), 'session_id': 'installed', 'stop_hook_active': True}
                if name == 'Stop':
                    payload['transcript_path'] = str(transcript)
                result = subprocess.run([sys.executable, str(hook), name], cwd=root,
                    input=json.dumps(payload), text=True, capture_output=True)
                self.assertEqual(0, result.returncode, result.stderr)
                return json.loads(result.stdout) if result.stdout else {}
            (root / 'plot.py').write_text('ax.set_title("F2")')
            (root / 'deck.pptx').write_bytes(b'bad archive')
            record_writes(root / 'plot.py', root / 'deck.pptx')
            result = event('Stop')
            self.assertNotIn('decision', result)
            self.assertIn("run/fit label 'F2'", result['systemMessage'])
            self.assertIn('deck.pptx: incomplete scan:', result['systemMessage'])
            (root / 'analyses').mkdir()
            paper = root / 'analyses/paper.md'
            paper.write_text('The schema changed with A1.')
            record_writes(root / 'plot.py', root / 'deck.pptx', paper)
            result = event('Stop')
            self.assertEqual('block', result.get('decision'))
            self.assertIn('schema', result['reason'])
            self.assertNotIn('run/fit label', result['reason'])
            self.assertIn("run/fit label 'A1'", result['systemMessage'])


    def run_script(self, path: str, *args: str, env: dict[str, str] | None = None, cwd: Path = ROOT):
        return subprocess.run(
            ["bash", str(ROOT / path), *args] if path.endswith(".sh") else [sys.executable, str(ROOT / path), *args],
            cwd=cwd, env=env or os.environ.copy(), text=True, capture_output=True, check=False,
        )

    def git_fixture(self, root: Path) -> None:
        subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "add", "-A"], cwd=root, check=True)
        subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "commit", "-qm", "fixture"],
                       cwd=root, check=True, env=BEFORE_SESSION)

    def hook_fixture(self, root: Path, role: str, *, agent: str | None = "numerical scientist",
                     records: str = "docs/pse", settings: str = "") -> None:
        context = root / records / "CONTEXT.md"
        context.parent.mkdir(parents=True)
        context.write_text(
            f"# Scientific context\n\nrepository role: {role}\n"
            + (f"\n## Agent role\n\nagent role: {agent}\n\nOwn the numerical evidence.\n" if agent else "")
            + (f"\n## PSE settings\n{settings}" if settings else ""),
            encoding="utf-8",
        )
        found = project_settings(context.read_text(encoding="utf-8"))
        # A current block keeps setup-drift notices out of the other behaviors under test.
        (root / "AGENTS.md").write_text(
            render_protocol(role, agent, "Own the numerical evidence." if agent else "", None, found["packs"],
                            found["include_skills"], found["exclude_skills"], records) + "\n", encoding="utf-8")
        self.git_fixture(root)

    def run_hook(self, project: Path, event: str, **values: object) -> dict[str, object]:
        payload = {"cwd": str(project), "session_id": "hook-tests", **values}
        result = subprocess.run(
            [sys.executable, str(ROOT / "plugin/scripts/workflow/pse-test-gate.py"), event],
            cwd=project, input=json.dumps(payload), text=True, capture_output=True, check=False,
        )
        self.assertEqual(0, result.returncode, result.stderr)
        return json.loads(result.stdout) if result.stdout else {}

    def test_stop_allows_a_status_update_in_both_repository_roles(self):
        for role in ("analysis", "tool"):
            with self.subTest(role=role), tempfile.TemporaryDirectory() as directory:
                project = Path(directory)
                self.hook_fixture(project, role)
                transcript = self.write_claude_transcript(project / "session.jsonl", project, [])
                result = self.run_hook(project, "Stop", last_assistant_message="The job is running.",
                                       transcript_path=str(transcript))
                self.assertEqual({}, result)

    def write_claude_transcript(self, path: Path, cwd: Path, files: list[Path]) -> Path:
        path.write_text("\n".join(json.dumps(record) for record in (SESSION_START, *(
            {"type": "assistant", "cwd": str(cwd), "message": {"content": [
                {"type": "tool_use", "name": "Write", "input": {"file_path": str(item), "content": ""}}]}}
            for item in files))) + "\n", encoding="utf-8")
        return path

    def test_prose_check_follows_worktree_edits_not_merged_text(self):
        git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com"]
        with tempfile.TemporaryDirectory() as directory:
            origin, project = Path(directory) / "origin.git", Path(directory) / "main"
            project.mkdir()
            self.hook_fixture(project, "tool")
            subprocess.run(["git", "init", "-q", "--bare", str(origin)], check=True)
            subprocess.run(["git", "remote", "add", "origin", str(origin)], cwd=project, check=True)
            subprocess.run(["git", "push", "-q", "origin", "main"], cwd=project, check=True)
            subprocess.run(["git", "remote", "set-head", "origin", "main"], cwd=project, check=True)

            # Reviewed text merged upstream and pulled into the main checkout is not this session's writing.
            (project / "analyses").mkdir(exist_ok=True)
            (project / "analyses/merged.md").write_text("The schema is fixed.\n", encoding="utf-8")
            subprocess.run([*git, "add", "analyses/merged.md"], cwd=project, check=True)
            subprocess.run([*git, "commit", "-qm", "merged"], cwd=project, check=True)
            subprocess.run(["git", "push", "-q", "origin", "main"], cwd=project, check=True)
            subprocess.run(["git", "fetch", "-q", "origin"], cwd=project, check=True)
            transcript = self.write_claude_transcript(Path(directory) / "session.jsonl", project, [project / "analyses/merged.md"])
            merged = self.run_hook(project, "Stop", stop_hook_active=True, last_assistant_message="Done.",
                                   transcript_path=str(transcript))
            self.assertNotIn("merged.md", json.dumps(merged))

            # The same wording written in a lane's worktree is the live edit and is checked there.
            lane = Path(directory) / "lane"
            subprocess.run(["git", "worktree", "add", "-q", "-b", "lane", str(lane)], cwd=project, check=True)
            (lane / "analyses").mkdir(exist_ok=True)
            (lane / "analyses/notes.md").write_text("The schema changed.\n", encoding="utf-8")
            (lane / "analyses/shell.md").write_text("The schema moved.\n", encoding="utf-8")
            self.write_claude_transcript(transcript, lane, [lane / "analyses/notes.md", lane / "analyses/shell.md"])
            live = self.run_hook(project, "Stop", stop_hook_active=True, last_assistant_message="Done.",
                                 transcript_path=str(transcript))
            self.assertEqual("block", live.get("decision"))
            self.assertIn("notes.md", live["reason"])
            self.assertNotIn("merged.md", live["reason"])

    def test_prose_check_attributes_committed_lane_edits_but_not_existing_branches(self):
        git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com"]
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "main"
            project.mkdir()
            self.hook_fixture(project, "tool")  # local-only: no origin, no upstream
            subprocess.run([*git, "switch", "-q", "-c", "other"], cwd=project, check=True, env=BEFORE_SESSION)
            (project / "analyses").mkdir(exist_ok=True)
            (project / "analyses/other.md").write_text("The schema is older work.\n", encoding="utf-8")
            subprocess.run([*git, "add", "analyses/other.md"], cwd=project, check=True)
            subprocess.run([*git, "commit", "-qm", "other"], cwd=project, check=True, env=BEFORE_SESSION)
            subprocess.run([*git, "switch", "-q", "main"], cwd=project, check=True, env=BEFORE_SESSION)
            broken = Path(directory) / "broken"
            subprocess.run(["git", "worktree", "add", "-q", "--detach", str(broken)], cwd=project, check=True)
            (broken / ".git").unlink()

            # Reviewing an existing branch in a new worktree does not attribute its prose to the session.
            review = Path(directory) / "review"
            subprocess.run(["git", "worktree", "add", "-q", str(review), "other"], cwd=project, check=True)
            transcript = self.write_claude_transcript(Path(directory) / "session.jsonl", review, [review / "analyses/other.md"])
            checked_out = self.run_hook(project, "Stop", stop_hook_active=True, last_assistant_message="Done.",
                                        transcript_path=str(transcript))
            self.assertNotIn("other.md", json.dumps(checked_out))

            # A lane's committed edit is still this session's writing, and a broken checkout is skipped.
            lane = Path(directory) / "lane"
            subprocess.run(["git", "worktree", "add", "-q", "-b", "lane", str(lane)], cwd=project, check=True)
            (lane / "analyses").mkdir(exist_ok=True)
            (lane / "analyses/notes.md").write_text("The schema changed.\n", encoding="utf-8")
            (lane / "analyses/shell.md").write_text("The schema moved.\n", encoding="utf-8")
            subprocess.run([*git, "add", "analyses/notes.md"], cwd=lane, check=True)
            subprocess.run([*git, "commit", "-qm", "lane"], cwd=lane, check=True)
            self.write_claude_transcript(transcript, lane, [lane / "analyses/notes.md", lane / "analyses/shell.md"])
            committed = self.run_hook(project, "Stop", stop_hook_active=True, last_assistant_message="Done.",
                                      transcript_path=str(transcript))
            self.assertEqual("block", committed.get("decision"))
            self.assertIn("notes.md", committed["reason"])
            self.assertNotIn("unavailable", json.dumps(committed))

    def test_prose_check_attributes_only_this_sessions_transcript_writes(self):
        git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com"]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project, lane, other = root / "main", root / "lane", root / "other"
            project.mkdir()
            self.hook_fixture(project, "tool")
            for checkout in (lane, other):
                subprocess.run(["git", "worktree", "add", "-q", "-b", checkout.name, str(checkout)], cwd=project, check=True)
                (checkout / "analyses").mkdir(exist_ok=True)
            (lane / "analyses/notes.md").write_text("The schema changed.\n", encoding="utf-8")
            (lane / "analyses/shell.md").write_text("The schema moved.\n", encoding="utf-8")
            # Another session commits prose in a sibling worktree after this session started.
            (other / "analyses/other.md").write_text("The schema is another session's.\n", encoding="utf-8")
            subprocess.run([*git, "add", "analyses/other.md"], cwd=other, check=True)
            subprocess.run([*git, "commit", "-qm", "other"], cwd=other, check=True)

            claude = root / "claude.jsonl"
            claude.write_text("\n".join(json.dumps(record) for record in (
                SESSION_START,
                {"type": "assistant", "cwd": str(project), "message": {"content": [
                    {"type": "tool_use", "name": "Write", "input": {"file_path": str(lane / "analyses/notes.md"), "content": "The schema changed.\n"}}]}},
                {"type": "assistant", "cwd": str(project), "message": {"content": [
                    {"type": "tool_use", "name": "Bash", "input": {"command": f"python3 check_prose.py {other / 'analyses/other.md'}"}}]}},
                {"type": "assistant", "cwd": str(lane), "message": {"content": [
                    {"type": "tool_use", "name": "Bash", "input": {"command": "cat > analyses/shell.md <<'EOF'\nThe schema moved.\nEOF"}}]}},
            )) + "\n", encoding="utf-8")
            codex = root / "rollout.jsonl"
            codex.write_text("\n".join(json.dumps(record) for record in (
                {"timestamp": SESSION_START["timestamp"], "type": "session_meta", "payload": {"cwd": str(project)}},
                {"type": "turn_context", "payload": {"cwd": str(lane)}},
                {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input":
                    'text(await tools.apply_patch("*** Begin Patch\\n*** Add File: analyses/notes.md\\n+The schema changed.\\n*** End Patch"))'}},
                {"type": "response_item", "payload": {"type": "message", "role": "user", "content": [
                    {"type": "input_text", "text": f"*** Begin Patch\n*** Update File: {other / 'analyses/other.md'}\n"}]}},
                {"type": "turn_context", "payload": {"cwd": str(project)}},
                {"type": "response_item", "payload": {"type": "custom_tool_call", "name": "exec", "input":
                    f'text(await tools.exec_command({{cmd: "cat > analyses/shell.md <<\'EOF\'\\nThe schema moved.\\nEOF", workdir: "{lane}"}}))'}},
            )) + "\n", encoding="utf-8")

            for host, transcript in (("claude", claude), ("codex", codex)):
                with self.subTest(host=host):
                    result = self.run_hook(project, "Stop", stop_hook_active=True, last_assistant_message="Done.",
                                           transcript_path=str(transcript))
                    self.assertEqual("block", result.get("decision"))
                    self.assertIn("notes.md", result["reason"])
                    self.assertIn("shell.md", result["reason"])
                    self.assertNotIn("other.md", json.dumps(result))
                    self.assertNotIn("could not read", json.dumps(result))

            with self.subTest(host="no transcript"):
                fallback = self.run_hook(project, "Stop", stop_hook_active=True, last_assistant_message="Done.",
                                         transcript_path=str(root / "missing.jsonl"))
                self.assertNotIn("decision", fallback)
                self.assertNotIn("other.md", json.dumps(fallback))
                self.assertIn("could not read this session's transcript", fallback.get("systemMessage", ""))

    def test_test_file_changes_produce_no_output(self):
        git = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com"]
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory) / "main"
            (project / "tests").mkdir(parents=True)
            for name in ("edited", "renamed", "deleted"):
                (project / f"tests/test_{name}.py").write_text(f"{name} = 1\n", encoding="utf-8")
            self.hook_fixture(project, "tool")
            transcript = Path(directory) / "session.jsonl"
            tests = project / "tests"
            steps = {
                "add": lambda: (tests / "test_added.py").write_text("x = 1\n", encoding="utf-8"),
                "edit": lambda: (tests / "test_edited.py").write_text("x = 2\n", encoding="utf-8"),
                "rename": lambda: subprocess.run(["git", "mv", "tests/test_renamed.py", "tests/test_moved.py"],
                                                 cwd=project, check=True),
                "delete": lambda: (tests / "test_deleted.py").unlink(),
                "commit": lambda: (subprocess.run(["git", "add", "-A"], cwd=project, check=True),
                                   subprocess.run([*git, "commit", "-qm", "tests"], cwd=project, check=True)),
            }
            self.write_claude_transcript(transcript, project, [tests / "test_added.py", tests / "test_edited.py"])
            with transcript.open("a", encoding="utf-8") as stream:
                for command in ("git mv tests/test_renamed.py tests/test_moved.py", "rm tests/test_deleted.py"):
                    stream.write(json.dumps({"type": "assistant", "cwd": str(project), "message": {"content": [
                        {"type": "tool_use", "name": "Bash", "input": {"command": command}}]}}) + "\n")
            for step, change in steps.items():
                change()
                # A new session and a continuing one both stay silent.
                for session in ("continuing", f"new-{step}"):
                    with self.subTest(step=step, session=session):
                        self.assertEqual({}, self.run_hook(project, "Stop", session_id=session,
                                                           transcript_path=str(transcript)))

    def test_state_saved_by_the_test_reporting_version_is_kept_after_an_upgrade(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.hook_fixture(project, "unclear")
            transcript = str(self.write_claude_transcript(project / "session.jsonl", project, []))
            self.run_hook(project, "Stop", transcript_path=transcript)
            (state,) = (project / ".git/pse-test-advisory").glob("*.json")
            state.write_text(json.dumps({"schema_version": 6, "since": NOW - 1800, "role_noted": True, "tests": {
                str(project): {"head": None, "dirty": {"tests/test_old.py": "0" * 64}}}}), encoding="utf-8")
            self.assertEqual({}, self.run_hook(project, "Stop", transcript_path=transcript))

    def test_prose_check_reads_glossary_terms_and_avoid_lists_with_scope(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.hook_fixture(project, "tool")
            (project / "GLOSSARY.md").write_text(
                "# Heat transfer\n\n## Language\n\n### Evidence\n\n"
                "**schema**:\nA named scientific classification.\n_Avoid_: classification token\n"
                "Source: paper §2\nScope: analyses/*\n"
            )
            (project / "analyses").mkdir()
            inside = project / "analyses/report.md"
            outside = project / "report.md"
            inside.write_text("The schema is fixed.\n")
            outside.write_text(inside.read_text())
            checker = "plugin/scripts/workflow/check_prose.py"
            accepted = self.run_script(checker, str(inside), cwd=project)
            self.assertEqual(0, accepted.returncode, accepted.stdout + accepted.stderr)
            rejected = self.run_script(checker, str(outside), cwd=project)
            self.assertEqual(1, rejected.returncode, rejected.stdout + rejected.stderr)
            self.assertIn("avoid 'schema'", rejected.stdout)
            inside.write_text("The classification token is fixed.\n")
            avoided = self.run_script(checker, str(inside), cwd=project)
            self.assertEqual(1, avoided.returncode, avoided.stdout + avoided.stderr)
            self.assertIn("classification token", avoided.stdout)
            self.assertIn("GLOSSARY.md", avoided.stdout)
            inside.write_text("The schema is fixed.\n")
            transcript = self.write_claude_transcript(project / "session.jsonl", project, [inside, outside])
            accepted_stop = self.run_hook(project, "Stop", stop_hook_active=True, transcript_path=str(transcript))
            self.assertNotIn("decision", accepted_stop)
            self.assertIn("report.md", accepted_stop.get("systemMessage", ""))
            self.assertNotIn(str(inside), accepted_stop.get("systemMessage", ""))
            self.assertNotIn("GLOSSARY.md", accepted_stop.get("systemMessage", ""))
            inside.write_text("The classification token changed.\n")
            avoided_stop = self.run_hook(project, "Stop", stop_hook_active=True, transcript_path=str(transcript))
            self.assertEqual("block", avoided_stop.get("decision"))
            self.assertIn("classification token", avoided_stop["reason"])
            self.assertIn("GLOSSARY.md", avoided_stop["reason"])

    def test_mapped_avoids_use_context_scopes_and_keep_plugin_checks_available(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.hook_fixture(root, "tool")
            (root / "GLOSSARY-MAP.md").write_text("# Glossary Map\n\n## Contexts\n\n- [Heat](./src/heat/GLOSSARY.md): heat\n- [Mass](./src/mass/GLOSSARY.md): mass\n- [Lazy](./src/lazy/GLOSSARY.md): not written yet\n")
            for name, term in (("heat", "heat flux"), ("mass", "mass flux")):
                path = root / "src" / name
                path.mkdir(parents=True)
                (path / "GLOSSARY.md").write_text(f"# {name}\n\n## Language\n\n**{term}**:\nTransfer per area.\n_Avoid_: flow\nSource: paper §2\n")
                (path / "report.md").write_text("The flow is fixed.\n")
            checker = "plugin/scripts/workflow/check_prose.py"
            for name, term in (("heat", "heat flux"), ("mass", "mass flux")):
                checked = self.run_script(checker, str(root / "src" / name / "report.md"), cwd=root)
                self.assertEqual(1, checked.returncode, checked.stdout + checked.stderr)
                self.assertIn(term, checked.stdout)
                self.assertNotIn("configuration error", checked.stdout)
            outside = root / "report.md"
            outside.write_text("The flow is fixed.\n")
            self.assertEqual(0, self.run_script(checker, str(outside), cwd=root).returncode)
            # A map link through `..` still scopes its glossary to the resolved directory.
            with (root / "GLOSSARY-MAP.md").open("a") as stream:
                stream.write("- [Analyses](./src/heat/../../analyses/GLOSSARY.md): analyses\n")
            (root / "analyses").mkdir()
            (root / "analyses/GLOSSARY.md").write_text("# Analyses\n\n## Language\n\n**analysis flux**:\nMeasured transfer.\n_Avoid_: stream\nSource: paper §5\n")
            (root / "analyses/report.md").write_text("The stream is fixed.\n")
            mapped = self.run_script(checker, str(root / "analyses/report.md"), cwd=root)
            self.assertEqual(1, mapped.returncode, mapped.stdout + mapped.stderr)
            self.assertIn("analysis flux", mapped.stdout)
            # Identical rules with overlapping scopes are not conflicting authorities.
            for name in ("heat", "mass"):
                with (root / "src" / name / "GLOSSARY.md").open("a") as stream:
                    stream.write("\n**Common term**:\nShared name.\n_Avoid_: old name\nSource: paper §3\nScope: `reports/*`\n")
            for name, suffix in (("heat", "md"), ("mass", "qmd")):
                with (root / "src" / name / "GLOSSARY.md").open("a") as stream:
                    stream.write(f"\n**{name} report**:\nReport type.\n_Avoid_: report token\nSource: paper §4\nScope: `reports/*.{suffix}`\n")
            (root / "reports").mkdir()
            for suffix in ("md", "qmd"):
                report = root / "reports" / f"study.{suffix}"
                report.write_text("The report token is fixed.\n")
                checked = self.run_script(checker, str(report), cwd=root)
                self.assertEqual(1, checked.returncode, checked.stdout + checked.stderr)
                self.assertNotIn("configuration error", checked.stdout)
            outside.write_text("The schema is fixed.\n")
            checked = self.run_script(checker, str(outside), cwd=root)
            self.assertEqual(1, checked.returncode, checked.stdout + checked.stderr)
            self.assertIn("avoid 'schema'", checked.stdout)
            transcript = self.write_claude_transcript(root / "session.jsonl", root, [outside])
            stop = self.run_hook(root, "Stop", stop_hook_active=True, transcript_path=str(transcript))
            self.assertNotIn("decision", stop)
            self.assertIn("avoid 'schema'", stop.get("systemMessage", ""))
            self.assertNotIn("unavailable", json.dumps(stop))

    def test_stop_hook_scopes_scientific_prose_blocking_and_ordinary_doc_advisories(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.hook_fixture(root, "tool")
            transcript = root / "session.jsonl"

            # Ordinary repo docs outside docs/pse/ and analyses/ warn without blocking.
            for name in ("README.md", "AGENTS.md", "docs/guide.md"):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("The schema changed.\n", encoding="utf-8")
                self.write_claude_transcript(transcript, root, [target])
                result = self.run_hook(root, "Stop", stop_hook_active=True, transcript_path=str(transcript))
                with self.subTest(ordinary=name):
                    self.assertNotIn("decision", result)
                    self.assertIn("avoid 'schema'", result.get("systemMessage", ""))
                target.unlink()

            # Scientific prose (.tex, .qmd, docs/pse/**/*.md, analyses/**/*.md) blocks.
            for name in ("paper.tex", "study.qmd", "docs/pse/notes.md", "analyses/exp1/summary.md"):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("The schema changed.\n", encoding="utf-8")
                self.write_claude_transcript(transcript, root, [target])
                result = self.run_hook(root, "Stop", stop_hook_active=True, transcript_path=str(transcript))
                with self.subTest(scientific=name):
                    self.assertEqual("block", result.get("decision"))
                    self.assertIn("avoid 'schema'", result.get("reason", ""))
                target.unlink()

    def test_stop_hook_allows_domain_wording_in_decks_and_checks_fork_local_records(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            self.hook_fixture(root, "analysis")
            transcript = root / "session.jsonl"
            deck = root / "slides/deck.tex"
            deck.parent.mkdir()
            deck.write_text(
                "\\begin{frame}<1-2>{Fit F12}\n"
                "We regressed the NRTL parameters against the VLE data.\n"
                "The synthesis route gives complete conversion.\n"
                "Robustness to feed composition was tested.\n\\end{frame}\n", encoding="utf-8")
            self.write_claude_transcript(transcript, root, [deck])
            result = self.run_hook(root, "Stop", stop_hook_active=True, transcript_path=str(transcript))
            self.assertNotIn("decision", result)
            self.assertIn("run/fit label 'F12'", result.get("systemMessage", ""))
            self.assertNotIn("avoid '", result.get("systemMessage", ""))

            # Records kept out of upstream through .git/info/exclude are still this session's prose.
            with (root / ".git/info/exclude").open("a", encoding="utf-8") as stream:
                stream.write("/analyses/\n")
            note = root / "analyses/fork.md"
            note.parent.mkdir()
            note.write_text("The schema changed.\n", encoding="utf-8")
            self.write_claude_transcript(transcript, root, [note])
            result = self.run_hook(root, "Stop", stop_hook_active=True, transcript_path=str(transcript))
            self.assertEqual("block", result.get("decision"))
            self.assertIn("avoid 'schema'", result.get("reason", ""))

    def test_install_pse_hooks_respects_agent_config_env_when_home_is_omitted(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "repo"
            self.hook_fixture(project, "tool")
            fake_home = root / "home"
            fake_home.mkdir()
            codex_dir = root / "custom-codex"
            claude_dir = root / "custom-claude"
            env = {
                **os.environ,
                "HOME": str(fake_home),
                "CODEX_HOME": str(codex_dir),
                "CLAUDE_CONFIG_DIR": str(claude_dir),
            }
            installer = [sys.executable, str(ROOT / "plugin/scripts/workflow/install_pse_hooks.py")]

            for agent, expected_file in (
                ("codex", codex_dir / "hooks.json"),
                ("claude", claude_dir / "settings.json"),
            ):
                with self.subTest(agent=agent):
                    added = subprocess.run([*installer, "--agent", agent, "--user"],
                                           cwd=project, env=env, text=True, capture_output=True, check=False)
                    self.assertEqual(0, added.returncode, added.stderr)
                    self.assertTrue(expected_file.is_file(), added.stdout + added.stderr)
                    self.assertFalse((fake_home / (".codex/hooks.json" if agent == "codex" else ".claude/settings.json")).exists())

                    diag = subprocess.run([*installer, "--agent", agent, "--diagnose", "--repo", str(project)],
                                          cwd=project, env=env, text=True, capture_output=True, check=False)
                    self.assertEqual(0, diag.returncode, diag.stderr)
                    report = json.loads(diag.stdout)[0]
                    sources = {entry["path"]: entry for entry in report["configuration_sources"]}
                    self.assertIn(str(expected_file.resolve()), sources)
                    self.assertTrue(sources[str(expected_file.resolve())]["exists"])

                    removed = subprocess.run([*installer, "--agent", agent, "--remove", "--user"],
                                             cwd=project, env=env, text=True, capture_output=True, check=False)
                    self.assertEqual(0, removed.returncode, removed.stderr)
                    self.assertEqual({"hooks": {}} if agent == "claude" else {"hooks": {}, "description": json.loads(expected_file.read_text())["description"]},
                                     json.loads(expected_file.read_text()))

            # Explicit --home isolates from CODEX_HOME / CLAUDE_CONFIG_DIR.
            explicit_home = root / "explicit-home"
            explicit = subprocess.run([*installer, "--agent", "claude", "--user", "--home", str(explicit_home)],
                                      cwd=project, env=env, text=True, capture_output=True, check=False)
            self.assertEqual(0, explicit.returncode, explicit.stderr)
            self.assertTrue((explicit_home / ".claude/settings.json").is_file())

    def test_check_latex_toolchain_accepts_system_texlive_and_tinytex(self):
        checker = ROOT / "plugin/scripts/visualize/check-latex-toolchain.sh"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            fake_home = root / "home"
            tinytex = fake_home / ".TinyTeX"
            tinytex_bin = tinytex / "bin"
            system_texmf = root / "usr/share/texlive"
            system_bin = root / "usr/bin"
            for folder in (tinytex_bin, system_texmf, system_bin):
                folder.mkdir(parents=True)

            def make_bin(folder: Path, texmf_root: Path) -> None:
                (folder / "quarto").write_text("#!/usr/bin/env bash\necho 1.6.0\n")
                (folder / "kpsewhich").write_text(
                    "#!/usr/bin/env bash\n"
                    f'if [[ "${{1:-}}" == "-var-value=TEXMFROOT" ]]; then echo "{texmf_root}"; exit 0; fi\n'
                    'echo "/fake/$1"\n'
                )
                (folder / "lualatex").write_text("#!/usr/bin/env bash\necho 'This is LuaHBTeX, Version 1.18.0'\n")
                for tool in ("latexmk", "biber", "dvilualatex", "dvisvgm"):
                    (folder / tool).write_text("#!/usr/bin/env bash\nexit 0\n")
                for tool in ("quarto", "kpsewhich", "lualatex", "latexmk", "biber", "dvilualatex", "dvisvgm"):
                    (folder / tool).chmod(0o755)

            make_bin(system_bin, system_texmf)
            make_bin(tinytex_bin, tinytex)

            with self.subTest(distribution="system TeX Live"):
                env = {**os.environ, "HOME": str(fake_home), "PATH": f"{system_bin}:/usr/bin:/bin"}
                result = subprocess.run(["bash", str(checker)], env=env, text=True, capture_output=True, check=False)
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertIn("PSE LaTeX toolchain ready", result.stdout)
                self.assertIn(f"distribution: TeX Live ({system_texmf})", result.stdout)

            with self.subTest(distribution="TinyTeX"):
                env = {**os.environ, "HOME": str(fake_home), "PATH": f"{tinytex_bin}:/usr/bin:/bin"}
                result = subprocess.run(["bash", str(checker)], env=env, text=True, capture_output=True, check=False)
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
                self.assertIn("PSE LaTeX toolchain ready", result.stdout)
                self.assertIn(f"distribution: TinyTeX ({tinytex})", result.stdout)

            with self.subTest(distribution="mixed TeX Live and TinyTeX"):
                mixed_bin = root / "mixed-bin"
                mixed_bin.mkdir()
                make_bin(mixed_bin, system_texmf)
                (mixed_bin / "lualatex").unlink()
                (mixed_bin / "lualatex").symlink_to(tinytex_bin / "lualatex")
                env = {**os.environ, "HOME": str(fake_home), "PATH": f"{mixed_bin}:/usr/bin:/bin"}
                result = subprocess.run(["bash", str(checker)], env=env, text=True, capture_output=True, check=False)
                self.assertNotEqual(0, result.returncode)
                self.assertIn("resolves inside TinyTeX", result.stderr)

    def test_user_registration_is_added_and_removed_without_touching_other_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            home = Path(directory)
            settings = home / ".claude/settings.json"
            settings.parent.mkdir()
            original = {"model": "opus", "hooks": {"Stop": [{"hooks": [{"type": "command", "command": "notify.sh done"}]}]}}
            settings.write_text(json.dumps(original), encoding="utf-8")
            installer = [sys.executable, str(ROOT / "plugin/scripts/workflow/install_pse_hooks.py"),
                         "--agent", "claude", "--user", "--home", str(home)]
            added = subprocess.run(installer, text=True, capture_output=True, check=False)
            self.assertEqual(0, added.returncode, added.stderr)
            registered = json.loads(settings.read_text(encoding="utf-8"))
            self.assertEqual("opus", registered["model"])
            self.assertEqual({"Stop"}, set(registered["hooks"]))
            self.assertIn("notify.sh done", json.dumps(registered["hooks"]["Stop"]))
            removed = subprocess.run([*installer, "--remove"], text=True, capture_output=True, check=False)
            self.assertEqual(0, removed.returncode, removed.stderr)
            self.assertEqual(original, json.loads(settings.read_text(encoding="utf-8")))

    def test_unconfirmed_repository_role_is_reported_once_per_session(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.hook_fixture(project, "unclear")
            transcript = str(self.write_claude_transcript(project / "session.jsonl", project, []))
            first = self.run_hook(project, "Stop", transcript_path=transcript)
            self.assertIn("ask the investigator to run pse:setup", first["systemMessage"])
            self.assertNotIn("decision", first)
            self.assertEqual({}, self.run_hook(project, "Stop", transcript_path=transcript))

    def test_installed_hook_reports_setup_drift_once_per_session_without_editing(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project, home = root / "repo", root / "home"
            project.mkdir()
            self.hook_fixture(project, "analysis")
            installed = self.run_script("plugin/scripts/workflow/install_pse_hooks.py",
                                        "--home", str(home), "--agent", "claude", "--user")
            self.assertEqual(0, installed.returncode, installed.stderr)
            runtime = home / ".local/share/pse/hooks"
            # An update must not retire the files the comparison renders from.
            updated = self.run_script("plugin/scripts/workflow/install_pse_hooks.py",
                                      "--home", str(home), "--agent", "claude", "--user", "--replace-runtime")
            self.assertEqual(0, updated.returncode, updated.stderr)
            for name in ("pse-protocol.md", "pse-skill-routing.txt", "pse-packs.json"):
                self.assertTrue((runtime / name).is_file(), name)
            transcript = str(self.write_claude_transcript(root / "session.jsonl", project, []))
            agents = project / "AGENTS.md"

            def stop(session: str) -> str:
                result = subprocess.run(
                    [sys.executable, str(runtime / "pse-test-gate.py"), "Stop"], cwd=project, text=True,
                    capture_output=True, input=json.dumps(
                        {"cwd": str(project), "session_id": session, "transcript_path": transcript}))
                self.assertEqual(0, result.returncode, result.stderr)
                output = json.loads(result.stdout) if result.stdout else {}
                self.assertNotIn("decision", output)
                return output.get("systemMessage", "")

            def setup(*arguments: str) -> None:
                applied = self.run_script("plugin/scripts/workflow/setup_scientific_project.py",
                                          "--repo", str(project), *arguments)
                self.assertEqual(0, applied.returncode, applied.stdout + applied.stderr)

            # What Setup writes is what the installed runtime expects, with and without the adoption pointer.
            for adoption in ("none", "zotero"):
                setup("--reconcile", "--approve", "--role", "analysis", "--source-data-adoption", adoption)
                with self.subTest(current=adoption):
                    self.assertEqual("", stop(f"current-{adoption}"))
            current = agents.read_text(encoding="utf-8")
            stale = current.replace("Do not invent physical results.", "Invent freely.")
            self.assertNotEqual(current, stale)
            for name, text, expected in (
                ("absent", None, "no managed PSE Protocol block"),
                ("unmanaged", "# Project\n", "no managed PSE Protocol block"),
                ("unmatched", current.replace("<!-- PSE:END PROTOCOL -->", ""), "unmatched"),
                ("legacy", current.replace("<!-- PSE:", "<!-- CSE:"), "legacy CSE"),
            ):
                agents.unlink(missing_ok=True)
                if text is not None:
                    agents.write_text(text, encoding="utf-8")
                with self.subTest(drift=name):
                    first = stop(name)
                    self.assertIn(expected, first)
                    self.assertIn("pse:setup", first)
                    self.assertEqual("", stop(name))
                    self.assertEqual(text, agents.read_text(encoding="utf-8") if agents.exists() else None)

            # The agent role is optional: without one the block renders without it and is still compared.
            context = project / "docs/pse/CONTEXT.md"
            confirmed = context.read_text(encoding="utf-8")
            context.write_text("# Scientific context\n\nrepository role: analysis\n", encoding="utf-8")
            agents.write_text(render_protocol("analysis", None) + "\n", encoding="utf-8")
            self.assertEqual("", stop("no-agent-role"))
            agents.write_text(stale, encoding="utf-8")
            self.assertIn("refreshed the managed PSE Protocol block", stop("unresolved"))
            agents.unlink()
            self.assertIn("no managed PSE Protocol block", stop("no-agent-role-missing-block"))
            context.write_text(confirmed, encoding="utf-8")

            # An incomplete runtime skips the comparison instead of failing.
            agents.write_text(stale, encoding="utf-8")
            (runtime / "pse-protocol.md").unlink()
            self.assertEqual("", stop("no-template"))

    def test_installed_hook_reports_authority_findings_from_git_without_a_transcript(self):
        for rigor in ("gated", "advisory"):
            with self.subTest(rigor=rigor), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                project, home = root / "repo", root / "home"
                project.mkdir()
                self.hook_fixture(project, "analysis", settings=f"\nworkflow rigor: {rigor}\nprose gate: off\n")
                installed = self.run_script("plugin/scripts/workflow/install_pse_hooks.py",
                                            "--home", str(home), "--agent", "claude", "--user")
                self.assertEqual(0, installed.returncode, installed.stderr)
                runtime = home / ".local/share/pse/hooks"

                def stop(session: str) -> str:
                    # No transcript_path: the verdict comes from Git objects alone.
                    result = subprocess.run([sys.executable, str(runtime / "pse-test-gate.py"), "Stop"], cwd=project,
                                            input=json.dumps({"cwd": str(project), "session_id": session}),
                                            text=True, capture_output=True)
                    self.assertEqual(0, result.returncode, result.stderr)
                    output = json.loads(result.stdout) if result.stdout else {}
                    self.assertNotIn("decision", output)
                    return output.get("systemMessage", "")

                def git(*arguments: str) -> None:
                    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *arguments],
                                   cwd=project, check=True, capture_output=True)

                self.assertEqual("", stop("clean"))
                scratch = project / ".pse-runs/fit/1/cases.csv"
                scratch.parent.mkdir(parents=True)
                scratch.write_text("case,status\n1,failed\n")
                (project / ".gitignore").write_text(".pse-runs/\n")
                git("add", "-f", ".gitignore", str(scratch))
                first = stop("scratch")
                self.assertIn("PSE analysis authority: 1 finding(s)", first)
                self.assertIn(".pse-runs/fit/1/cases.csv: scratch or generated output must not be tracked", first)
                self.assertEqual("", stop("scratch"))  # the same verdict is shown once per session
                self.assertIn(".pse-runs/fit/1/cases.csv", stop("another-session"))
                git("rm", "-q", "--cached", str(scratch))

                # An enrolled study with an unlisted sibling under results/.
                study = project / "analyses/fit"
                (study / "results").mkdir(parents=True)
                (study / "results/fit.csv").write_text("case,P_kPa\n1,10.1\n")
                (study / "results/option_2.csv").write_text("case,P_kPa\n1,11\n")
                (project / "analyses/authority.json").write_text(json.dumps({"schema": 1, "studies": {"fit": {
                    "root": "analyses/fit",
                    "supporting": {"fit": {"path": "analyses/fit/results/fit.csv", "reader": "replay"}}}}}))
                git("add", "analyses")
                self.assertIn("analyses/fit/results/option_2.csv: tracked output has no exact entry",
                              stop("scratch"))
                cli = self.run_script("plugin/scripts/workflow/check_analysis_authority.py", "validate", "--staged",
                                      "--repo", str(project))
                self.assertEqual(1, cli.returncode, cli.stdout)
                self.assertIn("option_2.csv", cli.stdout)
                git("rm", "-q", "--cached", "analyses/fit/results/option_2.csv")
                self.assertEqual("", stop("scratch"))

                # A runtime installed before the checker shipped degrades to a one-time notice.
                (runtime / "check_analysis_authority.py").unlink()
                self.assertIn("lacks check_analysis_authority.py", stop("old-runtime"))
                self.assertEqual("", stop("old-runtime"))

    def test_stop_hook_refreshes_only_a_stale_managed_block_that_git_can_restore(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "repo"
            project.mkdir()
            self.hook_fixture(project, "analysis")
            agents = project / "AGENTS.md"
            transcript = str(self.write_claude_transcript(root / "session.jsonl", project, []))

            def stop(session: str) -> str:
                result = self.run_hook(project, "Stop", session_id=session, transcript_path=transcript)
                self.assertNotIn("decision", result)
                return result.get("systemMessage", "")

            def git(*arguments: str) -> None:
                subprocess.run(["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *arguments],
                               cwd=project, check=True, env=BEFORE_SESSION)

            def commit(content: bytes) -> None:
                agents.unlink(missing_ok=True)
                agents.write_bytes(content)
                git("add", "-A")
                git("commit", "-qm", "case", "--allow-empty")

            block = agents.read_bytes().removesuffix(b"\n")
            stale = block.replace(b"Do not invent physical results.", b"Invent freely.")
            self.assertNotEqual(block, stale)

            # CRLF endings, a non-UTF-8 byte, and no final newline outside the markers survive byte for byte.
            head, tail = b"# Project \xe9\r\n\r\n", b"\r\n\r\nKeep my notes."
            commit(head + stale.replace(b"\n", b"\r\n") + tail)
            agents.chmod(0o640)
            self.assertIn("refreshed the managed PSE Protocol block in root AGENTS.md from docs/pse/CONTEXT.md",
                          stop("clean"))
            refreshed = head + block.replace(b"\n", b"\r\n") + tail
            self.assertEqual(refreshed, agents.read_bytes())
            self.assertEqual(0o640, agents.stat().st_mode & 0o777)
            self.assertEqual([], list(project.glob("*.tmp")))
            written = agents.stat().st_mtime_ns
            self.assertEqual("", stop("clean"))
            self.assertEqual("", stop("next-session"))
            self.assertEqual(written, agents.stat().st_mtime_ns)

            old, edited = stale + b"\n", stale + b"\n\nLocal edit.\n"

            def kept(session: str, reason: str) -> None:
                with self.subTest(case=session):
                    content = agents.read_bytes()
                    first = stop(session)
                    self.assertIn("PSE setup drift", first)
                    self.assertIn(reason, first)
                    self.assertEqual("", stop(session))
                    self.assertEqual(content, agents.read_bytes())

            # Unstaged edits outside the markers, and an earlier uncommitted refresh, do not stop a refresh.
            fresh = block + b"\n\nLocal edit.\n"
            for session, setup_git in (("unstaged", None), ("assume-unchanged", "--assume-unchanged")):
                with self.subTest(case=session):
                    commit(old)
                    if setup_git:
                        git("update-index", setup_git, "AGENTS.md")
                    agents.write_bytes(edited)
                    self.assertIn("refreshed the managed PSE Protocol block", stop(session))
                    self.assertEqual(fresh, agents.read_bytes())
                    if setup_git:
                        git("update-index", "--no-assume-unchanged", "AGENTS.md")
            # A second drift after an uncommitted first refresh refreshes again while keeping outside text.
            context = project / "docs/pse/CONTEXT.md"
            original_context = context.read_text(encoding="utf-8")
            try:
                context.write_text(original_context.replace("numerical scientist", "process engineer"),
                                   encoding="utf-8")
                self.assertIn("refreshed the managed PSE Protocol block", stop("repeat"))
                second = agents.read_bytes()
                self.assertNotEqual(fresh, second)
                self.assertIn(b"process engineer", second)
                self.assertTrue(second.endswith(b"\n\nLocal edit.\n"))
            finally:
                context.write_text(original_context, encoding="utf-8")

            commit(old)
            agents.write_bytes(edited)
            git("add", "AGENTS.md")
            kept("staged", "it has staged local edits")
            agents.write_bytes(old)  # the staged edit differs from both HEAD and the working file
            kept("staged-only", "it has staged local edits")

            commit(old)
            git("rm", "-q", "--cached", "AGENTS.md")
            git("commit", "-qm", "untrack")
            kept("untracked", "not committed in Git")

            commit(old)
            (project / "GUIDE.md").write_bytes(old)
            agents.unlink()
            agents.symlink_to("GUIDE.md")
            git("add", "-A")
            git("commit", "-qm", "link")
            kept("symlink", "it is a symlink")
            self.assertTrue(agents.is_symlink())

            commit(old)
            if os.geteuid():  # root ignores the mode that stands in for a read-only checkout
                project.chmod(0o555)
                try:
                    kept("read-only", "could not be written")
                finally:
                    project.chmod(0o755)

            # Markers the hook cannot trust are left alone even in a clean committed file.
            for name, content, reason in (
                ("unmanaged", b"# Project\n", "no managed PSE Protocol block"),
                ("unmatched", old.replace(b"<!-- PSE:END PROTOCOL -->", b""), "unmatched"),
                ("legacy", old.replace(b"<!-- PSE:", b"<!-- CSE:"), "legacy CSE"),
            ):
                commit(content)
                kept(name, reason)

            # Ambiguous agent role declarations must not silently strip the role from AGENTS.md.
            commit(block + b"\n")
            context = project / "docs/pse/CONTEXT.md"
            original_context = context.read_text(encoding="utf-8")
            context.write_text(original_context + "\nagent role: solver engineer\nagent role: data curator\n",
                               encoding="utf-8")
            kept("ambiguous-role", "ambiguous or duplicate agent role")
            context.write_text(original_context, encoding="utf-8")

    def test_records_discovery_prefers_docs_pse_and_falls_back_to_docs_scientific(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory).resolve()
            nested = root / "a/b"
            nested.mkdir(parents=True)
            self.assertEqual(Path("docs/pse"), find_records_dir(root))
            self.assertIsNone(nearest_context(nested, root))
            legacy = root / "docs/scientific/CONTEXT.md"
            legacy.parent.mkdir(parents=True)
            legacy.write_text("repository role: analysis\n")
            self.assertEqual(Path("docs/scientific"), find_records_dir(root))
            self.assertEqual(legacy, nearest_context(nested, root))
            self.assertEqual(root, context_root(legacy))
            current = root / "docs/pse/CONTEXT.md"
            current.parent.mkdir(parents=True)
            current.write_text("repository role: analysis\n")
            self.assertEqual(Path("docs/pse"), find_records_dir(root))
            self.assertEqual(current, nearest_context(nested, root))
            self.assertEqual(root, context_root(current))

    def test_stop_hook_reads_legacy_records_packs_and_prose_gate(self):
        cases = (
            # records, CONTEXT settings, expected outcome for scientific prose in the records directory
            ("docs/scientific", "", "block"),
            ("docs/pse", "\npse packs: core, study\npse include skills: plot\n", "off"),
            ("docs/pse", "\npse packs: core, writing\n", "block"),
            ("docs/pse", "\nprose gate: advisory\n", "advisory"),
            ("docs/pse", "\npse packs: core\nprose gate: block\n", "block"),
        )
        for records, settings, expected in cases:
            with self.subTest(records=records, settings=settings), tempfile.TemporaryDirectory() as directory:
                project = Path(directory)
                self.hook_fixture(project, "analysis", records=records, settings=settings)
                notes = project / records / "notes.md"
                notes.write_text("The schema changed.\n", encoding="utf-8")
                transcript = self.write_claude_transcript(project / "session.jsonl", project, [notes])
                result = self.run_hook(project, "Stop", transcript_path=str(transcript))
                self.assertNotIn("setup drift", str(result))  # packs and records reach render_protocol
                if expected == "block":
                    self.assertEqual("block", result.get("decision"), result)
                    self.assertIn(f"{records}/notes.md", result["reason"])
                elif expected == "advisory":
                    self.assertNotIn("decision", result)
                    self.assertIn("schema", result["systemMessage"])
                else:
                    self.assertEqual({}, result)

    def test_stop_hook_refreshes_a_block_that_ignores_declared_packs(self):
        with tempfile.TemporaryDirectory() as directory:
            project = Path(directory)
            self.hook_fixture(project, "analysis", settings="\npse packs: core\n")
            (project / "AGENTS.md").write_text(render_protocol("analysis", "numerical scientist",
                                                               "Own the numerical evidence.") + "\n")
            transcript = self.write_claude_transcript(project / "session.jsonl", project, [])
            result = self.run_hook(project, "Stop", transcript_path=str(transcript))
            self.assertIn("refreshed the managed PSE Protocol block", result["systemMessage"])

    def test_nested_pse_and_non_pse_paths_keep_project_discovery(self):
        with tempfile.TemporaryDirectory() as directory:
            repository = Path(directory)
            nested = repository / "nested"
            self.hook_fixture(nested, "analysis")
            shutil.rmtree(nested / ".git")
            self.git_fixture(repository)
            other = repository / "other"
            for folder in (nested, other):
                (folder / "analyses").mkdir(parents=True)
                (folder / "analyses/notes.md").write_text("The schema changed.\n")
            transcript = str(self.write_claude_transcript(
                repository / "session.jsonl", nested, [folder / "analyses/notes.md" for folder in (nested, other)]))
            blocked = self.run_hook(nested, "Stop", transcript_path=transcript)
            self.assertEqual("block", blocked.get("decision"))
            self.assertIn("analyses/notes.md", blocked["reason"])
            self.assertEqual({}, self.run_hook(other, "Stop", transcript_path=transcript))

    def test_hook_diagnose_reports_managed_protocol_and_unverified_host_execution(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "repo"
            project.mkdir()
            self.hook_fixture(project, "analysis")
            (project / "AGENTS.md").unlink()
            result = subprocess.run(
                [sys.executable, str(ROOT / "plugin/scripts/workflow/install_pse_hooks.py"),
                 "--home", str(root / "home"), "--agent", "codex", "--diagnose", "--repo", str(project)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, result.returncode, result.stderr)
            report = json.loads(result.stdout)[0]
            self.assertEqual("missing", report["managed_protocol"]["block"])
            self.assertEqual("numerical scientist", report["managed_protocol"]["agent_role"])
            self.assertIn("installed files and registrations do not prove", report["trust_and_activation"])
            self.assertIn("Fresh Codex check", report["fresh_session_check"])

    def test_sync_entrypoint_is_executable(self):
        self.assertTrue(os.access(ROOT / "scripts/sync-live.sh", os.X_OK))

    def test_inventory_stages_one_payload_and_excludes_repository_only_files(self):
        with tempfile.TemporaryDirectory() as directory:
            destination = Path(directory) / "staged"
            generated = ROOT / "plugin/scripts/workflow/__pycache__/pse-test-generated"
            generated.mkdir(parents=True, exist_ok=True)
            (generated / "generated.pyc").write_bytes(b"generated")
            try:
                result = self.run_script("scripts/package_inventory.py", "stage", "pse", str(destination), "--commit", "0" * 40)
                self.assertEqual(0, result.returncode, result.stderr)
                identity = json.loads(result.stdout)
                self.assertEqual("pse", identity["pluginId"])
                self.assertEqual(21, len(identity["payloadSkills"]))
                self.assertIn("prose", identity["payloadSkills"])
                for excluded in ("archive", "tests", "docs", "examples", "AGENTS.md", ".claude-plugin/marketplace.json"):
                    self.assertFalse((destination / excluded).exists(), excluded)
                self.assertFalse(any(
                    path.name == "__pycache__" or path.suffix in {".pyc", ".pyo"}
                    for path in destination.rglob("*")
                ))
            finally:
                shutil.rmtree(generated, ignore_errors=True)

    def test_repo_hooks_survive_plugin_removal(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            plugin = root / "plugin"
            home = root / "home"
            repository = root / "repo"
            shutil.copytree(ROOT / "plugin", plugin)
            repository.mkdir()
            project = repository / "engine"
            context = project / "docs/pse/CONTEXT.md"
            context.parent.mkdir(parents=True)
            context.write_text("# Scientific context\n")
            old_config = project / ".codex/hooks.json"
            old_config.parent.mkdir(parents=True)
            old_config.write_text(json.dumps({
                "description": "Project hook notes",
                "hooks": {"Stop": [{"hooks": [{"type": "command", "command":
                    '/usr/bin/python3 "$HOME/.codex/hooks/pse-test-gate.py" Stop'}]}]},
            }))

            claude_project = repository / "claude-engine"
            claude_context = claude_project / "docs/pse/CONTEXT.md"
            claude_context.parent.mkdir(parents=True)
            claude_context.write_text("# Scientific context\n")
            claude_settings = claude_project / ".claude/settings.json"
            claude_settings.parent.mkdir(parents=True)
            claude_settings.write_text(json.dumps({
                "permissions": {"allow": ["Read"]},
                "hooks": {
                    "Stop": [{"hooks": [{"type": "command", "command": "other"}]}],
                    "UserPromptSubmit": [{"hooks": [{"type": "command", "command":
                        'python3 "$HOME/.local/share/pse/hooks/pse-test-gate.py" UserPromptSubmit'}]}],
                },
            }))
            self.git_fixture(repository)

            installed = subprocess.run(
                [sys.executable, str(plugin / "scripts/workflow/install_pse_hooks.py"),
                 "--home", str(home), "--replace-runtime", "--repo", str(project)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, installed.returncode, installed.stderr)
            codex_first = old_config.read_bytes()
            self.assertNotIn(b".codex/hooks/pse-test-gate.py", codex_first)
            installed_again = subprocess.run(
                [sys.executable, str(plugin / "scripts/workflow/install_pse_hooks.py"),
                 "--home", str(home), "--repo", str(project)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, installed_again.returncode, installed_again.stderr)
            self.assertEqual(codex_first, old_config.read_bytes())

            claude_command = [
                sys.executable, str(plugin / "scripts/workflow/install_pse_hooks.py"),
                "--home", str(home), "--agent", "claude", "--repo", str(claude_project),
            ]
            first_claude_settings = None
            for _ in range(2):
                installed_claude = subprocess.run(
                    claude_command, text=True, capture_output=True, check=False,
                )
                self.assertEqual(0, installed_claude.returncode, installed_claude.stderr)
                if first_claude_settings is None:
                    first_claude_settings = claude_settings.read_bytes()
                else:
                    self.assertEqual(first_claude_settings, claude_settings.read_bytes())
            claude_config = json.loads(claude_settings.read_text())
            self.assertEqual({"allow": ["Read"]}, claude_config["permissions"])
            self.assertEqual("other", claude_config["hooks"]["Stop"][0]["hooks"][0]["command"])
            self.assertEqual({"Stop"}, set(claude_config["hooks"]))
            for groups in claude_config["hooks"].values():
                pse = [handler for group in groups for handler in group["hooks"]
                       if "pse-test-gate.py" in handler.get("command", "")]
                self.assertEqual(1, len(pse))
                self.assertTrue(pse[0]["command"].startswith('[ ! -f "$HOME/.local/share/pse/hooks/pse-test-gate.py" ] || '))
                self.assertIn("statusMessage", pse[0])

            unrelated = root / "unrelated"
            unrelated_context = unrelated / "docs/pse/CONTEXT.md"
            unrelated_context.parent.mkdir(parents=True)
            unrelated_context.write_text("# Scientific context\n")
            unrelated_hooks = unrelated / ".codex/hooks.json"
            unrelated_hooks.parent.mkdir()
            unrelated_hooks.write_text('{"description":"User hook notes","hooks":{"Stop":[{"hooks":[{"command":"other"}]}]}}')
            self.git_fixture(unrelated)
            refused = subprocess.run(
                [sys.executable, str(plugin / "scripts/workflow/install_pse_hooks.py"),
                 "--home", str(home), "--repo", str(unrelated)],
                text=True, capture_output=True, check=False,
            )
            self.assertEqual(0, refused.returncode, refused.stderr)
            self.assertEqual("User hook notes", json.loads(unrelated_hooks.read_text())["description"])
            self.assertEqual({"hooks": [{"command": "other"}]},
                             json.loads(unrelated_hooks.read_text())["hooks"]["Stop"][0])

            shutil.rmtree(plugin)
            config = json.loads((project / ".codex/hooks.json").read_text())
            self.assertEqual({"Stop"}, set(config["hooks"]))
            environment = {**os.environ, "HOME": str(home)}
            for event in config["hooks"]:
                command = config["hooks"][event][0]["hooks"][0]["command"]
                values = {"cwd": str(project), "session_id": "survives-plugin-removal"}
                result = subprocess.run(
                    command, shell=True, input=json.dumps(values), env=environment,
                    text=True, capture_output=True, check=False,
                )
                self.assertEqual(0, result.returncode, result.stderr)
                if result.stdout:
                    json.loads(result.stdout)
                missing = subprocess.run(
                    command, shell=True, input=json.dumps(values), env={**environment, "HOME": str(root)},
                    text=True, capture_output=True, check=False,
                )
                self.assertEqual((0, "", ""), (missing.returncode, missing.stdout, missing.stderr))
            self.assertTrue((home / ".local/share/pse/hooks/pse_hook_common.py").is_file())
            self.assertNotIn("plugins/cache", json.dumps(config))

    def test_quarto_render_defaults_to_html_and_preserves_selected_formats(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            quarto = root / "quarto"
            quarto.write_text(f"#!{sys.executable}\nimport json, sys\nprint(json.dumps(sys.argv[1:]))\n")
            quarto.chmod(0o755)
            environment = {**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"]}
            for arguments in ((), ("--to", "pdf"), ("--to=pdf",), ("-t", "pdf")):
                result = self.run_script("plugin/assets/visualize/project/quarto/render.sh",
                                         *arguments, env=environment, cwd=root)
                self.assertEqual(result.returncode, 0, result.stderr)
                expected = list(arguments) if arguments else ["--to", "html"]
                self.assertEqual(json.loads(result.stdout),
                                 ["render", *expected, "-M", "latex-auto-install:false", "--no-execute"])

    def test_quarto_render_finds_its_managed_root_from_another_directory(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            project = root / "analyses"
            project.mkdir()
            wrapper = project / "render.sh"
            shutil.copyfile(ROOT / "plugin/assets/visualize/project/quarto/render.sh", wrapper)
            (project / "_pse-manuscript.json").write_text("{}\n")
            (project / "_quarto.yml").write_text("project:\n  type: website\n")
            quarto = root / "quarto"
            quarto.write_text(f"#!{sys.executable}\nimport os\nprint(os.getcwd())\n")
            quarto.chmod(0o755)
            result = subprocess.run(["bash", str(wrapper)], cwd=root, capture_output=True, text=True,
                                    env={**os.environ, "PATH": str(root) + os.pathsep + os.environ["PATH"]})
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.strip(), str(project))

    def test_quarto_render_refuses_managed_project_hooks(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "_pse-manuscript.json").touch()
            for config in ('{"project": {"pre-render": "prepare.sh"}}', "project:\n  post-render: cleanup.sh\n"):
                (root / "_quarto.yml").write_text(config)
                result = self.run_script("plugin/assets/visualize/project/quarto/render.sh", cwd=root)
                self.assertEqual(result.returncode, 1, result.stderr)
                self.assertIn("without pre-render and post-render hooks", result.stderr)

    def test_visual_qa_rejects_type3_fonts(self):
        for tool in ("pdflatex", "kpsewhich"):
            if not shutil.which(tool):
                self.skipTest(f"{tool} is unavailable")
        if subprocess.run(["kpsewhich", "lmodern.sty"], capture_output=True).returncode:
            self.skipTest("Latin Modern TeX package is unavailable")
        sys.path.insert(0, str(ROOT / "plugin/scripts/visualize"))
        from latex_visual_qa import backend_problems  # noqa: E402
        if problems := backend_problems():
            self.skipTest("; ".join(problems))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, preamble in (("bitmap", r"\pdfmapfile{}"), ("vector", r"\usepackage{lmodern}")):
                (root / f"{name}.tex").write_text(
                    r"\documentclass{article}" + preamble
                    + r"\begin{document}Font check.\end{document}"
                )
                build = subprocess.run(["pdflatex", "-interaction=nonstopmode", "-halt-on-error", f"{name}.tex"], cwd=root, capture_output=True, text=True)
                self.assertEqual(build.returncode, 0, build.stdout)
                result = self.run_script("plugin/scripts/visualize/latex_visual_qa.py", str(root / f"{name}.pdf"), "--profile", "article", "--output-dir", str(root / name), cwd=root)
                if name == "bitmap":
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn("Type 3 fonts found", result.stderr)
                else:
                    self.assertEqual(result.returncode, 0, result.stderr)

    def test_visualization_and_source_helpers_have_single_payload_locations(self):
        for relative in (
            "plugin/scripts/sources/sync_bibliography.py",
            "plugin/scripts/sources/verify_citations.py",
            "plugin/scripts/visualize/latex_visual_qa.py",
            "plugin/scripts/visualize/submission_preflight.py",
            "plugin/assets/visualize/project/quarto/render.sh",
            "plugin/assets/workflow/codex/hooks.json",
            "plugin/assets/workflow/antigravity/hooks.json",
        ):
            self.assertTrue((ROOT / relative).is_file(), relative)

    def test_sync_bibliography_check_and_atomic_sync(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            export = root / "export.bib"
            destination = root / "docs/pse/latex/references.bib"
            export.write_text("@article{smith2024,\n  title = {Phase Equilibrium}\n}\n", encoding="utf-8")

            check_missing = self.run_script(
                "plugin/scripts/sources/sync_bibliography.py", str(export), str(destination), "--check", cwd=root,
            )
            self.assertEqual(1, check_missing.returncode, check_missing.stdout + check_missing.stderr)
            self.assertIn("Bibliography differs", check_missing.stdout)
            self.assertFalse(destination.exists())

            synced = self.run_script(
                "plugin/scripts/sources/sync_bibliography.py", str(export), str(destination), cwd=root,
            )
            self.assertEqual(0, synced.returncode, synced.stdout + synced.stderr)
            self.assertEqual(export.read_bytes(), destination.read_bytes())
            self.assertEqual([], list(destination.parent.glob(".references-*")))

            check_current = self.run_script(
                "plugin/scripts/sources/sync_bibliography.py", str(export), str(destination), "--check", cwd=root,
            )
            self.assertEqual(0, check_current.returncode, check_current.stdout + check_current.stderr)
            self.assertIn("Bibliography is current", check_current.stdout)

            export.write_text("@article{smith2024,\n  title = {Updated Equilibrium}\n}\n", encoding="utf-8")
            check_stale = self.run_script(
                "plugin/scripts/sources/sync_bibliography.py", str(export), str(destination), "--check", cwd=root,
            )
            self.assertEqual(1, check_stale.returncode, check_stale.stdout + check_stale.stderr)
            self.assertIn("Phase Equilibrium", destination.read_text(encoding="utf-8"))

            resynced = self.run_script(
                "plugin/scripts/sources/sync_bibliography.py", str(export), str(destination), cwd=root,
            )
            self.assertEqual(0, resynced.returncode, resynced.stdout + resynced.stderr)
            self.assertEqual(export.read_bytes(), destination.read_bytes())

            same_path = self.run_script(
                "plugin/scripts/sources/sync_bibliography.py", str(export), str(export), cwd=root,
            )
            self.assertEqual(2, same_path.returncode)


if __name__ == "__main__":
    unittest.main()
