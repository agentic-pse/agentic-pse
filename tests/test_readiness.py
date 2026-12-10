from __future__ import annotations

import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from plugin.scripts.workflow import check_readiness


class ReadinessTests(unittest.TestCase):
    def test_core_readiness_reports_core_categories_and_companion_note(self) -> None:
        commands = {"git": "/usr/bin/git", "snakemake": None}
        with patch.object(check_readiness.shutil, "which", side_effect=commands.get):
            output = check_readiness.report()

        self.assertIn("Core — ready", output)
        self.assertIn("pse:setup", output)
        self.assertIn("pse:data", output)
        self.assertIn("Workflow automation (optional) — unavailable", output)
        self.assertIn("Snakemake: missing; optional workflow automation", output)
        self.assertIn(check_readiness.COMPANION_NOTE, output)
        self.assertNotIn("Documents (Plain LaTeX)", output)
        self.assertNotIn("Visuals & QA", output)

    def test_snakemake_presence_marks_workflow_automation_ready(self) -> None:
        commands = {"git": "/usr/bin/git", "snakemake": "/usr/local/bin/snakemake"}
        with patch.object(check_readiness.shutil, "which", side_effect=commands.get):
            output = check_readiness.report()
        self.assertIn("Workflow automation (optional) — ready", output)

    def test_windows_reports_hooks_unavailable_and_exits_zero(self) -> None:
        with (
            patch.object(check_readiness.sys, "platform", "win32"),
            patch.object(check_readiness.shutil, "which", return_value=None),
            patch("sys.stdout", new_callable=io.StringIO) as stdout,
        ):
            self.assertEqual(0, check_readiness.main(["--json"]))
        payload = json.loads(stdout.getvalue())
        self.assertEqual(check_readiness.COMPANION_NOTE, payload["note"])
        sections = {item["name"]: item for item in payload["sections"]}
        self.assertEqual("unavailable", sections["Stop hooks (optional)"]["status"])
        self.assertEqual(
            ["POSIX-only; core skills work natively on Windows without hooks"],
            sections["Stop hooks (optional)"]["details"],
        )


if __name__ == "__main__":
    unittest.main()
