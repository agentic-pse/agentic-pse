from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = ROOT / "plugin/scripts/sources/check_readiness.py"


def _load_readiness():
    spec = importlib.util.spec_from_file_location("pse_sources_readiness", SCRIPT_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


check_readiness = _load_readiness()


class SourcesReadinessTests(unittest.TestCase):
    def _mock_doctor_payload(self, *, mathpix_ready: bool = False) -> dict:
        mathpix = {"ready": True} if mathpix_ready else {"ready": False, "reason": "explicit library consent is not granted"}
        return {
            "ok": mathpix_ready,
            "identity": {"package": {"name": "pse-zotero"}},
            "readiness": {
                "zotero_local_api": {"ready": False},
                "retained_corpus": {"ready": True},
                "mathpix": mathpix,
            },
        }

    def test_citations_stay_ready_without_zotero_or_opencv(self) -> None:
        with (
            patch.object(check_readiness.shutil, "which", return_value=None),
            patch.object(check_readiness, "python_module_available", return_value=False),
            patch("sys.stdout", new_callable=io.StringIO) as stdout,
        ):
            self.assertEqual(0, check_readiness.main(["--json"]))
        sections = {item["name"]: item for item in json.loads(stdout.getvalue())["sections"]}
        self.assertEqual("ready", sections["Citations & bibliography snapshots"]["status"])
        self.assertEqual("unavailable", sections["Zotero & Mathpix"]["status"])
        self.assertEqual("unavailable", sections["Figure digitization"]["status"])
        self.assertIn("pse-zotero is not on PATH", "\n".join(sections["Zotero & Mathpix"]["details"]))

    def test_reports_zotero_mathpix_and_opencv_states(self) -> None:
        doctor = self._mock_doctor_payload(mathpix_ready=False)
        mods = {"cv2": True, "numpy": True}
        with (
            patch.object(check_readiness.shutil, "which", side_effect=lambda name: "/usr/local/bin/pse-zotero" if name == "pse-zotero" else None),
            patch.object(check_readiness, "python_module_available", side_effect=lambda name: mods.get(name, False)),
            patch.object(
                check_readiness.subprocess,
                "run",
                return_value=check_readiness.subprocess.CompletedProcess(
                    ["pse-zotero", "doctor", "--json"], 1, stdout=json.dumps(doctor), stderr=""
                ),
            ),
        ):
            output = check_readiness.report()

        self.assertIn("Citations & bibliography snapshots — ready", output)
        self.assertIn("pse-sources:cite", output)
        self.assertIn("Zotero & Mathpix — partial", output)
        self.assertIn("Retained corpus: ready", output)
        self.assertIn("Mathpix: not ready (explicit library consent is not granted)", output)
        self.assertIn("Figure digitization — ready", output)
        self.assertIn("cv2 / OpenCV (pse-sources:digitize): present", output)


if __name__ == "__main__":
    unittest.main()
