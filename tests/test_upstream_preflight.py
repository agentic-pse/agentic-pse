"""Upstream preflight must find a branch's real PR blockers from the target repository's own gates."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "plugin/scripts/workflow/upstream_preflight.py"
GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.org",
           "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.org",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}

HEADER = "# Example Platform was produced under a public research program.\n# See LICENSE.md.\n"
CONFTEST = '''import pytest

MARKERS = {"unit": "quick", "component": "solver", "integration": "long", "solver": "needs a solver"}
REQUIRED_MARKERS = {"unit", "component", "integration", "performance"}
'''
TEMPLATE = """## Summary


## Large Language Model - Use Disclosure
<!-- Contributors must disclose whether and how LLM tools were used -->

- [ ] **LLM tools were NOT used during the preparation of this PR**

or

- [ ] **LLM tools contributed to the development of this PR**

## Legal Acknowledgement
"""


class UpstreamPreflightTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.repo = Path(self.temporary.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("conftest.py", CONFTEST)
        self.write(".addheader.yml", "# addheader -c .addheader.yml\nroot: pkg\ntext: header_text.txt\npatterns:\n  - \"*.py\"\n")
        self.write("header_text.txt", "\nExample Platform was produced under a public research program.\nSee LICENSE.md.\n")
        self.write(".github/PULL_REQUEST_TEMPLATE.md", TEMPLATE)
        self.write(".github/workflows/checks.yml",
                   "jobs:\n  lint:\n    steps:\n      - run: |\n          black --check .\n"
                   "      - uses: crate-ci/typos@v1\n      - run: pytest --pyargs pkg -m \"not integration\"\n")
        self.write("pkg/model.py", HEADER + "x = 1\n")
        self.write("pkg/tests/test_model.py",
                   HEADER + "import pytest\n\n\ndef test_legacy_unmarked():\n    pass\n\n\n"
                   "@pytest.mark.unit\ndef test_marked():\n    pass\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")
        self.git("checkout", "-qb", "feature")

    def tearDown(self):
        self.temporary.cleanup()

    def git(self, *arguments: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), *arguments], env=GIT_ENV,
                              check=True, capture_output=True, text=True).stdout.strip()

    def write(self, relative: str, content: str) -> None:
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")

    def preflight(self, *arguments: str) -> tuple[int, dict]:
        result = subprocess.run([sys.executable, str(SCRIPT), "--repo", str(self.repo), "--base", "main",
                                 "--json", *arguments], env=GIT_ENV, capture_output=True, text=True, check=False)
        self.assertIn(result.returncode, (0, 1), result.stderr)
        return result.returncode, json.loads(result.stdout)

    @staticmethod
    def summary(report: dict) -> set[tuple[str, str, str]]:
        return {(item["level"], item["check"], item["path"]) for item in report["findings"]}

    def test_dirty_branch_reports_each_blocker_and_fails(self):
        self.write("AGENTS.md", "# local agent notes\n")
        self.write("docs/pse/CONTEXT.md", "local records\n")
        self.write("pkg/unit_new.py", "y = 2\n")
        self.write("pkg/tests/test_new.py",
                   HEADER + "import pytest\n\n\ndef test_unmarked():\n    pass\n\n\n"
                   "@pytest.mark.unit\n@pytest.mark.component\ndef test_two_tiers():\n    pass\n\n\n"
                   "class TestBlock:\n    pytestmark = pytest.mark.integration\n\n    def test_inherits(self):\n        pass\n")
        # A new unmarked test in an existing file is flagged; the untouched legacy test is not.
        self.write("pkg/tests/test_model.py",
                   (self.repo / "pkg/tests/test_model.py").read_text() + "\n\ndef test_added_later():\n    pass\n")

        code, report = self.preflight()

        self.assertEqual(1, code)
        self.assertEqual({
            ("error", "agent-files", "AGENTS.md"),
            ("error", "agent-files", "docs/pse/CONTEXT.md"),
            ("error", "pytest-markers", "pkg/tests/test_new.py:6"),
            ("error", "pytest-markers", "pkg/tests/test_new.py:10"),
            ("error", "pytest-markers", "pkg/tests/test_model.py:15"),
            ("error", "license-header", "pkg/unit_new.py"),
            ("advisory", "pr-disclosure", ".github/PULL_REQUEST_TEMPLATE.md"),
        }, self.summary(report))
        messages = {item["path"]: item["message"] for item in report["findings"]}
        self.assertIn("test_unmarked has no marker", messages["pkg/tests/test_new.py:6"])
        self.assertIn("conflicting (component, unit)", messages["pkg/tests/test_new.py:10"])
        disclosure = next(item for item in report["findings"] if item["check"] == "pr-disclosure")
        self.assertEqual(["LLM tools were NOT used during the preparation of this PR",
                          "LLM tools contributed to the development of this PR"], disclosure["options"])
        markers = report["gates"]["pytest_markers"]
        self.assertTrue(markers["enforced"])
        self.assertEqual(["component", "integration", "performance", "unit"], markers["exclusive"])
        self.assertEqual(["black --check .", "typos", 'pytest --pyargs pkg -m "not integration"'], report["commands"])

    def test_clean_branch_passes_and_disclosure_blocks_only_when_required(self):
        self.write("pkg/unit_new.py", HEADER + "y = 2\n")
        self.write("pkg/tests/test_new.py", HEADER + "import pytest\n\npytestmark = pytest.mark.component\n\n\n"
                   "def test_solves():\n    pass\n")

        code, report = self.preflight()
        self.assertEqual(0, code, report["findings"])
        self.assertEqual({("advisory", "pr-disclosure", ".github/PULL_REQUEST_TEMPLATE.md")}, self.summary(report))

        self.assertEqual(1, self.preflight("--require-pr-notes")[0])
        body = Path(self.temporary.name) / "body.md"
        body.write_text(TEMPLATE.replace("- [ ] **LLM tools contributed", "- [x] **LLM tools contributed"), encoding="utf-8")
        self.assertEqual(0, self.preflight("--require-pr-notes", "--pr-body", str(body))[0])
        body.write_text(TEMPLATE, encoding="utf-8")
        self.assertEqual(1, self.preflight("--pr-body", str(body))[0])

    def test_agent_files_the_base_already_tracks_are_not_flagged(self):
        self.git("checkout", "-q", "main")
        self.write("AGENTS.md", "# upstream contributor guide for agents\n")
        self.write(".claude/settings.json", "{}\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "upstream adopts agent files")
        self.git("checkout", "-q", "feature")
        self.git("merge", "-q", "main")
        self.write("AGENTS.md", "# upstream contributor guide for agents\nMore guidance.\n")
        self.write("pkg/AGENTS.md", "# nested package guide\n")
        self.write("docs/pse/AGENTS.md", "# local PSE folder file must still block\n")
        self.write(".claude/commands/review.md", "upstream command\n")
        self.write("CLAUDE.md", "# my local notes\n")
        self.write(".github/copilot-instructions.md", "# local copilot pointer\n")

        code, report = self.preflight()

        self.assertEqual(1, code)
        self.assertEqual({
            ("advisory", "agent-files", "pkg/AGENTS.md"),
            ("error", "agent-files", "docs/pse/AGENTS.md"),
            ("error", "agent-files", "CLAUDE.md"),
            ("error", "agent-files", ".github/copilot-instructions.md"),
        }, {f for f in self.summary(report) if f[1] == "agent-files"})

    def test_tracked_nested_agent_file_does_not_exempt_new_root_agent_file(self):
        self.git("checkout", "-q", "main")
        self.write("tools/AGENTS.md", "# nested upstream guide\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "nested upstream agent guide")
        self.git("checkout", "-q", "feature")
        self.git("merge", "-q", "main")
        self.write("AGENTS.md", "# local root guide\n")

        code, report = self.preflight()

        self.assertEqual(1, code)
        self.assertEqual({("error", "agent-files", "AGENTS.md")},
                         {f for f in self.summary(report) if f[1] == "agent-files"})

    def test_staged_mode_reads_pr_template_from_index_even_if_deleted_on_disk(self):
        (self.repo / ".github/PULL_REQUEST_TEMPLATE.md").unlink()
        code, report = self.preflight("--staged", "--require-pr-notes")
        self.assertEqual(1, code)
        self.assertIn(("error", "pr-disclosure", ".github/PULL_REQUEST_TEMPLATE.md"), self.summary(report))

    def test_pr_template_directory_and_plural_llm_heading_are_detected(self):
        (self.repo / ".github/PULL_REQUEST_TEMPLATE.md").unlink()
        self.write(
            ".github/PULL_REQUEST_TEMPLATE/feature.md",
            "## Summary\n\n## Use of LLMs\n\n- [ ] No LLMs used\n- [ ] Assisted with LLMs\n",
        )
        self.git("add", "-A")
        self.git("commit", "-qm", "template folder")

        code, report = self.preflight()

        self.assertEqual(0, code)
        self.assertIn(("advisory", "pr-disclosure", ".github/PULL_REQUEST_TEMPLATE/feature.md"), self.summary(report))

    def test_staged_mode_checks_only_the_index(self):
        self.write("AGENTS.md", "# local\n")
        self.write("GEMINI.md", "# local\n")
        self.git("add", "GEMINI.md")
        code, report = self.preflight("--staged")
        self.assertEqual(1, code)
        self.assertEqual({("error", "agent-files", "GEMINI.md")},
                         {f for f in self.summary(report) if f[1] == "agent-files"})

    def test_registered_but_unenforced_markers_only_advise(self):
        self.write("conftest.py", "import pytest\n")
        self.write("pytest.ini", "[pytest]\nmarkers =\n    unit: quick\n    component: solver\n    integration: long\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "registered markers only")
        self.write("pkg/tests/test_new.py", HEADER + "def test_unmarked():\n    pass\n")

        code, report = self.preflight()

        self.assertEqual(0, code)
        self.assertFalse(report["gates"]["pytest_markers"]["enforced"])
        self.assertIn(("advisory", "pytest-markers", "pkg/tests/test_new.py:3"), self.summary(report))


if __name__ == "__main__":
    unittest.main()
