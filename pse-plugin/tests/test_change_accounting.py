"""Change accounting must count exactly the branch's own work, by category, from the merge base."""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "plugin/scripts/workflow/change_accounting.py"
sys.path.insert(0, str(SCRIPT.parent))

from change_accounting import classify  # noqa: E402


GIT_ENV = {**os.environ, "GIT_AUTHOR_NAME": "Test", "GIT_AUTHOR_EMAIL": "test@example.org",
           "GIT_COMMITTER_NAME": "Test", "GIT_COMMITTER_EMAIL": "test@example.org",
           "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


class ChangeAccountingTest(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.repo = Path(self.temporary.name) / "repo"
        self.repo.mkdir()
        self.git("init", "-q", "-b", "main")
        self.write("src/model.py", "a = 1\nb = 2\nc = 3\n")
        self.write("README.md", "# Model\n")
        self.write("dist/bundle.js", "old\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "base")

    def tearDown(self):
        self.temporary.cleanup()

    def git(self, *arguments: str) -> str:
        return subprocess.run(["git", "-C", str(self.repo), *arguments], env=GIT_ENV,
                              check=True, capture_output=True, text=True).stdout.strip()

    def write(self, relative: str, content: str | bytes) -> None:
        path = self.repo / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content, encoding="utf-8")

    def run_cli(self, *arguments: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, str(SCRIPT), "--repo", str(self.repo), *arguments],
                              env=GIT_ENV, capture_output=True, text=True, check=False)

    def test_classify_applies_generated_then_tests_then_documents_then_code(self):
        expected = {
            "dist/test_bundle.py": "generated",
            "pkg/Generated/table.md": "generated",
            "tests/README.md": "tests",
            "pkg/test_model.py": "tests",
            "pkg/model_test.go": "tests",
            "docs/methods.tex": "documents",
            "README": "documents",
            "src/kernel.F90": "executable",
            "data/measurements.csv": "other",
        }
        self.assertEqual(expected, {path: classify(path) for path in expected})

    def test_branch_work_is_counted_from_the_merge_base_across_commit_index_tree_and_untracked(self):
        base = self.git("rev-parse", "HEAD")
        self.git("checkout", "-qb", "feature")
        self.write("src/model.py", "a = 1\nb = 20\nc = 3\nd = 4\n")  # +2 -1
        self.write("tests/test_model.py", "def test():\n    pass\n")  # +2
        self.git("add", "-A")
        self.git("commit", "-qm", "feature")
        # Work that lands on main after branching is not the branch's change.
        self.git("checkout", "-q", "main")
        self.write("src/other.py", "x = 1\n" * 50)
        self.git("add", "-A")
        self.git("commit", "-qm", "main moves on")
        self.git("checkout", "-q", "feature")
        self.write("README.md", "# Model\n\nUsage.\n")  # staged +2
        self.git("add", "README.md")
        self.write("dist/bundle.js", "new\n")  # unstaged +1 -1
        self.write("notes/plan.txt", "one\ntwo")  # untracked, no final newline: 2 lines
        self.write("figure.png", b"\x89PNG\0\0data")  # untracked binary

        result = self.run_cli("--base", "main", "--json")
        self.assertEqual(0, result.returncode, result.stderr)
        report = json.loads(result.stdout)
        self.assertEqual(base, report["merge_base"])
        files = {record["path"]: record for record in report["files"]}
        self.assertEqual({"src/model.py", "tests/test_model.py", "README.md", "dist/bundle.js",
                          "notes/plan.txt", "figure.png"}, set(files))
        self.assertEqual((2, 1, False), tuple(files["src/model.py"][key] for key in ("additions", "removals", "untracked")))
        self.assertEqual((2, 0, True), tuple(files["notes/plan.txt"][key] for key in ("additions", "removals", "untracked")))
        self.assertTrue(files["figure.png"]["binary"])
        self.assertIsNone(files["figure.png"]["additions"])
        self.assertEqual(
            {"executable": (1, 2, 1, 0), "tests": (1, 2, 0, 0), "documents": (2, 4, 0, 0),
             "generated": (1, 1, 1, 0), "other": (1, 0, 0, 1)},
            {name: (values["files"], values["additions"], values["removals"], values["binary_files"])
             for name, values in report["categories"].items()},
        )
        self.assertEqual({"files": 6, "additions": 9, "removals": 2, "binary_files": 1}, report["totals"])

        text = self.run_cli("--base", "main").stdout
        self.assertIn("  executable: 1 files, +2 -1, 0 binary", text)
        self.assertIn("  other: binary untracked figure.png", text)
        self.assertIn("  documents: +2 -0 untracked notes/plan.txt", text)

    def test_default_base_is_detected_and_bad_inputs_exit_with_a_message(self):
        self.git("checkout", "-qb", "feature")
        self.write("src/model.py", "a = 1\n")
        report = json.loads(self.run_cli("--json").stdout)
        self.assertEqual("main", report["requested_base"])
        self.assertEqual({"files": 1, "additions": 0, "removals": 2, "binary_files": 0}, report["totals"])

        missing = self.run_cli("--base", "no-such-branch")
        self.assertEqual(2, missing.returncode)
        self.assertIn("cannot resolve merge base for no-such-branch", missing.stderr)

        self.git("branch", "-m", "main", "trunk")
        undetected = self.run_cli()
        self.assertEqual(2, undetected.returncode)
        self.assertIn("provide --base REF", undetected.stderr)

        outside = subprocess.run([sys.executable, str(SCRIPT), "--repo", self.temporary.name],
                                 env=GIT_ENV, capture_output=True, text=True, check=False)
        self.assertEqual(2, outside.returncode)
        self.assertIn("not a Git repository", outside.stderr)


if __name__ == "__main__":
    unittest.main()
