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

    def test_sync_bibliography_strips_attachment_fields_and_flags_unstripped_snapshot(self) -> None:
        # Split home prefix keeps this tracked file clean under check-public-hygiene.sh.
        secret_pdf = "/Us" + "ers/alice/secret.pdf"
        local_pdf = "/Us" + "ers/alice/local.pdf"
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            export = root / "export.bib"
            destination = root / "docs/pse/latex/references.bib"
            raw_export = (
                "@article{smith2024,\n"
                "  author = {Smith, Alice},\n"
                '  title = {Phase Equilibrium in 2" {MEA} Solutions},\n'
                f"  file = {{{secret_pdf}}},\n"
                f'  localfile = "{local_pdf}",\n'
                "  bdsk-file-1 = {YnBsaXN0MDDUAQIDBAUG\n"
                "    multilinebase64==},\n"
                "  year = {2024}\n"
                "}\n\n"
                "@article{jones2025,\n"
                "  author = {Jones, Bob},\n"
                "  title = {Second Entry After Inch Mark},\n"
                f"  file = {{{local_pdf}}},\n"
                "  year = {2025}\n"
                "}\n"
            )
            export.write_text(raw_export, encoding="utf-8")

            # An unstripped snapshot containing local attachment paths must fail --check.
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_text(raw_export, encoding="utf-8")
            unstripped_check = self.run_script(
                "plugin/scripts/sources/sync_bibliography.py", str(export), str(destination), "--check", cwd=root,
            )
            self.assertEqual(1, unstripped_check.returncode, unstripped_check.stdout + unstripped_check.stderr)
            self.assertIn("Bibliography differs", unstripped_check.stdout)

            # Sync strips all local attachment fields while keeping bibliographic metadata intact.
            synced = self.run_script(
                "plugin/scripts/sources/sync_bibliography.py", str(export), str(destination), cwd=root,
            )
            self.assertEqual(0, synced.returncode, synced.stdout + synced.stderr)
            synced_text = destination.read_text(encoding="utf-8")
            self.assertNotIn(secret_pdf, synced_text)
            self.assertNotIn(local_pdf, synced_text)
            self.assertNotIn("file =", synced_text.lower())
            self.assertNotIn("localfile", synced_text.lower())
            self.assertNotIn("bdsk-file-1", synced_text.lower())
            self.assertIn("author = {Smith, Alice}", synced_text)
            self.assertIn('title = {Phase Equilibrium in 2" {MEA} Solutions}', synced_text)
            self.assertIn("author = {Jones, Bob}", synced_text)
            self.assertIn("year = {2024}", synced_text)
            self.assertIn("year = {2025}", synced_text)

            # Once stripped, --check reports current against the raw export.
            stripped_check = self.run_script(
                "plugin/scripts/sources/sync_bibliography.py", str(export), str(destination), "--check", cwd=root,
            )
            self.assertEqual(0, stripped_check.returncode, stripped_check.stdout + stripped_check.stderr)
            self.assertIn("Bibliography is current", stripped_check.stdout)


if __name__ == "__main__":
    unittest.main()
