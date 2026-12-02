#!/usr/bin/env python3
"""Prepare or reconcile the root scientific-records layout and AGENTS.md PSE Protocol block."""

from __future__ import annotations

import argparse
import difflib
import json
from pathlib import Path
import re
import shutil
import subprocess
from typing import Iterable

try:
    from .pse_hook_common import (
        AGENT_ROLE_DECLARATION, DECLARATION_LINE, HEADING, ROLE_VALUES,
        agent_role_state, glossary_paths, has_source, read_glossaries, repository_role, role_state,
    )
except ImportError:
    from pse_hook_common import (
        AGENT_ROLE_DECLARATION, DECLARATION_LINE, HEADING, ROLE_VALUES,
        agent_role_state, glossary_paths, has_source, read_glossaries, repository_role, role_state,
    )


HERE = Path(__file__).resolve().parent
INSTALLED = (HERE / "pse-source-commit").is_file()
ROOT = HERE if INSTALLED else HERE.parents[1]
ASSETS = ROOT / "assets" / "workflow" / "project"
PROTOCOL_TEMPLATE = ROOT / "assets" / "workflow" / "protocol.md"
SKILL_ROUTING = (HERE / "pse-skill-routing.txt" if INSTALLED else ROOT / "assets" / "workflow" / "skill-routing.txt")
BLOCK_BEGIN, BLOCK_END = "<!-- PSE:BEGIN PROTOCOL -->", "<!-- PSE:END PROTOCOL -->"
AGENT_ROLE_SECTION = re.compile(r"(?ms)^## Agent role[ \t]*\n.*?(?=^#{1,2}[ \t]|\Z)")
ADOPTION_SECTION = re.compile(r"(?ms)^## Source/data adoption[ \t]*\n.*?(?=^#{1,2}[ \t]|\Z)")
ADOPTION_DECL = re.compile(r"(?mi)^source/data adoption:[ \t]*(none|zotero|project-data)[ \t]*$")
ADOPTION_VALUES = ("none", "zotero", "project-data")
ADOPTION_POINTER = "Use the source/data adoption recorded in `docs/scientific/CONTEXT.md`."
LEGACY_POINTER_RE = re.compile(
    r"use (?:the installed )?pse(?: skills?)? and read docs/scientific/(?:readme|context)\.md(?: before [^.]+)?\."
)
GLOSSARY_LINK = "Project vocabulary: [GLOSSARY.md](../../GLOSSARY.md)."
MANDATORY = ("README.md", "CONTEXT.md")
OPTIONAL = {
    "formulation": "formulation.md", "methods": "methods.md", "evidence": "evidence.md",
    "decisions": "decisions/README.md", "writing": "writing/STYLE.md", "writing-rules": "writing/RULES.md",
}


class SetupError(RuntimeError):
    pass


def source_commit() -> str:
    identity = ROOT / "pse-source-commit"
    if identity.is_file():
        return identity.read_text(encoding="ascii").strip()
    result = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True, capture_output=True, check=False)
    return result.stdout.strip() if result.returncode == 0 else "unavailable"


def readable_file(path: Path) -> bool:
    if not path.is_file():
        return False
    try:
        with path.open("rb") as stream:
            stream.read(1)
        return True
    except OSError:
        return False


def check_target(path: Path, repo: Path) -> None:
    current = path
    while current != repo and current != current.parent:
        if current.is_symlink():
            raise SetupError(f"setup destination is a symlink: {path}")
        current = current.parent
    if not path.resolve().is_relative_to(repo):
        raise SetupError(f"setup destination escapes the repository: {path}")
    if path.exists() and not path.is_file():
        raise SetupError(f"setup destination is not a file: {path}")


def stored_source_data_adoption(text: str) -> str | None:
    matches = list(ADOPTION_DECL.finditer(text))
    choices = {match.group(1).casefold() for match in matches}
    if len(matches) > 1 or len(choices) > 1:
        raise SetupError("docs/scientific/CONTEXT.md must declare one source/data adoption choice")
    return next(iter(choices), None)


def set_source_data_adoption(text: str, value: str) -> str:
    if value not in ADOPTION_VALUES:
        raise SetupError("source/data adoption must be one of: " + ", ".join(ADOPTION_VALUES))
    text = ADOPTION_DECL.sub("", ADOPTION_SECTION.sub("", text)).strip()
    section = f"## Source/data adoption\n\nsource/data adoption: {value}\n"
    heading = re.search(r"(?m)^## Claim boundaries[ \t]*$", text)
    if heading:
        return text[:heading.start()].rstrip() + f"\n\n{section}\n" + text[heading.start():].lstrip()
    return text.rstrip() + f"\n\n{section}"


def render_protocol(repository_role_value: str, agent_role_value: str, responsibilities: str = "",
                    source_data_adoption: str | None = None) -> str:
    if source_data_adoption is not None and source_data_adoption not in ADOPTION_VALUES:
        raise SetupError("source/data adoption must be one of: " + ", ".join(ADOPTION_VALUES))
    text = PROTOCOL_TEMPLATE.read_text(encoding="utf-8").strip()
    text = text.replace("{agent_role}", agent_role_value).replace("{repository_role}", repository_role_value)
    routes = [line.strip() for line in SKILL_ROUTING.read_text(encoding="utf-8").splitlines() if line.strip()]
    text = text.replace("{skill_routing}", "\n".join(f"- {line}" for line in routes))
    text = (text.replace("{responsibilities}", responsibilities.strip())
            if responsibilities.strip() else text.replace("{responsibilities}\n\n", ""))
    pointer = ADOPTION_POINTER if source_data_adoption not in {None, "none"} else ""
    text = text.replace("{source_data_adoption}", pointer) if pointer else text.replace("\n{source_data_adoption}\n", "")
    return f"{BLOCK_BEGIN}\n{text}\n{BLOCK_END}"


def managed_block(text: str) -> tuple[str | None, str]:
    """Return (existing block or None, status) where status is missing|present|malformed."""
    begins = list(re.finditer(re.escape(BLOCK_BEGIN), text))
    ends = list(re.finditer(re.escape(BLOCK_END), text))
    if not begins and not ends:
        return None, "missing"
    if len(begins) != 1 or len(ends) != 1:
        return None, "malformed"
    begin, end = begins[0], ends[0]
    if end.start() < begin.end():
        return None, "malformed"
    return text[begin.start():end.end()], "present"


def insert_block(before: str, block: str) -> str:
    """Insert the managed block after the title, removing any legacy PSE pointer paragraph."""
    paragraphs = [p for p in before.rstrip().split("\n\n") if p.strip()] if before.strip() else []
    canonical = next(
        p.strip() for p in (ASSETS / "AGENTS.md").read_text(encoding="utf-8").split("\n\n")
        if "MUST use the installed PSE skills" in p
    )
    paragraphs = [
        p for p in paragraphs
        if not (LEGACY_POINTER_RE.fullmatch(" ".join(p.split()).casefold()) or p.strip() == canonical)
    ]
    if paragraphs and re.match(r"#[ \t]", paragraphs[0]) and "\n" not in paragraphs[0].strip():
        paragraphs.insert(1, block)
    else:
        paragraphs.insert(0, block)
    return "\n\n".join(paragraphs) + "\n"


def routing_report(repo: Path, role: str | None = None, agent_role_value: str | None = None,
                   responsibilities: str | None = None, source_data_adoption: str | None = None) -> dict:
    repo = repo.resolve()
    agents = repo / "AGENTS.md"
    if agents.exists() and not agents.is_file():
        raise SetupError(f"root guidance is not a file: {agents}")
    before = agents.read_text(encoding="utf-8") if agents.is_file() else ""
    context = repo / "docs/scientific/CONTEXT.md"
    context_text = context.read_text(encoding="utf-8", errors="replace") if context.is_file() else ""
    declared = agent_role_state(context_text)
    role = role or role_state(context_text)["role"]
    agent_role_value = agent_role_value or declared["role"]
    responsibilities = declared["responsibilities"] if responsibilities is None else responsibilities
    requested_adoption = source_data_adoption
    persisted_adoption = stored_source_data_adoption(context_text)
    source_data_adoption = persisted_adoption if source_data_adoption is None else source_data_adoption
    existing, status = managed_block(before)
    missing = []
    if role is None:
        missing.append("repository role (confirm --role or `repository role:` in docs/scientific/CONTEXT.md)")
    if agent_role_value is None:
        missing.append("agent role (supply --agent-role or `agent role:` in docs/scientific/CONTEXT.md)")
    if len(declared["roles"]) > 1:
        missing.append("one agent role (docs/scientific/CONTEXT.md declares several)")
    rendered_adoption = requested_adoption
    if rendered_adoption is None and existing is not None:
        rendered_adoption = "zotero" if ADOPTION_POINTER in existing.splitlines() else None
    rendered = (render_protocol(role, agent_role_value, responsibilities, rendered_adoption)
                if role and agent_role_value else None)
    action, after = "none", before
    if status == "malformed":
        missing.append("one managed PSE Protocol block (duplicate or unmatched markers need manual reconciliation)")
        action = "manual"
    elif rendered is None:
        if status == "missing":
            missing.append("managed PSE Protocol block")
    elif status == "missing":
        action = "create" if not before else "insert"
        after = insert_block(before or (ASSETS / "AGENTS.md").read_text(encoding="utf-8"), rendered)
    elif existing != rendered:
        action = "regenerate"
        after = before.replace(existing, rendered)
    if status == "present":
        lines = [line.strip() for line in existing.splitlines()[1:-1] if line.strip()]
        if not (len(lines) >= 2 and lines[0].startswith("## ") and lines[1].startswith("**Agent role:**")):
            missing.append("agent role as the first instruction of the managed block")
    block_state = status if status != "present" else (
        "unverified" if rendered is None else "current" if existing == rendered else "stale")
    targets = {f"docs/scientific/{name}": readable_file(repo / "docs/scientific" / name) for name in MANDATORY}
    return {
        "satisfied": not missing and action == "none",
        "missing": missing,
        "action": action,
        "block": block_state,
        "repository_role": role,
        "agent_role": agent_role_value,
        "source_data_adoption": source_data_adoption,
        "targets": targets,
        "proposed": after,
        "diff": "".join(difflib.unified_diff(
            before.splitlines(keepends=True), after.splitlines(keepends=True),
            fromfile="AGENTS.md", tofile="AGENTS.md",
        )),
    }


def canonical_context(text: str, role: str, agent_role_value: str | None = None,
                      responsibilities: str | None = None, source_data_adoption: str | None = None) -> str:
    if role not in ROLE_VALUES:
        raise SetupError("repository role must be analysis or tool")
    if source_data_adoption is not None and source_data_adoption != stored_source_data_adoption(text):
        text = set_source_data_adoption(text, source_data_adoption)
    text = DECLARATION_LINE.sub("", text).strip()
    if agent_role_value:
        declared = agent_role_state(text)
        body = responsibilities if responsibilities is not None else declared["responsibilities"]
        section = (f"## Agent role\n\nagent role: {agent_role_value.strip()}\n"
                   + (f"\n{body.strip()}\n" if body.strip() else ""))
        if AGENT_ROLE_SECTION.search(text):
            text = AGENT_ROLE_SECTION.sub(lambda _: section + "\n", text, count=1).strip()
        else:
            text = AGENT_ROLE_DECLARATION.sub("", text)
            start = re.match(r"#[ \t][^\n]*\n?", text).end() if re.match(r"#[ \t]", text) else 0
            heading = HEADING.search(text, start)
            text = (text[:heading.start()].rstrip() + "\n\n" + section + "\n" + text[heading.start():]
                    if heading else text.rstrip() + "\n\n" + section)
    heading = re.search(r"(?m)^#[^#\n].*$", text)
    if heading:
        text = text[:heading.end()] + f"\n\nrepository role: {role}\n\n" + text[heading.end():].lstrip("\n")
    else:
        text = f"repository role: {role}\n\n{text}" if text else f"repository role: {role}"
    return text.strip() + "\n"


def context_template(role: str | None) -> Path:
    return ASSETS / ("CONTEXT-tool.md" if role == "tool" else "CONTEXT.md")


def plan_reconciliation(repo: Path, role: str | None = None, source_data_adoption: str | None = None,
                        optional: Iterable[str] = ()) -> dict:
    repo = repo.resolve()
    if not repo.is_dir():
        raise SetupError(f"repository does not exist: {repo}")
    if role is not None and role not in ROLE_VALUES:
        raise SetupError("repository role must be analysis or tool")
    if source_data_adoption is not None and source_data_adoption not in ADOPTION_VALUES:
        raise SetupError("source/data adoption must be one of: " + ", ".join(ADOPTION_VALUES))
    selected_optional = list(dict.fromkeys(optional))
    for name in selected_optional:
        if name not in OPTIONAL:
            raise SetupError(f"unknown optional record: {name}")
    target, readme = repo / "docs/scientific/CONTEXT.md", repo / "docs/scientific/README.md"
    existing_context = target.read_text(encoding="utf-8") if target.is_file() else ""
    state = role_state(existing_context)
    selected_role = role or state["role"]
    persisted_adoption = stored_source_data_adoption(existing_context)
    entries = read_glossaries(repo)
    merged = existing_context if target.is_file() else context_template(selected_role).read_text(encoding="utf-8")
    if (repo / "GLOSSARY.md").is_file() and GLOSSARY_LINK not in merged:
        heading = re.search(r"(?m)^## ", merged)
        pos = heading.start() if heading else len(merged)
        merged = merged[:pos].rstrip() + "\n\n" + GLOSSARY_LINK + "\n\n" + merged[pos:]
    if source_data_adoption is not None and source_data_adoption != persisted_adoption:
        merged = set_source_data_adoption(merged, source_data_adoption)
    merged = (canonical_context(merged, selected_role) if selected_role
              else DECLARATION_LINE.sub("", merged).strip() + "\n")
    creates = [
        rel for rel in ("docs/scientific/CONTEXT.md", "docs/scientific/README.md",
                        *(f"docs/scientific/{OPTIONAL[name]}" for name in selected_optional))
        if not (repo / rel).exists()
    ]
    return {
        "schema_version": 2,
        "repository": str(repo),
        "repository_role": selected_role,
        "agent_role": agent_role_state(existing_context)["role"],
        "source_data_adoption": source_data_adoption or persisted_adoption,
        "role_state": state,
        "glossaries": [path.relative_to(repo).as_posix() for path in glossary_paths(repo)],
        "sourceless_terms": list(dict.fromkeys(entry["term"] for entry in entries if not has_source(entry))),
        "optional": selected_optional,
        "creates": creates,
        "merged_context": merged,
    }


def plan_text(plan: dict) -> str:
    lines = [
        f"Reconciliation preview: {plan['repository']}", "",
        f"Repository role: {plan.get('repository_role') or 'unresolved'}",
        f"Agent role: {plan.get('agent_role') or 'missing'}",
    ]
    if plan.get("source_data_adoption") is not None:
        lines.append(f"Source/data adoption: {plan['source_data_adoption']}")
    if plan["glossaries"]:
        lines += ["", "Glossary files read:", *[f"- `{path}`" for path in plan["glossaries"]]]
    if plan["sourceless_terms"]:
        lines += ["", "Sourceless glossary terms:", *[f"- {term}" for term in plan["sourceless_terms"]]]
    lines += ["", "Records to create:", *([f"- `{path}`" for path in plan["creates"]] or ["- none"])]
    lines += ["", "No files were written by this preview."]
    return "\n".join(lines) + "\n"


def apply_reconciliation(repo: Path, plan: dict, role: str, agent_role_value: str | None = None,
                         responsibilities: str | None = None, source_data_adoption: str | None = None) -> dict:
    repo = repo.resolve()
    if role not in ROLE_VALUES:
        raise SetupError("repository role must be analysis or tool")
    if plan.get("repository") != str(repo):
        raise SetupError("reconciliation plan belongs to another repository")
    agents, target_context, target_readme = repo / "AGENTS.md", repo / "docs/scientific/CONTEXT.md", repo / "docs/scientific/README.md"
    optional_targets = [(ASSETS / OPTIONAL[n], repo / "docs/scientific" / OPTIONAL[n]) for n in plan.get("optional", ())]
    for path in (agents, target_context, target_readme, *(target for _, target in optional_targets)):
        check_target(path, repo)
    if agents.is_file() and managed_block(agents.read_text(encoding="utf-8"))[1] == "malformed":
        raise SetupError("root AGENTS.md has duplicate or unmatched PSE Protocol markers; reconcile it manually first")
    base_context = (
        plan["merged_context"]
        if target_context.is_file() or plan.get("repository_role") == role
        else plan_reconciliation(repo, role, source_data_adoption, plan.get("optional", ()))["merged_context"]
    )
    resolved_agent_role = agent_role_value or agent_role_state(base_context)["role"]
    if not resolved_agent_role:
        raise SetupError("agent role is required: supply --agent-role or record `agent role:` in docs/scientific/CONTEXT.md")
    new_context = canonical_context(base_context, role, resolved_agent_role, responsibilities, source_data_adoption)
    target_context.parent.mkdir(parents=True, exist_ok=True)
    if not target_context.is_file() or target_context.read_text(encoding="utf-8") != new_context:
        target_context.write_text(new_context, encoding="utf-8")
    if not target_readme.exists():
        shutil.copyfile(ASSETS / "README.md", target_readme)
    for source, target in optional_targets:
        if not target.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, target)
    report = routing_report(repo, role, source_data_adoption=source_data_adoption)
    if report["action"] != "none":
        agents.write_text(report["proposed"], encoding="utf-8")
    final_routing = routing_report(repo, role)
    if not final_routing["satisfied"] or not all(final_routing["targets"].values()):
        raise SetupError("root guidance or its scientific targets failed verification: " + "; ".join(final_routing["missing"]))
    if repository_role(target_context) != role:
        raise SetupError("reconciliation did not produce the confirmed repository role")
    applied = {**plan, "repository_role": role, "agent_role": resolved_agent_role}
    return {
        "applied": True,
        "repository": str(repo),
        "plan": plan_text(applied).replace("No files were written by this preview.", "Approved plan applied."),
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare or reconcile PSE scientific records and AGENTS.md routing.")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--check-routing", action="store_true")
    parser.add_argument("--status-only", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--reconcile", action="store_true")
    parser.add_argument("--approve", "--apply", dest="approve", action="store_true")
    parser.add_argument("--role", choices=sorted(ROLE_VALUES))
    parser.add_argument("--agent-role", help="confirmed scientific discipline and specialization")
    parser.add_argument("--responsibilities", help="one paragraph of project-specific responsibilities")
    parser.add_argument("--source-data-adoption", choices=ADOPTION_VALUES,
                        help="record none, Zotero-curated sources, or project data adoption")
    parser.add_argument("--optional", default="", help="comma-separated optional records to scaffold if absent")
    args = parser.parse_args()
    if args.status_only:
        if not args.check_routing or args.approve or args.reconcile:
            parser.error("--status-only requires a read-only --check-routing")
        try:
            print(json.dumps({"block": routing_report(args.repo)["block"], "commit": source_commit()}))
            return 0
        except (OSError, SetupError, ValueError):
            return 1
    if not (args.check_routing or args.reconcile):
        parser.error("specify --reconcile or --check-routing")
    if args.approve and args.role is None:
        parser.error("--role is required with --approve/--apply")
    optional = [item for item in args.optional.split(",") if item]
    try:
        plan = plan_reconciliation(args.repo, args.role, args.source_data_adoption, optional)
        if args.approve:
            print(apply_reconciliation(args.repo, plan, args.role, args.agent_role, args.responsibilities,
                                       args.source_data_adoption)["plan"], end="")
        else:
            print(plan_text(plan), end="")
        if args.check_routing:
            report = routing_report(args.repo, args.role, args.agent_role, args.responsibilities, args.source_data_adoption)
            print(f"Routing: {'satisfied' if report['satisfied'] else 'needs reconciliation'}")
            print(f"Managed PSE Protocol block: {report['block']}; agent role: {report['agent_role'] or 'missing'}")
            for item in report["missing"]:
                print(f"missing: {item}")
            for path, present in report["targets"].items():
                print(f"{path}: {'readable' if present else 'missing'}")
            if report["diff"]:
                print(report["diff"], end="")
            return 0 if report["satisfied"] and all(report["targets"].values()) else 1
    except (OSError, SetupError, ValueError) as exc:
        parser.exit(1, f"reconciliation failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
