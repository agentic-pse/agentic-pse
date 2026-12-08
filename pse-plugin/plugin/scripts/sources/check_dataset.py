#!/usr/bin/env python3
"""Check in-repo scientific datasets: dataset.toml manifests and self-describing CSVs.

Standard library only and read-only. The convention is owned by
references/sources/datasets.md.

    check_dataset.py [PATH ...] [--strict] [--json] [--origin-root DIR]
    check_dataset.py --init PATH

Exit codes: 0 clean, 1 errors (or warnings under --strict), 2 usage or unreadable path.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tomllib


KINDS = ("literature", "pilot-plant", "digitized", "simulation", "vendor", "unpublished")
ALLOWED = {
    "manifest": {"schema", "id", "title", "description", "basis", "license", "note",
                 "sources", "files", "columns", "origin"},
    "source": {"kind", "citation", "doi", "bibkey", "zotero_key", "locator", "url", "note"},
    "file": {"path", "sha256", "note"},
    "column": {"unit", "uncertainty", "censor", "note"},
    "origin": {"repository", "commit", "path"},
}
HEX64 = re.compile(r"[0-9a-f]{64}")
BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")
CENSOR_MARKS = {"", "<", ">"}


class Report:
    def __init__(self) -> None:
        self.findings: list[dict[str, str]] = []

    def error(self, path: Path, message: str) -> None:
        self.findings.append({"level": "error", "path": str(path), "message": message})

    def warning(self, path: Path, message: str) -> None:
        self.findings.append({"level": "warning", "path": str(path), "message": message})


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def is_number(text: str) -> bool:
    try:
        float(text)
    except ValueError:
        return False
    return True


def numeric_like(cells) -> bool:
    """Every non-blank cell is a number, allowing a leading < or > (a censored value)."""
    values = [value for _, value in cells if value]
    return bool(values) and all(is_number(value.lstrip("<>").strip()) for value in values)


KNOWN_UNITS = {
    "1", "K", "C", "degC", "F", "R", "Pa", "mPa", "kPa", "MPa", "GPa", "bar", "mbar", "atm", "psi", "psia", "psig",
    "mmHg", "mol", "mmol", "kmol", "kg", "g", "mg", "ug", "lb", "L", "mL", "uL", "m3", "cm3", "dm3", "m", "cm", "mm",
    "um", "nm", "s", "ms", "min", "h", "hr", "d", "J", "kJ", "MJ", "cal", "kcal", "W", "kW", "MW", "V", "mV", "A",
    "mA", "S", "mS", "Ohm", "Hz", "rpm", "cP", "wtpct", "molpct", "volpct", "pct", "ppm", "ppb", "pH", "fraction",
    "dimensionless",
}


def unit_suffix(name: str) -> str | None:
    match = re.search(r"_([A-Za-z0-9]+)_per_([A-Za-z0-9]+)$", name)
    if match:
        return f"{match.group(1)}/{match.group(2)}"
    stem, _, suffix = name.rpartition("_")
    return suffix if stem and suffix else None


def guess_init_unit(name: str) -> tuple[str, str | None]:
    """Return (unit_or_TODO, optional_comment) for --init without guessing partial or species units."""
    parts = name.split("_")
    if len(parts) < 2 or not all(parts):
        return "TODO", None
    if "per" in parts:
        if (
            len(parts) >= 4
            and parts.count("per") == 1
            and parts[-2] == "per"
            and parts[-3] in KNOWN_UNITS
            and parts[-1] in KNOWN_UNITS
            and not any(tok in KNOWN_UNITS for tok in parts[1:-3])
        ):
            return f"{parts[-3]}/{parts[-1]}", None
        return "TODO", f"compound unit suffix: {name}"
    suffix = parts[-1]
    if suffix in KNOWN_UNITS and not any(tok in KNOWN_UNITS for tok in parts[1:-1]):
        return suffix, None
    label = "compound unit suffix" if any(tok in KNOWN_UNITS for tok in parts[1:-1]) else "unrecognized suffix"
    return "TODO", f"{label}: {name if label.startswith('compound') else suffix}"


def text(value) -> bool:
    return isinstance(value, str) and bool(value.strip())


def read_csv(path: Path, report: Report) -> dict[str, list[tuple[int, str]]] | None:
    """Return {header: [(line, cell), ...]}, or None after reporting a structural error."""
    try:
        with path.open(newline="", encoding="utf-8-sig") as stream:
            reader = csv.reader(stream)
            rows = [(reader.line_num, row) for row in reader if row]
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        report.error(path, f"cannot read CSV: {exc}")
        return None
    if not rows:
        report.error(path, "CSV has no header row")
        return None
    header = [name.strip() for name in rows[0][1]]
    clean = True
    if not all(header):
        report.error(path, f"empty column header at position {header.index('') + 1}")
        clean = False
    duplicates = sorted({name for name in header if name and header.count(name) > 1})
    if duplicates:
        report.error(path, f"duplicate column header(s): {', '.join(duplicates)}")
        clean = False
    ragged = [line for line, row in rows[1:] if len(row) != len(header)]
    if ragged:
        report.error(path, f"{len(ragged)} row(s) do not match the {len(header)}-column header "
                           f"(first at line {ragged[0]})")
        clean = False
    if not clean:
        return None
    return {name: [(line, row[index].strip()) for line, row in rows[1:]] for index, name in enumerate(header)}


def placeholders(value, where: str = ""):
    if isinstance(value, str):
        if "TODO" in value:
            yield where
    elif isinstance(value, dict):
        for key, item in value.items():
            yield from placeholders(item, f"{where}.{key}" if where else key)
    elif isinstance(value, list):
        for index, item in enumerate(value, 1):
            yield from placeholders(item, f"{where}[{index}]")


def check_keys(report: Report, path: Path, table: dict, kind: str, where: str) -> None:
    unknown = sorted(set(table) - ALLOWED[kind])
    if unknown:
        report.error(path, f"{where} has unknown key(s): {', '.join(unknown)}")


def check_manifest(path: Path, report: Report, hashes: dict, origin_root: Path | None) -> None:
    try:
        with path.open("rb") as stream:
            data = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        report.error(path, f"invalid manifest: {exc}")
        return
    for where in placeholders(data):
        report.error(path, f"placeholder TODO remains at {where}")
    check_keys(report, path, data, "manifest", "manifest")
    if data.get("schema") != 1:
        report.error(path, "schema must be 1")
    for key in ("id", "basis"):
        if not text(data.get(key)):
            report.error(path, f"missing {key}" + (' (use "n/a" when no amount basis applies)' if key == "basis" else ""))

    sources = data.get("sources")
    if not isinstance(sources, dict) or not sources:
        report.error(path, "declare at least one [sources.<key>] with kind and citation")
        sources = {}
    for key, source in sources.items():
        if not isinstance(source, dict):
            report.error(path, f"sources.{key} must be a table")
            continue
        check_keys(report, path, source, "source", f"sources.{key}")
        if source.get("kind") not in KINDS:
            report.error(path, f"sources.{key}.kind must be one of: {' | '.join(KINDS)}")
        if not text(source.get("citation")):
            report.error(path, f"sources.{key} needs a citation")

    origin = data.get("origin")
    if origin is not None:
        if not isinstance(origin, dict):
            report.error(path, "[origin] must be a table")
            origin = None
        else:
            check_keys(report, path, origin, "origin", "origin")
            for key in sorted(ALLOWED["origin"]):
                if not text(origin.get(key)):
                    report.error(path, f"origin.{key} is required for a copied dataset")

    root = path.parent
    files = data.get("files")
    if not isinstance(files, list) or not files:
        report.error(path, "declare at least one [[files]] entry with path and sha256")
        files = []
    tables: dict[Path, dict] = {}
    for index, entry in enumerate(files, 1):
        if not isinstance(entry, dict) or not text(entry.get("path")):
            report.error(path, f"files[{index}] needs a path")
            continue
        check_keys(report, path, entry, "file", f"files[{index}]")
        relative = entry["path"]
        target = root / relative
        if (Path(relative).is_absolute() or ".." in Path(relative).parts
                or not target.resolve().is_relative_to(root.resolve())):
            report.error(path, f"file path {relative!r} must stay inside the manifest directory")
            continue
        if not target.is_file():
            report.error(path, f"listed file is missing: {target}")
            continue
        actual = sha256(target)
        recorded = entry.get("sha256")
        if not (isinstance(recorded, str) and HEX64.fullmatch(recorded)) or recorded != actual:
            report.error(path, f"sha256 mismatch for {target}: manifest has {recorded!r}; "
                               f'the file has sha256 = "{actual}"')
        hashes.setdefault(actual, []).append((path, target, origin is not None))
        if origin_root is not None and origin is not None and text(origin.get("path")):
            upstream = origin_root / origin["path"] / relative
            if not upstream.is_file():
                report.warning(path, f"upstream file {upstream} is missing under --origin-root")
            elif sha256(upstream) != actual:
                report.warning(path, f"copy {target} no longer matches upstream {upstream} "
                                     f"(upstream sha256 {sha256(upstream)})")
        if target.suffix.lower() == ".csv":
            table = read_csv(target, report)
            if table is not None:
                tables[target] = table
    check_columns(path, data.get("columns", {}), tables, sources, report)


def check_columns(path: Path, columns, tables: dict, sources: dict, report: Report) -> None:
    if not isinstance(columns, dict):
        report.error(path, "[columns] must be a table of [columns.<name>] entries")
        columns = {}
    present = {name for table in tables.values() for name in table}
    roles: dict[str, str] = {}
    for name, spec in columns.items():
        if not isinstance(spec, dict):
            report.error(path, f"columns.{name} must be a table with a unit")
            continue
        check_keys(report, path, spec, "column", f"columns.{name}")
        if not text(spec.get("unit")):
            report.error(path, f"columns.{name} needs a unit")
        if name not in present:
            report.error(path, f"declared column {name} appears in no listed CSV file")
        for role in ("uncertainty", "censor"):
            reference = spec.get(role)
            if reference is None:
                continue
            if not text(reference) or reference not in present:
                report.error(path, f"columns.{name}.{role} names {reference!r}, which appears in no listed CSV file")
            else:
                roles[reference] = role

    for csv_path, table in tables.items():
        for name, cells in table.items():
            role = roles.get(name)
            if name.startswith("source_"):
                continue
            if role == "censor":
                bad = next(((line, value) for line, value in cells if value not in CENSOR_MARKS), None)
                if bad:
                    report.error(csv_path, f"censor column {name} line {bad[0]}: {bad[1]!r} must be <, >, or blank")
            elif name in columns or role == "uncertainty":
                bad = next(((line, value) for line, value in cells if value and not is_number(value)), None)
                if bad:
                    hint = "; put the number here and the < or > in a censor column" if bad[1][:1] in "<>" else ""
                    report.error(csv_path, f"column {name} line {bad[0]}: non-numeric value {bad[1]!r}{hint}")
            elif numeric_like(cells):
                report.error(csv_path, f"numeric column {name} has no unit; declare [columns.{name}] in {path}")

        if "source_key" in table:
            unresolved = sorted({value for _, value in table["source_key"]
                                 if value not in sources and (value or len(sources) > 1)})
            if unresolved:
                report.error(csv_path, f"source_key value(s) not declared under [sources]: "
                                       f"{', '.join(repr(value) for value in unresolved)}")
        elif len(sources) > 1:
            report.error(csv_path, f"{path} declares {len(sources)} sources, so each row needs a source_key column")


def check_bare_csv(path: Path, report: Report) -> None:
    table = read_csv(path, report)
    if table is None:
        return
    if not any(name.startswith("source_") for name in table):
        report.warning(path, "no source_* provenance column (for example source_key, source_locator)")
    for name, cells in table.items():
        if not name.startswith("source_") and numeric_like(cells) and unit_suffix(name) is None:
            report.warning(path, f"numeric column {name} has no unit suffix (for example T_K, P_kPa)")


def find_manifests(directory: Path) -> list[Path]:
    found = []
    for folder, subfolders, names in os.walk(directory):
        subfolders[:] = sorted(name for name in subfolders if not name.startswith("."))
        if "dataset.toml" in names:
            found.append(Path(folder) / "dataset.toml")
    return found


def toml_key(name: str) -> str:
    return name if BARE_KEY.fullmatch(name) else json.dumps(name)


def init(target: Path) -> int:
    if target.is_dir():
        root = target
        csv_files = sorted(path for path in target.iterdir() if path.is_file() and path.suffix.lower() == ".csv")
    elif target.is_file() and target.suffix.lower() == ".csv":
        root, csv_files = target.parent, [target]
    else:
        print(f"check_dataset: --init needs a directory or CSV file: {target}", file=sys.stderr)
        return 2
    if not csv_files:
        print(f"check_dataset: no CSV files in {target}", file=sys.stderr)
        return 2
    report = Report()
    tables = {path: read_csv(path, report) for path in csv_files}
    if report.findings:
        for finding in report.findings:
            print(f"error: {finding['path']}: {finding['message']}", file=sys.stderr)
        return 1
    units: dict[str, tuple[str, str | None]] = {}
    source_keys: set[str] = set()
    for table in tables.values():
        for name, cells in table.items():
            if name == "source_key":
                source_keys.update(value for _, value in cells if value)
            elif not name.startswith("source_") and numeric_like(cells):
                units.setdefault(name, guess_init_unit(name))
    slug = re.sub(r"[^a-z0-9]+", "-", root.resolve().name.lower()).strip("-") or "dataset"
    lines = ["schema = 1", f'id = "{slug}"', 'title = "TODO"',
             'basis = "TODO"  # amount or composition basis: mass, mole, volume, or n/a', ""]
    for key in sorted(source_keys) or ["main"]:
        lines += [f"[sources.{toml_key(key)}]",
                  f'kind = "TODO"  # {" | ".join(KINDS)}',
                  'citation = "TODO"  # optional: doi, bibkey, zotero_key, locator, url, note', ""]
    for path in csv_files:
        lines += ["[[files]]", f"path = {json.dumps(path.relative_to(root).as_posix())}",
                  f'sha256 = "{sha256(path)}"', ""]
    for name, (unit, hint) in units.items():
        suffix_note = f"  # {hint}" if hint else ""
        lines += [f"[columns.{toml_key(name)}]", f"unit = {json.dumps(unit)}{suffix_note}", ""]
    print("\n".join(lines).rstrip())
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check dataset.toml manifests and self-describing CSVs (read-only).")
    parser.add_argument("paths", nargs="*", metavar="PATH",
                        help="dataset.toml, directory searched for dataset.toml, or a bare CSV (default: .)")
    parser.add_argument("--strict", action="store_true", help="treat warnings as errors")
    parser.add_argument("--json", action="store_true", help="print findings as JSON")
    parser.add_argument("--origin-root", type=Path, metavar="DIR",
                        help="local checkout of the [origin] repository, to detect upstream drift")
    parser.add_argument("--init", type=Path, metavar="PATH",
                        help="print a starter dataset.toml for a directory or CSV; writes nothing")
    args = parser.parse_args(argv)
    if args.init is not None:
        if args.paths or args.strict or args.json or args.origin_root:
            parser.error("--init takes one PATH and no other options")
        return init(args.init)
    if args.origin_root is not None and not args.origin_root.is_dir():
        parser.error(f"--origin-root is not a directory: {args.origin_root}")

    manifests: list[Path] = []
    csv_files: list[Path] = []
    for raw in args.paths or ["."]:
        path = Path(raw)
        if path.is_dir():
            manifests += find_manifests(path)
        elif path.is_file() and path.suffix.lower() == ".toml":
            manifests.append(path)
        elif path.is_file() and path.suffix.lower() == ".csv":
            csv_files.append(path)
        else:
            print(f"check_dataset: cannot read {raw}: expected a dataset.toml, directory, or CSV file", file=sys.stderr)
            return 2
    manifests = list({path.resolve(): path for path in manifests}.values())

    report = Report()
    hashes: dict[str, list] = {}
    for manifest in manifests:
        check_manifest(manifest, report, hashes, args.origin_root)
    for path in csv_files:
        check_bare_csv(path, report)
    for digest, uses in hashes.items():
        unlocked = sorted({str(manifest) for manifest, _, has_origin in uses if not has_origin})
        if len(unlocked) > 1:
            copies = ", ".join(sorted({str(target) for _, target, _ in uses}))
            report.warning(Path(unlocked[0]), f"identical file (sha256 {digest}) in {len(unlocked)} manifests "
                                              f"without [origin]: {copies}; declare [origin] on the copy")

    errors = sum(finding["level"] == "error" for finding in report.findings)
    warnings = len(report.findings) - errors
    status = 1 if errors or (args.strict and warnings) else 0
    if args.json:
        print(json.dumps({"ok": status == 0, "manifests": [str(path) for path in manifests],
                          "csv_files": [str(path) for path in csv_files], "findings": report.findings}, indent=2))
    else:
        for finding in report.findings:
            print(f"{finding['level']}: {finding['path']}: {finding['message']}")
        print(f"{errors} error(s), {warnings} warning(s) in {len(manifests)} manifest(s) "
              f"and {len(csv_files)} bare CSV file(s)")
    return status


if __name__ == "__main__":
    sys.exit(main())
