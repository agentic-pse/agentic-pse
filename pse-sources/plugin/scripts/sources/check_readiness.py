#!/usr/bin/env python3
"""Report local PSE Sources tool readiness without installing tools or using paid APIs."""

from __future__ import annotations

import argparse
import importlib.util
import json
import shutil
import subprocess
import sys


def doctor_status(executable: str | None) -> tuple[dict | None, str]:
    if executable is None:
        return None, "pse-zotero is not on PATH"
    try:
        result = subprocess.run(
            [executable, "doctor", "--json"],
            capture_output=True,
            text=True,
            errors="replace",
            timeout=30,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return None, f"pse-zotero doctor failed: {exc}"
    try:
        payload = json.loads(result.stdout)
    except json.JSONDecodeError:
        detail = result.stderr.strip() or "doctor did not return JSON"
        return None, f"pse-zotero doctor failed: {detail}"
    if not isinstance(payload, dict) or not isinstance(payload.get("readiness"), dict):
        return None, "pse-zotero doctor returned no readiness report"
    return payload, ""


def readiness_line(readiness: dict | None, key: str) -> str:
    entry = readiness.get(key) if readiness else None
    if not isinstance(entry, dict):
        return "not reported"
    return "ready" if entry.get("ready") is True else "not ready"


def tier_state(values: list[bool]) -> str:
    if all(values):
        return "ready"
    return "partial" if any(values) else "unavailable"


def python_module_available(module_name: str) -> bool:
    return importlib.util.find_spec(module_name) is not None


def sections() -> list[dict]:
    python_ready = sys.version_info >= (3, 11)
    python_version = ".".join(map(str, sys.version_info[:3]))

    cv2_ready = python_module_available("cv2")
    numpy_ready = python_module_available("numpy")
    digitize_ready = cv2_ready and numpy_ready

    zotero_bin = shutil.which("pse-zotero") or shutil.which("zotero-companion")
    zotero, doctor_error = doctor_status(zotero_bin)
    readiness = zotero.get("readiness") if zotero else None
    zotero_identified = bool(zotero and zotero.get("identity", {}).get("package", {}).get("name") == "pse-zotero")
    zotero_ready = bool(
        zotero_identified
        and any(readiness_line(readiness, key) == "ready"
                for key in ("zotero_local_api", "retained_corpus"))
    )
    mathpix_entry = readiness.get("mathpix", {}) if isinstance(readiness, dict) else {}
    mathpix_ready = bool(zotero_identified and isinstance(mathpix_entry, dict) and mathpix_entry.get("ready") is True)
    zotero_state = tier_state([zotero_ready, mathpix_ready])

    if zotero is None:
        zotero_details = [f"Zotero companion: unavailable ({doctor_error})"]
    else:
        zotero_details = [
            "Zotero companion: installed; read-only doctor completed" if zotero_identified
            else "Zotero companion: doctor response did not identify pse-zotero",
            *(f"{label}: {readiness_line(readiness, key)}"
              for key, label in (("zotero_local_api", "Zotero local API"), ("retained_corpus", "Retained corpus"))),
        ]
    if zotero is None:
        zotero_details.append("Mathpix: not checked; pse-sources:zotero")
    else:
        if isinstance(mathpix_entry, dict) and mathpix_entry.get("ready") is True:
            mathpix_state = "ready (local mpx command and recorded consent)"
        elif isinstance(mathpix_entry, dict) and isinstance(mathpix_entry.get("reason"), str):
            mathpix_state = f"not ready ({mathpix_entry['reason']})"
        else:
            mathpix_state = "not reported"
        zotero_details.append(f"Mathpix: {mathpix_state}; used by pse-sources:zotero (no conversion is run by this check)")
    zotero_details.append("Skills: pse-sources:zotero")

    groups = [
        ("Citations & bibliography snapshots", "ready" if python_ready else "incomplete", [
            f"Python: {python_version} ({'supported' if python_ready else 'Python 3.11 or newer required'})",
            "Standalone citation verifier: scripts/sources/verify_citations.py (zero-dependency stdlib)",
            "Snapshot synchronizer: scripts/sources/sync_bibliography.py (zero-dependency stdlib)",
            "Skills: pse-sources:cite",
        ]),
        ("Zotero & Mathpix", zotero_state, zotero_details),
        ("Figure digitization", "ready" if digitize_ready else "unavailable", [
            f"cv2 / OpenCV (pse-sources:digitize): {'present' if cv2_ready else 'missing'}",
            f"numpy (pse-sources:digitize): {'present' if numpy_ready else 'missing'}",
            "Skills: pse-sources:digitize",
        ]),
    ]
    return [{"name": name, "status": status, "details": details} for name, status, details in groups]


def report() -> str:
    lines = ["PSE Sources readiness (read-only)"]
    for section in sections():
        lines.append(f"{section['name']} — {section['status']}")
        lines.extend(f"  {detail}" for detail in section["details"])
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the same report as JSON")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(json.dumps({"platform": sys.platform, "sections": sections()}, indent=2) if args.json else report())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
