#!/usr/bin/env python3
"""Report local PSE core tool readiness without installing tools or using paid APIs."""

from __future__ import annotations

import argparse
import json
import shutil
import sys


COMPANION_NOTE = "Companion plugins report their own readiness (pse-visualize and pse-sources when installed)."


def sections() -> list[dict]:
    git = shutil.which("git")
    python_ready = sys.version_info >= (3, 11)
    python_version = ".".join(map(str, sys.version_info[:3]))
    core_ready = git is not None and python_ready

    snakemake = shutil.which("snakemake")
    workflow_auto_state = "ready" if snakemake is not None else "unavailable"

    if sys.platform == "win32":
        hooks_state, hooks_detail = "unavailable", "POSIX-only; core skills work natively on Windows without hooks"
    else:
        hooks_state, hooks_detail = "opt-in", "Registration is not checked here; core skills work without hooks"

    groups = [
        ("Core", "ready" if core_ready else "incomplete", [
            f"Git: {'present' if git else 'missing'}",
            f"Python: {python_version} ({'supported' if python_ready else 'Python 3.11 or newer required'})",
            "Skills: pse:setup, pse:research, pse:diagnose, pse:design, pse:build, pse:analyze, pse:review, pse:audit, pse:data, "
            "pse:idaes, pse:idaes-diagnose, pse:idaes-scale-init, pse:idaes-properties, "
            "pse:idaes-units-flowsheets, pse:idaes-costing",
            "Numerical runs also need the repository's selected solver and dependencies.",
        ]),
        ("Workflow automation (optional)", workflow_auto_state, [
            f"Snakemake: {'present' if snakemake else 'missing'}; optional workflow automation for pse:setup and pse:analyze",
        ]),
        ("Stop hooks (optional)", hooks_state, [hooks_detail]),
    ]
    return [{"name": name, "status": status, "details": details} for name, status, details in groups]


def report() -> str:
    lines = ["PSE readiness (read-only)"]
    for section in sections():
        lines.append(f"{section['name']} — {section['status']}")
        lines.extend(f"  {detail}" for detail in section["details"])
    lines.append(COMPANION_NOTE)
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="print the same report as JSON")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")  # Windows code pages may lack a character.
    payload = {"platform": sys.platform, "sections": sections(), "note": COMPANION_NOTE}
    print(json.dumps(payload, indent=2) if args.json else report())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
