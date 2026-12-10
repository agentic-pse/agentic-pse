#!/usr/bin/env python3
"""Check a branch against an upstream repository's own pull-request gates.

Every gate is discovered from the target repository's files rather than assumed:
pytest marker registration and enforcement (conftest.py, pytest.ini, tox.ini,
setup.cfg, pyproject.toml), addheader license-header configuration, the pull
request template, and the lint and test commands its CI and pre-commit run.

Blocking errors (exit 1): local agent or PSE files that the base ref does not
track, changed tests without exactly one marker when the repository enforces
one, and new files without the configured license header. Advisories never
block unless --require-pr-notes makes the template's disclosure blocking.

Standard library only; runs on Linux, macOS, and Windows.
"""

from __future__ import annotations

import argparse
import ast
import configparser
import fnmatch
import json
import re
import subprocess
import sys
import tomllib
from pathlib import Path, PurePosixPath

_SCRIPT_DIR = str(Path(__file__).resolve().parent)
if _SCRIPT_DIR not in sys.path:
    sys.path.insert(0, _SCRIPT_DIR)
from pse_hook_common import LLM_DISCLOSURE_RE, find_pr_templates  # noqa: E402

TIER_MARKERS = ("unit", "component", "integration", "performance")
AGENT_NAMES = {"AGENTS.md", "CLAUDE.md", "GEMINI.md"}
AGENT_DIRS = ("docs/pse/", "docs/scientific/", ".claude/", ".codex/", ".agents/")
AGENT_FILES = {".cursor/rules/pse.mdc", ".github/copilot-instructions.md"}
BASE_CANDIDATES = ("upstream/main", "origin/main", "main", "master")
CHECK_TOOLS = ("black", "pylint", "typos", "addheader", "isort", "ruff", "flake8", "mypy", "pytest")


class GitError(RuntimeError):
    pass


class Repo:
    def __init__(self, path: Path, staged: bool):
        self.path, self.staged = path, staged

    def git(self, *args: str) -> str:
        result = subprocess.run(["git", "-C", str(self.path), *args], capture_output=True,
                                text=True, encoding="utf-8", errors="replace")
        if result.returncode:
            raise GitError(f"git {' '.join(args)}: {result.stderr.strip()}")
        return result.stdout

    def ref_exists(self, ref: str) -> bool:
        try:
            self.git("rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
            return True
        except GitError:
            return False

    def read(self, rel: str) -> str | None:
        """The candidate version of a file: the index with --staged, else the working tree."""
        if self.staged:
            try:
                return self.git("show", f":{rel}")
            except GitError:
                return None
        path = self.path / rel
        return path.read_text(encoding="utf-8", errors="replace") if path.is_file() else None

    def changes(self, base: str) -> dict[str, str]:
        """Changed paths mapped to git status letters; untracked files count as added."""
        cached = ["--cached"] if self.staged else []
        fields = self.git("diff", "--name-status", "--no-renames", "-z", *cached, base).split("\0")
        changes = {path: status[0] for status, path in zip(fields[::2], fields[1::2]) if path}
        if not self.staged:
            for path in self.git("ls-files", "--others", "--exclude-standard", "-z").split("\0"):
                if path:
                    changes[path] = "A"
        return changes

    def added_lines(self, base: str, rel: str) -> set[int]:
        cached = ["--cached"] if self.staged else []
        lines: set[int] = set()
        for match in re.finditer(r"(?m)^@@ -\S+ \+(\d+)(?:,(\d+))? @@",
                                 self.git("diff", "--unified=0", "--no-renames", *cached, base, "--", rel)):
            start, count = int(match[1]), int(match[2] or 1)
            lines.update(range(start, start + count))
        return lines


def finding(level: str, check: str, message: str, path: str | None = None, **extra) -> dict:
    return {"level": level, "check": check, "path": path, "message": message, **extra}


# --- pytest markers -------------------------------------------------------

def _strings(node: ast.AST) -> list[str]:
    if isinstance(node, ast.Dict):
        items = node.keys
    elif isinstance(node, (ast.Set, ast.List, ast.Tuple)):
        items = node.elts
    elif isinstance(node, ast.Call) and node.args:  # set([...]) or frozenset({...})
        return _strings(node.args[0])
    else:
        return []
    return [item.value for item in items if isinstance(item, ast.Constant) and isinstance(item.value, str)]


def conftest_markers(text: str) -> tuple[set[str], set[str]]:
    """Registered and required marker names declared in one conftest.py."""
    registered: set[str] = set()
    required: set[str] = set()
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return registered, required
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)) and node.value is not None:
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            for target in targets:
                if isinstance(target, ast.Name) and "MARKER" in target.id.upper():
                    names = set(_strings(node.value))
                    (required if "REQUIRED" in target.id.upper() else registered).update(names)
        elif isinstance(node, ast.ClassDef) and "marker" in node.name.lower():
            registered.update(t.id for item in node.body if isinstance(item, ast.Assign)
                              for t in item.targets if isinstance(t, ast.Name))
        elif (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
              and node.func.attr == "addinivalue_line" and len(node.args) == 2
              and all(isinstance(arg, ast.Constant) for arg in node.args) and node.args[0].value == "markers"):
            registered.add(str(node.args[1].value).split(":")[0].strip())
    return registered, required


def ini_markers(text: str, sections: tuple[str, ...]) -> set[str]:
    parser = configparser.ConfigParser(interpolation=None, strict=False)
    try:
        parser.read_string(text)
    except configparser.Error:
        return set()
    return {line.split(":")[0].strip() for section in sections if parser.has_option(section, "markers")
            for line in parser.get(section, "markers").splitlines() if line.strip() and not line.strip().startswith("#")}


def discover_markers(repo: Repo, tracked: list[str]) -> dict:
    registered: set[str] = set()
    required: set[str] = set()
    sources: list[str] = []
    for rel in tracked:
        name = PurePosixPath(rel).name
        text = None
        found: set[str] = set()
        if name == "conftest.py" and (text := repo.read(rel)):
            found, needed = conftest_markers(text)
            required |= needed
            found |= needed
        elif rel in ("pytest.ini", "tox.ini", "setup.cfg") and (text := repo.read(rel)):
            found = ini_markers(text, ("pytest", "tool:pytest"))
        elif rel == "pyproject.toml" and (text := repo.read(rel)):
            try:
                options = tomllib.loads(text).get("tool", {}).get("pytest", {}).get("ini_options", {})
            except tomllib.TOMLDecodeError:
                options = {}
            found = {str(line).split(":")[0].strip() for line in options.get("markers", [])}
        if found:
            registered |= found
            sources.append(rel)
    exclusive = sorted(required) if required else [m for m in TIER_MARKERS if m in registered]
    return {"registered": sorted(registered), "required": sorted(required), "enforced": bool(required),
            "exclusive": exclusive if len(exclusive) > 1 or required else [], "sources": sources}


def _mark_names(node: ast.AST | None) -> set[str]:
    names: set[str] = set()
    for sub in ast.walk(node) if node is not None else ():
        if isinstance(sub, ast.Attribute):
            owner = sub.value
            if ((isinstance(owner, ast.Attribute) and owner.attr == "mark")
                    or (isinstance(owner, ast.Name) and owner.id == "mark")):
                names.add(sub.attr)
    return names


def _pytestmark(body: list[ast.stmt]) -> set[str]:
    return {name for stmt in body if isinstance(stmt, ast.Assign)
            and any(isinstance(t, ast.Name) and t.id == "pytestmark" for t in stmt.targets)
            for name in _mark_names(stmt.value)}


def collect_tests(text: str):
    """Yield (qualified name, first line, last line, marker names) for each test function."""
    tree = ast.parse(text)
    module_marks = _pytestmark(tree.body)

    def functions(body, inherited, prefix):
        for node in body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test"):
                start = min([node.lineno, *(d.lineno for d in node.decorator_list)])
                marks = inherited | {n for d in node.decorator_list for n in _mark_names(d)}
                yield f"{prefix}{node.name}", start, node.end_lineno, marks
            elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
                marks = inherited | {n for d in node.decorator_list for n in _mark_names(d)} | _pytestmark(node.body)
                yield from functions(node.body, marks, f"{node.name}.")

    yield from functions(tree.body, module_marks, "")


def check_test_markers(repo: Repo, base: str, changes: dict[str, str], markers: dict) -> list[dict]:
    exclusive = set(markers["exclusive"])
    if not exclusive:
        return []
    level = "error" if markers["enforced"] else "advisory"
    findings = []
    for rel, status in sorted(changes.items()):
        name = PurePosixPath(rel).name
        if status == "D" or not name.endswith(".py") or not (name.startswith("test_") or name.endswith("_test.py")):
            continue
        text = repo.read(rel)
        if text is None:
            continue
        touched = None if status == "A" else repo.added_lines(base, rel)
        try:
            tests = list(collect_tests(text))
        except SyntaxError as exc:
            findings.append(finding("advisory", "pytest-markers", f"could not parse: {exc.msg}", rel))
            continue
        for qualname, start, end, marks in tests:
            if touched is not None and not touched.intersection(range(start, end + 1)):
                continue
            tiers = sorted(marks & exclusive)
            if len(tiers) == 1:
                continue
            problem = "no" if not tiers else f"conflicting ({', '.join(tiers)})"
            findings.append(finding(level, "pytest-markers",
                                    f"{qualname} has {problem} marker from {{{', '.join(sorted(exclusive))}}}; "
                                    "mark it with exactly one", f"{rel}:{start}"))
    return findings


# --- agent files, headers, template, commands ------------------------------

def is_agent_path(rel: str) -> bool:
    return PurePosixPath(rel).name in AGENT_NAMES or rel in AGENT_FILES or rel.startswith(AGENT_DIRS)


def check_agent_files(changes: dict[str, str], base_tracked: set[str]) -> list[dict]:
    findings = []
    for rel, status in sorted(changes.items()):
        if status == "D" or not is_agent_path(rel) or rel in base_tracked:
            continue
        owner = next((d for d in AGENT_DIRS if rel.startswith(d)), None)
        if owner and any(path.startswith(owner) for path in base_tracked):
            continue  # The upstream repository already owns this directory.
        name = PurePosixPath(rel).name
        if owner is None and "/" in rel and name in AGENT_NAMES and name in base_tracked:
            findings.append(finding("advisory", "agent-files",
                                    f"upstream already tracks root {name}; confirm whether this nested guidance "
                                    "file belongs in the pull request", rel))
            continue
        findings.append(finding("error", "agent-files",
                                "local agent or PSE file is not tracked upstream; drop it from the branch "
                                "or keep it local with .git/info/exclude", rel))
    return findings


def parse_addheader(text: str) -> dict:
    """The keys addheader reads from its small YAML file (root, text, patterns)."""
    config: dict = {"root": ".", "patterns": []}
    in_patterns = False
    for raw in text.splitlines():
        line = raw.split(" #")[0].rstrip() if not raw.lstrip().startswith("#") else ""
        if not line.strip() or line.strip() in ("---", "..."):
            continue
        item = re.match(r"\s+-\s*(.+)", line)
        if in_patterns and item:
            config["patterns"].append(item[1].strip().strip("\"'"))
            continue
        key, _, value = line.partition(":")
        in_patterns = key.strip() == "patterns" and not value.strip()
        if key.strip() in ("root", "text"):
            config[key.strip()] = value.strip().strip("\"'")
    config["patterns"] = config["patterns"] or ["*.py"]
    return config


def check_headers(repo: Repo, changes: dict[str, str]) -> tuple[dict | None, list[dict]]:
    config_path = next((name for name in (".addheader.yml", "addheader.yml") if repo.read(name)), None)
    if not config_path:
        return None, []
    config = parse_addheader(repo.read(config_path) or "")
    config["config"] = config_path
    header = repo.read(config.get("text", "")) if config.get("text") else None
    signature = next((line.strip() for line in (header or "").splitlines() if line.strip()), "")
    if not signature:
        return config, [finding("advisory", "license-header",
                                f"{config_path} names header text {config.get('text')!r}, which was not found", config_path)]
    root = config["root"].strip("./")
    findings = []
    for rel, status in sorted(changes.items()):
        if status != "A" or (root and not rel.startswith(root + "/")):
            continue
        if not any(fnmatch.fnmatch(PurePosixPath(rel).name, pattern) for pattern in config["patterns"]):
            continue
        text = repo.read(rel)
        if text is not None and signature not in text[:8000]:
            findings.append(finding("error", "license-header",
                                    f"new file lacks the {config['text']} header; run addheader -c {config_path}", rel))
    return config, findings


def check_pr_template(
    repo: Repo, pr_body: str | None, require: bool, tracked: list[str] | None = None
) -> tuple[str | None, list[dict]]:
    templates = find_pr_templates(repo.path, tracked=tracked if repo.staged else None)
    if not templates:
        return None, []
    template_path = None
    heading = None
    template = ""
    for candidate in templates:
        content = repo.read(candidate)
        if content is None:
            continue
        template_path = template_path or candidate
        found_heading = next(
            (line.strip("# ").strip() for line in content.splitlines()
             if line.startswith("#") and LLM_DISCLOSURE_RE.search(line)),
            None,
        )
        if found_heading:
            template_path, heading, template = candidate, found_heading, content
            break
    if not heading:
        return template_path, []
    section = re.split(r"(?m)^#", template.split(heading, 1)[1], maxsplit=1)[0]
    options = [re.sub(r"[*_]", "", m).strip() for m in re.findall(r"(?m)^- \[ \] (.+)$", section)]
    message = f"PR template requires the '{heading}' section; tick the boxes that describe how AI tools were used"
    if pr_body is not None:
        body_heading = next((line for line in pr_body.splitlines() if line.startswith("#") and LLM_DISCLOSURE_RE.search(line)), None)
        body_section = re.split(r"(?m)^#", pr_body.split(body_heading, 1)[1], maxsplit=1)[0] if body_heading else ""
        if re.search(r"(?mi)^\s*- \[x\]", body_section):
            return template_path, []
        return template_path, [finding("error", "pr-disclosure", message + " (missing or unticked in --pr-body)",
                                       template_path, options=options)]
    level = "error" if require else "advisory"
    return template_path, [finding(level, "pr-disclosure", message, template_path, options=options)]


def discover_commands(repo: Repo, tracked: list[str]) -> list[str]:
    """Check commands the repository's own CI and pre-commit run, in file order."""
    commands: list[str] = []
    sources = [p for p in tracked if p.startswith(".github/workflows/") and p.endswith((".yml", ".yaml"))]
    sources += [p for p in tracked if p == ".pre-commit-config.yaml"]
    for rel in sources:
        for raw in (repo.read(rel) or "").splitlines():
            line = re.sub(r"^\s*(-\s+)?(run:\s*|entry:\s*)?", "", raw).strip()
            if "crate-ci/typos" in raw:
                line = "typos"
            elif re.match(r"^id:\s*", raw.strip().lstrip("- ")):
                line = re.sub(r"^id:\s*", "", raw.strip().lstrip("- "))
            first = line.split(" ")[0] if line else ""
            if first in CHECK_TOOLS or first == "stagedfright":
                if line not in commands:
                    commands.append(line)
    # A bare pre-commit hook id adds nothing when CI already shows that tool's full command.
    return [c for c in commands if " " in c or not any(o.startswith(c + " ") for o in commands)]


def tool_configs(tracked: list[str], repo: Repo) -> dict[str, list[str]]:
    pyproject = repo.read("pyproject.toml") or ""
    configs = {
        "black": [p for p in tracked if p == "pyproject.toml" and "[tool.black]" in pyproject],
        "pylint": [p for p in tracked if PurePosixPath(p).name in (".pylintrc", "pylintrc")]
                  + (["pyproject.toml"] if "[tool.pylint" in pyproject else []),
        "typos": [p for p in tracked if PurePosixPath(p).name in ("typos.toml", "_typos.toml", ".typos.toml")]
                 + (["pyproject.toml"] if "[tool.typos" in pyproject else []),
    }
    return {tool: paths for tool, paths in configs.items() if paths}


# --- driver -----------------------------------------------------------------

def run(repo_path: Path, base: str | None, staged: bool, pr_body: str | None, require_pr_notes: bool) -> dict:
    repo = Repo(repo_path, staged)
    if base is None:
        base = next((ref for ref in BASE_CANDIDATES if repo.ref_exists(ref)), None)
        if base is None:
            raise GitError(f"no base ref found among {', '.join(BASE_CANDIDATES)}; pass --base")
    elif not repo.ref_exists(base):
        raise GitError(f"base ref {base!r} does not exist")
    merge_base = repo.git("merge-base", base, "HEAD").strip()
    changes = repo.changes(merge_base)
    tracked = [p for p in repo.git("ls-files", "-z").split("\0") if p]
    base_tracked = {p for p in repo.git("ls-tree", "-r", "--name-only", "-z", merge_base).split("\0") if p}

    markers = discover_markers(repo, tracked)
    header_config, header_findings = check_headers(repo, changes)
    template, template_findings = check_pr_template(repo, pr_body, require_pr_notes, tracked=tracked)
    findings = [*check_agent_files(changes, base_tracked),
                *check_test_markers(repo, merge_base, changes, markers),
                *header_findings, *template_findings]
    return {
        "repo": str(repo_path), "base": base, "merge_base": merge_base,
        "mode": "staged" if staged else "working-tree",
        "changed_files": len(changes),
        "gates": {"pytest_markers": markers, "addheader": header_config, "pr_template": template,
                  "tool_configs": tool_configs(tracked, repo)},
        "commands": discover_commands(repo, tracked),
        "findings": findings,
        "errors": sum(f["level"] == "error" for f in findings),
        "advisories": sum(f["level"] == "advisory" for f in findings),
    }


def render_text(report: dict) -> str:
    markers = report["gates"]["pytest_markers"]
    lines = [f"Upstream preflight: {report['repo']} against {report['base']} "
             f"({report['merge_base'][:12]}, {report['mode']}, {report['changed_files']} changed files)"]
    if markers["exclusive"]:
        rule = "enforced" if markers["enforced"] else "registered, not enforced"
        lines.append(f"pytest tier markers ({rule}): {', '.join(markers['exclusive'])} "
                     f"from {', '.join(markers['sources'])}")
    if report["gates"]["addheader"]:
        lines.append(f"license header: {report['gates']['addheader']['config']} -> {report['gates']['addheader'].get('text')}")
    if report["commands"]:
        lines.append("checks this repository runs:")
        lines += [f"  {command}" for command in report["commands"]]
    for item in report["findings"]:
        lines.append(f"{item['level'].upper()} [{item['check']}] {item['path'] or ''}: {item['message']}")
        lines += [f"    [ ] {option}" for option in item.get("options", [])]
    lines.append(f"{report['errors']} error(s), {report['advisories']} advisory(ies)")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--repo", type=Path, default=Path.cwd(), help="target repository (default: current directory)")
    parser.add_argument("--base", help="base ref (default: first of " + ", ".join(BASE_CANDIDATES) + ")")
    parser.add_argument("--staged", action="store_true", help="check the index instead of the working tree")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--pr-body", type=Path, help="draft PR description to check for a filled disclosure")
    parser.add_argument("--require-pr-notes", action="store_true",
                        help="make the template's AI-use disclosure blocking until --pr-body fills it")
    args = parser.parse_args(argv)
    try:
        pr_body = args.pr_body.read_text(encoding="utf-8") if args.pr_body else None
        report = run(args.repo.resolve(), args.base, args.staged, pr_body, args.require_pr_notes)
    except (GitError, OSError) as exc:
        print(f"upstream_preflight: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(report, indent=2) if args.json else render_text(report))
    return 1 if report["errors"] else 0


if __name__ == "__main__":
    sys.exit(main())
