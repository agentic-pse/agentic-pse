#!/usr/bin/env python3
"""Synchronize a Better BibTeX export into a repository."""

from __future__ import annotations

import argparse
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "kit"))
from pse_contract import bibliography_is_current, strip_bibtex_attachments  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    destination = args.destination.expanduser().resolve()
    try:
        current = bibliography_is_current(source, destination)
    except ValueError as exc:
        parser.error(str(exc))

    if current:
        print(f"Bibliography is current: {destination}")
        return 0
    if args.check:
        print(f"Bibliography differs: {destination}")
        return 1

    content = strip_bibtex_attachments(source.read_text(encoding="utf-8")).encode("utf-8")

    destination.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".references-", dir=destination.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(content)
        os.replace(temporary, destination)
    finally:
        Path(temporary).unlink(missing_ok=True)
    print(f"Synchronized bibliography: {source} -> {destination}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
