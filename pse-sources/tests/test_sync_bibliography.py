from __future__ import annotations

import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]


class SyncBibliographyTests(unittest.TestCase):
    def run_script(self, relative_path: str, *args: str, cwd: Path | None = None) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(ROOT / relative_path), *args],
            cwd=cwd or ROOT,
            text=True,
            capture_output=True,
            check=False,
        )

    def test_sync_entrypoint_is_executable(self) -> None:
        self.assertTrue(os.access(ROOT / "scripts/sync-live.sh", os.X_OK))

    def test_sync_bibliography_check_and_atomic_sync(self) -> None:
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
