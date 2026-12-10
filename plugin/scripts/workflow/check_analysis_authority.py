#!/usr/bin/env python3
"""Check analyses/authority.json against a Git tree (read-only, standard library only).

The inventory names the reviewed (`current`) and `supporting` artifacts of each live
study. Every check reads Git objects, from the HEAD commit by default or from the index
with --staged, so ignore rules and working-tree edits cannot change the verdict.

Exit status: 0 pass, 1 the inventory or tree fails a check, 2 the check could not run.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from typing import NoReturn


INVENTORY = "analyses/authority.json"
LIMITS = {"json_bytes": 102400, "json_lines": 3000, "text_bytes": 1048576, "binary_bytes": 5242880}
SCRATCH_DIRS = {".pse-runs", ".snakemake"}
SITE_PREFIX = "analyses/_site/"
OUTPUT_DIRS = ("results", "figures")
CODE_SUFFIXES = (".py", ".sh", ".r", ".jl", ".ipynb")
REGULAR_MODES = {"100644", "100755"}
UNMERGED = "unmerged"


class AuthorityError(Exception):
    """The inventory or a requested key cannot be trusted; `findings` lists every reason."""

    def __init__(self, findings: list[dict]):
        super().__init__("; ".join(f"{item['path']}: {item['message']}" for item in findings))
        self.findings = findings


def _finding(path: str, message: str) -> dict:
    return {"path": path, "message": message}


def _fail(message: str, path: str = INVENTORY) -> NoReturn:
    raise AuthorityError([_finding(path, message)])


# Git access. A tree maps repository-relative path -> (mode, object id).

def _git(root: Path | str, *arguments: str) -> bytes:
    result = subprocess.run(["git", "-C", str(root), *arguments], capture_output=True, check=False)
    if result.returncode:
        detail = result.stderr.decode(errors="replace").strip() or f"exit {result.returncode}"
        raise RuntimeError(f"git {arguments[0]} failed: {detail}")
    return result.stdout


def _commit(root: Path, ref: str) -> str | None:
    result = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", "--quiet", "--end-of-options",
                             f"{ref}^{{commit}}"], capture_output=True, check=False)
    return None if result.returncode else result.stdout.decode("ascii").strip()


def _records(output: bytes):
    for record in output.split(b"\0"):
        if record:
            meta, path = record.split(b"\t", 1)
            yield meta.decode("ascii").split(), path.decode("utf-8", errors="backslashreplace")


def _commit_tree(root: Path, commit: str | None) -> dict[str, tuple[str, str]]:
    if commit is None:  # unborn HEAD: nothing is committed yet
        return {}
    return {path: (meta[0], meta[2]) for meta, path in
            _records(_git(root, "ls-tree", "-r", "-z", "--full-tree", commit))}


def _index_tree(root: Path) -> dict[str, tuple[str, str]]:
    # git ls-files --stage includes intent-to-add placeholders that git commit omits.
    head = _commit_tree(root, _commit(root, "HEAD"))
    staged_status = _git(root, "diff", "--cached", "--name-status", "--no-renames", "-z").split(b"\0")
    added_or_modified: set[str] = set()
    deleted: set[str] = set()
    for index in range(0, len(staged_status) - 1, 2):
        status = staged_status[index].decode("ascii", errors="replace")
        name = staged_status[index + 1].decode("utf-8", errors="backslashreplace")
        if status.startswith("D"):
            deleted.add(name)
        else:
            added_or_modified.add(name)
    tree: dict[str, tuple[str, str]] = {}
    for meta, path in _records(_git(root, "ls-files", "--stage", "-z")):
        if meta[2] != "0":
            tree[path] = (UNMERGED, meta[1])
        elif path in added_or_modified or (path in head and path not in deleted):
            tree[path] = (meta[0], meta[1])
    return tree


def _scope_tree(tree: dict[str, tuple[str, str]], prefix: str) -> dict[str, tuple[str, str]]:
    if not prefix:
        return tree
    lead = prefix + "/"
    return {path[len(lead):]: entry for path, entry in tree.items() if path.startswith(lead)}


def _snapshot(repo: Path | str, staged: bool,
              project: Path | str | None = None) -> tuple[Path, Path, str, dict[str, tuple[str, str]]]:
    toplevel = Path(_git(repo, "rev-parse", "--show-toplevel").decode("utf-8").rstrip("\r\n"))
    prefix = ""
    root = toplevel
    if project is not None:
        resolved_top = toplevel.resolve()
        resolved_proj = Path(project).resolve()
        try:
            rel = resolved_proj.relative_to(resolved_top)
        except ValueError as exc:
            raise RuntimeError(f"project directory {project!r} is outside Git repository {toplevel}") from exc
        if rel.parts:
            prefix = rel.as_posix()
            root = toplevel / rel
    raw = _index_tree(toplevel) if staged else _commit_tree(toplevel, _commit(toplevel, "HEAD"))
    return toplevel, root, prefix, _scope_tree(raw, prefix)


# Inventory schema.

def _unique_keys(pairs: list) -> dict:
    result = dict(pairs)
    if len(result) != len(pairs):
        names = [name for name, _ in pairs]
        raise ValueError(f"duplicate key {next(name for name in names if names.count(name) > 1)!r}")
    return result


def _path_problem(value) -> str | None:
    if not isinstance(value, str) or not value:
        return "must be a non-empty path string"
    if value.startswith("/") or "\\" in value or re.match(r"[A-Za-z]:", value):
        return f"{value!r} must be a repository-relative POSIX path"
    if any(character in value for character in "*?["):
        return f"{value!r} is a glob; list exact paths"
    if any(part in ("", ".", "..") for part in value.split("/")):
        return f"{value!r} must be an exact path without '.', '..', or empty segments"
    return None


def _schema_errors(document) -> list[str]:
    errors: list[str] = []

    def table(value, where: str, allowed: set[str] | None = None) -> dict:
        if not isinstance(value, dict):
            errors.append(f"{where} must be an object")
            return {}
        for key in value:
            if not key:
                errors.append(f"{where} has an empty key")
            elif allowed is not None and key not in allowed:
                errors.append(f"{where} has unknown key {key!r}")
        return value

    def section(parent: dict, name: str, where: str, allowed: set[str] | None = None) -> dict:
        if name not in parent:
            return {}
        if parent[name] == {}:
            errors.append(f"{where}.{name} is empty; omit it")
        return table(parent[name], f"{where}.{name}", allowed)

    def text(value, where: str) -> None:
        if not isinstance(value, str) or not value.strip():
            errors.append(f"{where} must be a non-empty string")

    def path(value, where: str) -> None:
        problem = _path_problem(value)
        if problem:
            errors.append(f"{where} {problem}")

    def artifact(value, where: str, allowed: set[str]) -> dict:
        spec = table(value, where, allowed)
        path(spec.get("path"), f"{where}.path")
        if not isinstance(spec.get("allow_large", False), bool):
            errors.append(f"{where}.allow_large must be true or false")
        return spec

    document = table(document, "inventory", {"schema", "studies", "legacy_output_roots", "limits"})
    if type(document.get("schema")) is not int or document["schema"] != 1:
        errors.append("schema must be 1")

    for name, value in table(document.get("limits", {}), "limits", set(LIMITS)).items():
        if type(value) is not int or value <= 0:
            errors.append(f"limits.{name} must be a positive integer")

    roots = document.get("legacy_output_roots", [])
    if not isinstance(roots, list):
        errors.append("legacy_output_roots must be a list")
        roots = []
    for index, value in enumerate(roots):
        path(value.removesuffix("/") if isinstance(value, str) else value, f"legacy_output_roots[{index}]")

    for study_id, value in table(document.get("studies"), "studies").items():
        where = f"studies.{study_id}"
        study = table(value, where, {"root", "current", "supporting"})
        path(study.get("root"), f"{where}.root")
        if "current" not in study and "supporting" not in study:
            errors.append(f"{where} needs current or supporting")
        current = section(study, "current", where,
                          {"intended_use", "review", "artifacts", "inputs", "fingerprint"})
        if "current" in study:
            for name in ("intended_use", "review", "fingerprint"):
                text(current.get(name), f"{where}.current.{name}")
            if "artifacts" not in current:
                errors.append(f"{where}.current.artifacts is required")
        for key, item in section(current, "artifacts", f"{where}.current").items():
            artifact({"path": item} if isinstance(item, str) else item,
                     f"{where}.current.artifacts.{key}", {"path", "allow_large"})
        for key, item in section(current, "inputs", f"{where}.current").items():
            path(item, f"{where}.current.inputs.{key}")
        for key, item in section(study, "supporting", where).items():
            spec = artifact(item, f"{where}.supporting.{key}", {"path", "reader", "allow_large"})
            text(spec.get("reader"), f"{where}.supporting.{key}.reader")
    return errors


def _read_authority(root: Path, tree: dict) -> dict:
    if INVENTORY not in tree:
        _fail("not tracked in the inspected Git tree; the repository is not enrolled")
    mode, blob = tree[INVENTORY]
    if mode not in REGULAR_MODES:
        _fail("must be a regular, merged file")
    try:
        document = json.loads(_git(root, "cat-file", "blob", blob).decode("utf-8"),
                              object_pairs_hook=_unique_keys)
    except (ValueError, RecursionError) as exc:
        _fail(f"invalid JSON: {exc}")
    errors = _schema_errors(document)
    if errors:
        raise AuthorityError([_finding(INVENTORY, message) for message in errors])
    return document


# Inventory against tree.

def _artifacts(study: dict):
    """Yield (tier, logical key, path, allow_large) for every declared artifact."""
    for key, value in study.get("current", {}).get("artifacts", {}).items():
        spec = {"path": value} if isinstance(value, str) else value
        yield "current", key, spec["path"], spec.get("allow_large", False)
    for key, spec in study.get("supporting", {}).items():
        yield "supporting", key, spec["path"], spec.get("allow_large", False)


def _inputs(study: dict) -> dict[str, str]:
    return study.get("current", {}).get("inputs", {})


def _file_problem(tree: dict, path: str) -> str | None:
    if path not in tree:
        if any(name.startswith(path + "/") for name in tree):
            return "is a directory; list exact files"
        return "is declared but not tracked in the inspected Git tree"
    mode = tree[path][0]
    if mode in REGULAR_MODES:
        return None
    if mode == "120000":
        return "is a symlink; list the regular file"
    return f"is not a regular, merged file (mode {mode})"


def _study(authority: dict, study_id: str) -> dict:
    if study_id not in authority["studies"]:
        _fail(f"unknown study {study_id!r}")
    return authority["studies"][study_id]


def _digest(study_id: str, study: dict, tree: dict) -> str:
    if "current" not in study:
        _fail(f"studies.{study_id} has no current section")
    members = [("artifact", key, path) for tier, key, path, _ in _artifacts(study) if tier == "current"]
    members += [("input", key, path) for key, path in _inputs(study).items()]
    problems = [_finding(path, problem) for _, _, path in members if (problem := _file_problem(tree, path))]
    if problems:
        raise AuthorityError(problems)
    # Paths stay out so a byte-identical move keeps its review; keys stay in so a swap does not.
    rows = sorted([role, key, tree[path][1]] for role, key, path in members)
    return hashlib.sha256(json.dumps(rows, separators=(",", ":")).encode("ascii")).hexdigest()


def _size_problem(root: Path, blob: str, path: str, limits: dict) -> str | None:
    size = int(_git(root, "cat-file", "-s", blob))
    if path.lower().endswith(".json"):
        cap = "json_bytes"
        if size <= limits[cap]:
            lines = len(_git(root, "cat-file", "blob", blob).splitlines())
            if lines > limits["json_lines"]:
                return f"has {lines} lines, over json_lines {limits['json_lines']}"
    elif size <= min(limits["text_bytes"], limits["binary_bytes"]):
        return None
    else:
        data = _git(root, "cat-file", "blob", blob)
        try:
            data.decode("utf-8")
            cap = "binary_bytes" if b"\0" in data else "text_bytes"
        except UnicodeDecodeError:
            cap = "binary_bytes"
    return f"has {size} bytes, over {cap} {limits[cap]}" if size > limits[cap] else None


def _enrolled_findings(root: Path, tree: dict, authority: dict, base: dict | None, staged: bool) -> list[dict]:
    findings: list[dict] = []
    limits = {**LIMITS, **authority.get("limits", {})}
    owners: dict[str, list[str]] = {}
    inputs: set[str] = set()

    for study_id, study in authority["studies"].items():
        # A mistyped root would otherwise switch coverage off without a message.
        if not any(name.startswith(study["root"] + "/") for name in tree):
            findings.append(_finding(study["root"], f"study {study_id!r} root is not a directory with tracked files"))
        for tier, key, path, allow_large in _artifacts(study):
            owners.setdefault(path, []).append(f"{study_id}.{tier}.{key}")
            problem = _file_problem(tree, path)
            if problem is None and not allow_large:
                problem = _size_problem(root, tree[path][1], path, limits)
                problem = problem and f"{problem}; reduce it or declare allow_large: true"
            if problem:
                findings.append(_finding(path, problem))
        # Inputs are consumed, not owned, so studies may share them or read another study's result.
        for path in _inputs(study).values():
            problem = _file_problem(tree, path)
            if problem:
                findings.append(_finding(path, problem))
        inputs.update(_inputs(study).values())
        if "current" in study:
            try:
                digest = _digest(study_id, study, tree)
            except AuthorityError:
                pass  # the missing or irregular members are reported above
            else:
                if digest != study["current"]["fingerprint"]:
                    cmd = "fingerprint --staged" if staged else "fingerprint"
                    findings.append(_finding(INVENTORY, f"study {study_id!r} current fingerprint is stale: reviewed "
                                                        f"bytes or keys changed; re-review, then record the output of "
                                                        f"`{cmd}`"))

    for path, claims in owners.items():
        if len(claims) > 1:
            findings.append(_finding(path, f"duplicate artifact ownership: {', '.join(claims)}"))
    owned = set(owners)
    declared = owned | inputs
    legacy = tuple(value.removesuffix("/") + "/" for value in authority.get("legacy_output_roots", []))

    output_dirs = {f"{study['root']}/{name}" for study in authority["studies"].values() for name in OUTPUT_DIRS}
    for path in tree:
        if path in output_dirs:
            findings.append(_finding(path, "must be a directory, not a file or symlink"))
        elif any(path.startswith(directory + "/") for directory in output_dirs):
            # Undeclared files inside a frozen legacy subtree wait for staged/base-ref retirement.
            if path not in owned and path.startswith(legacy):
                continue
            if path.lower().endswith(CODE_SUFFIXES):
                findings.append(_finding(path, "code does not belong under results/ or figures/"))
            if path not in owned:
                findings.append(_finding(path, f"tracked output has no exact entry in {INVENTORY}"))

    if base is not None:
        findings += [_finding(path, f"new file under a legacy output root has no entry in {INVENTORY}")
                     for path in tree if path.startswith(legacy) and path not in base and path not in declared]
    return findings


# Public API.

def load_authority(repo: Path | str = ".", staged: bool = False,
                   project: Path | str | None = None) -> dict | None:
    """Return the schema-checked inventory, or None when the repository is not enrolled."""
    _, root, _, tree = _snapshot(repo, staged, project)
    return _read_authority(root, tree) if INVENTORY in tree else None


def compute_fingerprint(repo: Path | str, study_id: str, staged: bool = False,
                        project: Path | str | None = None) -> str:
    """SHA-256 over the sorted (role, logical key, blob id) rows of a study's current section."""
    _, root, _, tree = _snapshot(repo, staged, project)
    return _digest(study_id, _study(_read_authority(root, tree), study_id), tree)


def resolve_artifact(repo: Path | str, study_id: str, key: str, tier: str = "any", staged: bool = False,
                     project: Path | str | None = None) -> dict:
    """Return the record for one logical key; a current key resolves only while its review holds."""
    if tier not in ("current", "supporting", "any"):
        raise ValueError(f"unknown tier: {tier}")
    _, root, _, tree = _snapshot(repo, staged, project)
    study = _study(_read_authority(root, tree), study_id)
    matches = [item for item in _artifacts(study) if item[1] == key and tier in ("any", item[0])]
    if not matches:
        _fail(f"study {study_id!r} has no {'' if tier == 'any' else tier + ' '}artifact {key!r}")
    if len(matches) > 1:
        _fail(f"study {study_id!r} key {key!r} is both current and supporting; choose a tier")
    found, _, path, _ = matches[0]
    problem = _file_problem(tree, path)
    if problem:
        _fail(problem, path)
    if found == "current":
        current = study["current"]
        if _digest(study_id, study, tree) != current["fingerprint"]:
            _fail(f"study {study_id!r} current fingerprint is stale; re-review before use")
        context = {"intended_use": current["intended_use"], "review": current["review"]}
    else:
        context = {"reader": study["supporting"][key]["reader"]}
    disk_path = root / path
    if not staged:
        if disk_path.is_symlink() or not disk_path.is_file():
            _fail("working-tree file is missing or not a regular file", path)
        working_blob = _git(root, "hash-object", "--", str(disk_path)).decode("ascii").strip()
        if working_blob != tree[path][1]:
            _fail("working-tree bytes differ from committed blob; restore or commit and re-review before use", path)
    return {"study": study_id, "key": key, "tier": found, "path": path, "repo_root": str(root),
            "absolute_path": str(disk_path), "blob": tree[path][1], **context}


def validate_repository(repo: Path | str = ".", staged: bool = False, base_ref: str | None = None,
                        project: Path | str | None = None) -> dict:
    """Check one tree. Legacy output roots are frozen only when there is a base to compare against."""
    toplevel, root, prefix, tree = _snapshot(repo, staged, project)
    base = None
    if base_ref is not None:
        commit = _commit(toplevel, base_ref)
        if commit is None:
            raise RuntimeError(f"--base-ref is not a commit: {base_ref}")
        if _commit(toplevel, "HEAD") is not None:
            try:
                commit = _git(toplevel, "merge-base", commit, "HEAD").decode("ascii").strip()
            except RuntimeError as exc:
                raise RuntimeError(f"--base-ref {base_ref!r} has no common ancestor with HEAD") from exc
        base = _scope_tree(_commit_tree(toplevel, commit), prefix)
    elif staged:
        base = _scope_tree(_commit_tree(toplevel, _commit(toplevel, "HEAD")), prefix)

    findings = []
    for path, (mode, _) in tree.items():
        if mode == UNMERGED:
            findings.append(_finding(path, "unmerged index entry; resolve the conflict first"))
        if SCRATCH_DIRS.intersection(path.split("/")) or path.startswith(SITE_PREFIX):
            findings.append(_finding(path, "scratch or generated output must not be tracked"))
    enrolled = INVENTORY in tree
    has_legacy = False
    if enrolled:
        try:
            authority = _read_authority(root, tree)
            has_legacy = bool(authority.get("legacy_output_roots"))
            findings += _enrolled_findings(root, tree, authority, base, staged)
        except AuthorityError as exc:
            findings += exc.findings
    return {"ok": not findings, "enrolled": enrolled, "mode": "staged" if staged else "tracked",
            "legacy_freeze_checked": base is not None, "has_legacy_roots": has_legacy,
            "findings": findings}


def main(argv: list[str] | None = None) -> int:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--repo", default=".", metavar="PATH", help="Git working tree (default: .)")
    common.add_argument("--project", default=None, metavar="PATH",
                        help="scope checks to a nested project directory inside the Git repository")
    common.add_argument("--staged", action="store_true", help="inspect the index instead of the HEAD commit")
    parser = argparse.ArgumentParser(description=f"Check {INVENTORY} against Git (read-only).")
    commands = parser.add_subparsers(dest="command", required=True)
    validate = commands.add_parser("validate", parents=[common], help="check the tree against the inventory")
    validate.add_argument("--base-ref", metavar="REF",
                          help="also reject undeclared files added under legacy roots since the merge base with REF")
    validate.add_argument("--json", action="store_true", help="print the report as JSON")
    resolve = commands.add_parser("resolve", parents=[common], help="print the path behind one logical key")
    resolve.add_argument("--study", required=True, metavar="ID")
    resolve.add_argument("--key", required=True)
    resolve.add_argument("--tier", choices=("current", "supporting", "any"), default="any")
    resolve.add_argument("--json", action="store_true", help="print the record as JSON")
    fingerprint = commands.add_parser("fingerprint", parents=[common], help="print a study's current fingerprint")
    fingerprint.add_argument("--study", required=True, metavar="ID")
    args = parser.parse_args(argv)

    try:
        if args.command == "fingerprint":
            print(compute_fingerprint(args.repo, args.study, args.staged, args.project))
        elif args.command == "resolve":
            record = resolve_artifact(args.repo, args.study, args.key, args.tier, args.staged, args.project)
            print(json.dumps(record, indent=2) if args.json else record["path"])
        else:
            report = validate_repository(args.repo, args.staged, args.base_ref, args.project)
            if args.json:
                print(json.dumps(report, indent=2))
            else:
                for item in report["findings"]:
                    print(f"error: {item['path']}: {item['message']}")
                state = "enrolled" if report["enrolled"] else f"not enrolled (no tracked {INVENTORY})"
                freeze = ""
                if report.get("has_legacy_roots") and not report.get("legacy_freeze_checked"):
                    freeze = "; legacy freeze unchecked (pass --base-ref or --staged)"
                print(f"{len(report['findings'])} error(s); {state}; {report['mode']} tree{freeze}")
            return 0 if report["ok"] else 1
    except AuthorityError as exc:
        if getattr(args, "json", False):
            print(json.dumps({"ok": False, "findings": exc.findings}, indent=2))
        else:
            for item in exc.findings:
                print(f"error: {item['path']}: {item['message']}", file=sys.stderr)
        return 1
    except (OSError, RuntimeError) as exc:
        print(f"check_analysis_authority: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
