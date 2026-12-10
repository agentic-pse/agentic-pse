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
import sys
from typing import Iterable

try:
    from .pse_hook_common import (
        ADOPTION_DECL, AGENT_ROLE_DECLARATION, DECLARATION_LINE, HEADING, LEGACY_RECORDS, LLM_DISCLOSURE_RE,
        PROSE_GATE_VALUES, RECORDS, RIGOR_VALUES, ROLE_VALUES, agent_role_state, block_adoption, declaration_pattern,
        find_pr_templates, find_records_dir, glossary_paths, has_source, instruction_block_opted_out,
        legacy_pack_advisory, managed_block,
        markdown_tables, project_settings, read_glossaries, render_protocol, repository_role, resolve_pack_skills,
        role_state, split_csv,
    )
    from .check_analysis_authority import INVENTORY, AuthorityError, load_authority, validate_repository
except ImportError:
    from pse_hook_common import (
        ADOPTION_DECL, AGENT_ROLE_DECLARATION, DECLARATION_LINE, HEADING, LEGACY_RECORDS, LLM_DISCLOSURE_RE,
        PROSE_GATE_VALUES, RECORDS, RIGOR_VALUES, ROLE_VALUES, agent_role_state, block_adoption, declaration_pattern,
        find_pr_templates, find_records_dir, glossary_paths, has_source, instruction_block_opted_out,
        legacy_pack_advisory, managed_block,
        markdown_tables, project_settings, read_glossaries, render_protocol, repository_role, resolve_pack_skills,
        role_state, split_csv,
    )
    from check_analysis_authority import INVENTORY, AuthorityError, load_authority, validate_repository


ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets" / "workflow" / "project"
AGENT_ROLE_SECTION = re.compile(r"(?ms)^## Agent role[ \t]*\n.*?(?=^#{1,2}[ \t]|\Z)")
ADOPTION_SECTION = re.compile(r"(?ms)^## Source/data adoption[ \t]*\n.*?(?=^#{1,2}[ \t]|\Z)")
ADOPTION_VALUES = ("none", "zotero", "project-data")
LEGACY_POINTER_RE = re.compile(
    r"use (?:the installed )?pse(?: skills?)? and read docs/(?:scientific|pse)/(?:readme|context)\.md(?: before [^.]+)?\."
)
RETIRED_ORCHESTRATION_PATTERNS = (
    re.compile(
        r"(?im)(?:(?:\A|(?<=\n\n))[ \t]*[pc]se execution mode:[ \t]*[a-z-]+\.?[ \t]*(?:\n[ \t]*\n|\n|\Z)"
        r"|^[ \t]*[pc]se execution mode:[ \t]*[a-z-]+\.?[ \t]*(?:\n|\Z))"
    ),
    re.compile(
        r"(?im)(?:\A|(?<=\n\n))[ \t]*use\s+native\s+host\s+delegation\s+for\s+bounded\s+independent\s+work\s+when\s+useful\.\s+"
        r"the\s+current\s+task\s+remains\s+accountable\s+for\s+the\s+result\.?[ \t]*(?:\n[ \t]*\n|\n?\Z)"
    ),
)
GLOSSARY_LINK = "Project vocabulary: [GLOSSARY.md](../../GLOSSARY.md)."
MANDATORY = ("README.md", "CONTEXT.md")
OPTIONAL = {
    "formulation": "formulation.md", "methods": "methods.md", "evidence": "evidence.md",
    "decisions": "decisions/README.md", "writing": "writing/STYLE.md",
}
INSTRUCTION_TARGETS = {
    "agents": "AGENTS.md", "claude": "CLAUDE.md", "copilot": ".github/copilot-instructions.md",
    "cursor": ".cursor/rules/pse.mdc", "gemini": "GEMINI.md",
}
POINTER = ("Follow the repository guidance in root `AGENTS.md`, including its PSE Protocol section, "
           "before scientific or engineering work.\n")
POINTER_FILES = {
    "copilot": "# Copilot instructions\n\n" + POINTER,
    "cursor": "---\ndescription: PSE project guidance\nalwaysApply: true\n---\n\n" + POINTER,
    "gemini": "# Gemini instructions\n\n" + POINTER,
}
FOOTPRINTS = ("skills-only", "local", "committed")
SETTING_KEYS = ("pse packs", "pse include skills", "pse exclude skills", "workflow rigor", "prose gate")
CLAUDE_IMPORT_RE = re.compile(r"(?m)^[ \t]*@(?:\./)?AGENTS\.md[ \t]*$")
HOOK_CONFIG_PATHS = (".codex/hooks.json", ".claude/settings.json", ".agents/hooks.json")
MANAGED_EXCLUDE_PATHS = frozenset({
    *INSTRUCTION_TARGETS.values(), RECORDS.as_posix(), LEGACY_RECORDS.as_posix(), *HOOK_CONFIG_PATHS,
})
CONTEXT_PLACEHOLDER_PATTERNS = (
    ("unfilled scientific question stub", re.compile(r"(?i)State the scientific question,\s*intended decision or use")),
    ("unfilled scientific question stub", re.compile(r"(?im)^[ \t]*State the scientific question\b")),
    ("unfilled owners stub", re.compile(r"(?i)Name the accountable owners for the scientific question")),
    ("unfilled source authority stub", re.compile(r"(?i)Name the source hierarchy and exact location of project-approved")),
    ("unfilled claim boundaries stub", re.compile(r"(?i)State supported (?:uses|regimes),\s*excluded phenomena,\s*validity limits")),
    ("unfilled agent role instruction stub", re.compile(r"(?i)Setup records one `agent role: <discipline and specialization>` line here")),
    ("unfilled package scope stub", re.compile(r"(?i)State the package purpose,\s*supported physical or numerical domain")),
    ("unfilled equations stub", re.compile(r"(?i)Name the governing equations,\s*reference states,\s*units,\s*bases")),
    ("unfilled tool owners stub", re.compile(r"(?i)Name the accountable owners for equations,\s*numerical kernels")),
)
PLACEHOLDER_CELL_RE = re.compile(r"(?i)^(?:-+|—+|\.{2,}|<[^>]+>|tbd|todo|n/a|\(none\)|placeholder)$")
RETAINED_RECORDS_HEADING_RE = re.compile(r"(?mi)^#{2,3}[ \t]+Retained source records\b[^\n]*$")
SNAKEMAKE_HEADING_RE = re.compile(r"(?mi)^#{2,3}[ \t]+[^\n]*snakemake[^\n]*$")
SNAKEMAKE_DECL_RE = re.compile(r"(?mi)^[ \t]*snakemake(?:[ \t]+(?:adoption|deferral|workflow))?[ \t]*:[^\n]*$")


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
        raise SetupError("the PSE CONTEXT.md must declare one source/data adoption choice")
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


FENCED_BLOCK_RE = re.compile(r"(?m)(^[ \t]*(?:`{3,}|~{3,})[^\n]*\n[\s\S]*?^[ \t]*(?:`{3,}|~{3,})[ \t]*(?:\n|\Z))")


def strip_retired_orchestration(text: str) -> str:
    """Remove retired execution-mode and native-delegation boilerplate from AGENTS.md."""
    parts = FENCED_BLOCK_RE.split(text)
    for index in range(0, len(parts), 2):
        chunk = parts[index]
        for pattern in RETIRED_ORCHESTRATION_PATTERNS:
            chunk = pattern.sub("", chunk)
        parts[index] = chunk
    cleaned = "".join(parts)
    if cleaned == text:
        return text
    return cleaned.rstrip() + "\n" if cleaned.strip() else ""


def starter_agents(records: Path | str = RECORDS) -> str:
    return (ASSETS / "AGENTS.md").read_text(encoding="utf-8").replace("{records}", Path(records).as_posix())


def is_pointer_paragraph(paragraph: str) -> bool:
    """A legacy PSE pointer, or the starter's pointer paragraph for either records directory."""
    canonical = {
        next(p.strip() for p in starter_agents(records).split("\n\n") if "MUST use the installed PSE skills" in p)
        for records in (RECORDS, LEGACY_RECORDS)
    }
    return bool(LEGACY_POINTER_RE.fullmatch(" ".join(paragraph.split()).casefold()) or paragraph.strip() in canonical)


def insert_block(before: str, block: str) -> str:
    """Insert the managed block after the title, removing any legacy PSE pointer paragraph."""
    paragraphs = [p for p in before.rstrip().split("\n\n") if p.strip()] if before.strip() else []
    paragraphs = [p for p in paragraphs if not is_pointer_paragraph(p)]
    if paragraphs and re.match(r"#[ \t]", paragraphs[0]) and "\n" not in paragraphs[0].strip():
        paragraphs.insert(1, block)
    else:
        paragraphs.insert(0, block)
    return strip_retired_orchestration("\n\n".join(paragraphs) + "\n")


def routing_report(repo: Path, role: str | None = None, agent_role_value: str | None = None,
                   responsibilities: str | None = None, source_data_adoption: str | None = None) -> dict:
    if source_data_adoption is not None and source_data_adoption not in ADOPTION_VALUES:
        raise SetupError("source/data adoption must be one of: " + ", ".join(ADOPTION_VALUES))
    repo = repo.resolve()
    agents = repo / "AGENTS.md"
    if agents.exists() and not agents.is_file():
        raise SetupError(f"root guidance is not a file: {agents}")
    before = agents.read_text(encoding="utf-8") if agents.is_file() else ""
    records = find_records_dir(repo)
    context = repo / records / "CONTEXT.md"
    context_text = context.read_text(encoding="utf-8", errors="replace") if context.is_file() else ""
    settings = project_settings(context_text)
    declared = agent_role_state(context_text)
    role = role or role_state(context_text)["role"]
    agent_role_value = agent_role_value or declared["role"]
    responsibilities = declared["responsibilities"] if responsibilities is None else responsibilities
    requested_adoption = source_data_adoption
    persisted_adoption = stored_source_data_adoption(context_text)
    source_data_adoption = persisted_adoption if source_data_adoption is None else source_data_adoption
    existing, status = managed_block(before)
    opted_out = status == "missing" and instruction_block_opted_out(context_text)
    missing = []
    if role is None:
        missing.append(f"repository role (confirm --role or `repository role:` in {records.as_posix()}/CONTEXT.md)")
    if len(declared["roles"]) > 1:
        missing.append(f"one agent role ({records.as_posix()}/CONTEXT.md declares several)")
    rendered_adoption = requested_adoption
    if rendered_adoption is None:
        if existing is not None:
            rendered_adoption = block_adoption(existing, context_text)
        elif persisted_adoption in ("zotero", "project-data"):
            rendered_adoption = persisted_adoption
    rendered = (render_protocol(role, agent_role_value, responsibilities, rendered_adoption, settings["packs"],
                                settings["include_skills"], settings["exclude_skills"], records.as_posix())
                if role else None)
    action, after = "none", before
    if status == "malformed":
        missing.append("one managed PSE Protocol block (duplicate or unmatched markers need manual reconciliation)")
        action = "manual"
    elif opted_out:
        pass
    elif rendered is None:
        if status == "missing":
            missing.append("managed PSE Protocol block")
    elif status == "missing":
        action = "create" if not before else "insert"
        after = insert_block(before or starter_agents(records), rendered)
    else:
        proposed = strip_retired_orchestration(before.replace(existing, rendered))
        if proposed != before:
            action = "regenerate"
            after = proposed
    if status == "present" and agent_role_value:
        lines = [line.strip() for line in existing.splitlines()[1:-1] if line.strip()]
        if not (len(lines) >= 2 and lines[0].startswith("## ") and lines[1].startswith("**Agent role:**")):
            missing.append("agent role as the first instruction of the managed block")
    block_state = "opted-out" if opted_out else status if status != "present" else (
        "unverified" if rendered is None else "current" if existing == rendered else "stale")
    targets = {f"{records.as_posix()}/{name}": readable_file(repo / records / name) for name in MANDATORY}
    return {
        "satisfied": not missing and action == "none",
        "missing": missing,
        "action": action,
        "block": block_state,
        "repository_role": role,
        "agent_role": agent_role_value,
        "source_data_adoption": source_data_adoption,
        "records_dir": records.as_posix(),
        "settings": settings,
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
        raise SetupError("repository role must be one of: " + ", ".join(sorted(ROLE_VALUES)))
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
    elif (match := AGENT_ROLE_SECTION.search(text)) and AGENT_ROLE_STUB in match[0]:
        text = AGENT_ROLE_SECTION.sub("", text, count=1).strip()  # the agent role is optional; drop its unfilled stub
    heading = re.search(r"(?m)^#[^#\n].*$", text)
    if heading:
        text = text[:heading.end()] + f"\n\nrepository role: {role}\n\n" + text[heading.end():].lstrip("\n")
    else:
        text = f"repository role: {role}\n\n{text}" if text else f"repository role: {role}"
    return text.strip() + "\n"


AGENT_ROLE_STUB = "Setup records one `agent role: <discipline and specialization>` line here"


def context_template(role: str | None, records: Path = RECORDS) -> str:
    text = (ASSETS / ("CONTEXT-tool.md" if role == "tool" else "CONTEXT.md")).read_text(encoding="utf-8")
    return text.replace(f"{RECORDS.as_posix()}/", f"{records.as_posix()}/")


def set_settings(text: str, settings: dict[str, str | None]) -> str:
    """Write each supplied `<key>: <value>` setting under `## PSE settings`; an empty value removes the line."""
    for key in settings:
        text = declaration_pattern(key).sub("", text)
    lines = "".join(f"{key}: {value}\n" for key, value in settings.items() if value)
    if not lines:
        return text
    if match := re.search(r"(?m)^## PSE settings[ \t]*\n+", text):
        return text[:match.end()] + lines + "\n" + text[match.end():].lstrip("\n")
    return text.rstrip() + "\n\n## PSE settings\n\n" + lines


def validate_settings(settings: dict[str, str | None]) -> None:
    if settings.get("workflow rigor") and settings["workflow rigor"] not in RIGOR_VALUES:
        raise SetupError("workflow rigor must be one of: " + ", ".join(RIGOR_VALUES))
    if settings.get("prose gate") and settings["prose gate"] not in PROSE_GATE_VALUES:
        raise SetupError("prose gate must be one of: " + ", ".join(PROSE_GATE_VALUES))
    try:
        resolve_pack_skills(split_csv(settings["pse packs"]) if settings.get("pse packs") else None,
                            split_csv(settings.get("pse include skills")), split_csv(settings.get("pse exclude skills")))
    except ValueError as exc:
        raise SetupError(str(exc)) from exc


def plan_reconciliation(repo: Path, role: str | None = None, source_data_adoption: str | None = None,
                        optional: Iterable[str] = (), settings: dict[str, str | None] | None = None,
                        instruction_targets: Iterable[str] | str | None = None) -> dict:
    repo = repo.resolve()
    if not repo.is_dir():
        raise SetupError(f"repository does not exist: {repo}")
    if role is not None and role not in ROLE_VALUES:
        raise SetupError("repository role must be one of: " + ", ".join(sorted(ROLE_VALUES)))
    settings = dict(settings or {})
    validate_settings(settings)
    if source_data_adoption is not None and source_data_adoption not in ADOPTION_VALUES:
        raise SetupError("source/data adoption must be one of: " + ", ".join(ADOPTION_VALUES))
    selected_optional = list(dict.fromkeys(optional))
    for name in selected_optional:
        if name not in OPTIONAL:
            raise SetupError(f"unknown optional record: {name}")
    records = find_records_dir(repo)
    target = repo / records / "CONTEXT.md"
    existing_context = target.read_text(encoding="utf-8") if target.is_file() else ""
    if not target.is_file():
        settings.setdefault("workflow rigor", "advisory")  # new setups start light; existing ones keep their behavior
    # An omitted choice keeps a recorded `none`; naming any file retracts it.
    if instruction_targets is None:
        wired = [] if instruction_block_opted_out(existing_context) else ["agents"]
    else:
        wired = parse_instruction_targets(instruction_targets)
        if not wired:
            settings["instruction targets"] = "none"
        elif instruction_block_opted_out(existing_context):
            settings["instruction targets"] = ""
    state = role_state(existing_context)
    selected_role = role or state["role"]
    persisted_adoption = stored_source_data_adoption(existing_context)
    entries = read_glossaries(repo)
    merged = existing_context if target.is_file() else context_template(selected_role, records)
    if (repo / "GLOSSARY.md").is_file() and GLOSSARY_LINK not in merged:
        heading = re.search(r"(?m)^## ", merged)
        pos = heading.start() if heading else len(merged)
        merged = merged[:pos].rstrip() + "\n\n" + GLOSSARY_LINK + "\n\n" + merged[pos:]
    if source_data_adoption is not None and source_data_adoption != persisted_adoption:
        merged = set_source_data_adoption(merged, source_data_adoption)
    merged = set_settings(merged, settings)
    merged = (canonical_context(merged, selected_role) if selected_role
              else DECLARATION_LINE.sub("", merged).strip() + "\n")
    merged_settings = project_settings(merged)
    advisory = legacy_pack_advisory(
        merged_settings["packs"], merged_settings["include_skills"], merged_settings["exclude_skills"]
    )
    creates = [
        rel for rel in (f"{records.as_posix()}/CONTEXT.md", f"{records.as_posix()}/README.md",
                        *(f"{records.as_posix()}/{OPTIONAL[name]}" for name in selected_optional))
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
        "records_dir": records.as_posix(),
        "settings": settings,
        "advisories": [advisory] if advisory else [],
        "instruction_targets": wired or ["none"],
        "creates": creates,
        "merged_context": merged,
    }


def plan_text(plan: dict) -> str:
    lines = [
        f"Reconciliation preview: {plan['repository']}", "",
        f"Repository role: {plan.get('repository_role') or 'unresolved'}",
        f"Agent role: {plan.get('agent_role') or 'not set (optional)'}",
    ]
    if plan.get("source_data_adoption") is not None:
        lines.append(f"Source/data adoption: {plan['source_data_adoption']}")
    for key, value in plan.get("settings", {}).items():
        lines.append(f"Setting `{key}`: {value or '(removed)'}")
    for advisory in plan.get("advisories", ()):
        lines.append(advisory)
    if plan["glossaries"]:
        lines += ["", "Glossary files read:", *[f"- `{path}`" for path in plan["glossaries"]]]
    if plan["sourceless_terms"]:
        lines += ["", "Sourceless glossary terms:", *[f"- {term}" for term in plan["sourceless_terms"]]]
    lines += ["", "Records to create:", *([f"- `{path}`" for path in plan["creates"]] or ["- none"])]
    lines += ["", "No files were written by this preview."]
    return "\n".join(lines) + "\n"


def apply_reconciliation(repo: Path, plan: dict, role: str, agent_role_value: str | None = None,
                         responsibilities: str | None = None, source_data_adoption: str | None = None,
                         instruction_targets: Iterable[str] | str | None = None) -> dict:
    repo = repo.resolve()
    if role not in ROLE_VALUES:
        raise SetupError("repository role must be one of: " + ", ".join(sorted(ROLE_VALUES)))
    if plan.get("repository") != str(repo):
        raise SetupError("reconciliation plan belongs to another repository")
    targets = parse_instruction_targets(plan["instruction_targets"] if instruction_targets is None
                                        else instruction_targets)
    records = repo / plan.get("records_dir", RECORDS.as_posix())
    agents, target_context, target_readme = repo / "AGENTS.md", records / "CONTEXT.md", records / "README.md"
    optional_targets = [(ASSETS / OPTIONAL[n], records / OPTIONAL[n]) for n in plan.get("optional", ())]
    pointers = [repo / INSTRUCTION_TARGETS[name] for name in targets if name != "agents"]
    for path in (agents, target_context, target_readme, *(target for _, target in optional_targets), *pointers):
        check_target(path, repo)
    if agents.is_file() and managed_block(agents.read_text(encoding="utf-8"))[1] == "malformed":
        raise SetupError("root AGENTS.md has duplicate or unmatched PSE Protocol markers; reconcile it manually first")
    base_context = (
        plan["merged_context"]
        if target_context.is_file() or plan.get("repository_role") == role
        else plan_reconciliation(repo, role, source_data_adoption, plan.get("optional", ()),
                                 plan.get("settings"))["merged_context"]
    )
    resolved_agent_role = agent_role_value or agent_role_state(base_context)["role"]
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
    if targets:
        report = routing_report(repo, role, source_data_adoption=source_data_adoption)
        if report["action"] != "none":
            agents.write_text(report["proposed"], encoding="utf-8")
    wired = [wire_pointer(repo, name) for name in targets if name != "agents"]
    final_routing = routing_report(repo, role)
    if not all(final_routing["targets"].values()) or (targets and not final_routing["satisfied"]):
        raise SetupError("root guidance or its scientific targets failed verification: " + "; ".join(final_routing["missing"]))
    if repository_role(target_context) != role:
        raise SetupError("reconciliation did not produce the confirmed repository role")
    applied = {**plan, "repository_role": role, "agent_role": resolved_agent_role}
    text = plan_text(applied).replace("No files were written by this preview.", "Approved plan applied.")
    return {
        "applied": True,
        "repository": str(repo),
        "plan": text + "".join(f"Instruction file: {item}\n" for item in wired if item),
    }


def parse_instruction_targets(value: Iterable[str] | str) -> list[str]:
    """Instruction files to wire; every host pointer reads root AGENTS.md, so it always comes along."""
    names = split_csv(value) if isinstance(value, str) else [item for item in value if item]
    if unknown := set(names) - set(INSTRUCTION_TARGETS) - {"none"}:
        raise SetupError("unknown instruction target: " + ", ".join(sorted(unknown)))
    if "none" in names:
        if len(names) > 1:
            raise SetupError("instruction target `none` cannot be combined with others")
        return []
    return list(dict.fromkeys(["agents", *names]))


def wire_pointer(repo: Path, name: str) -> str | None:
    """Create a host instruction file pointing at AGENTS.md, or append the pointer to one that lacks it."""
    path = repo / INSTRUCTION_TARGETS[name]
    text = path.read_text(encoding="utf-8") if path.is_file() else None
    if name == "claude":
        if text is not None and CLAUDE_IMPORT_RE.search(text):
            return None
        addition = "@AGENTS.md\n"
    elif text is not None and "AGENTS.md" in text:
        return None
    else:
        addition = POINTER_FILES[name] if text is None else POINTER
    path.parent.mkdir(parents=True, exist_ok=True)
    if text is None:
        path.write_text(addition, encoding="utf-8")
        return f"created {INSTRUCTION_TARGETS[name]}"
    path.write_text(text.rstrip("\n") + "\n\n" + addition, encoding="utf-8")
    return f"added an AGENTS.md pointer to {INSTRUCTION_TARGETS[name]}"


def _git(repo: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=repo, text=True, capture_output=True, check=False)


def dirty_tracked_files(repo: Path) -> list[str]:
    """Return tracked files with uncommitted edits (staged or unstaged)."""
    result = _git(repo, "status", "--porcelain", "--untracked-files=no")
    if result.returncode != 0:
        return []
    dirty: list[str] = []
    for line in result.stdout.splitlines():
        if not line.strip():
            continue
        entry = line[3:].strip()
        if " -> " in entry:
            entry = entry.split(" -> ", 1)[1].strip()
        if entry:
            dirty.append(entry)
    return dirty


def is_git_tracked(repo: Path, rel_path: str) -> bool:
    return _git(repo, "ls-files", "--error-unmatch", "--", rel_path).returncode == 0


def git_exclude_path(repo: Path) -> Path | None:
    result = _git(repo, "rev-parse", "--git-path", "info/exclude")
    if result.returncode == 0 and result.stdout.strip():
        candidate = Path(result.stdout.strip())
        return candidate if candidate.is_absolute() else (repo / candidate)
    fallback = repo / ".git/info/exclude"
    return fallback if fallback.is_file() else None


def normalize_exclude_entry(line: str) -> str:
    entry = line.strip()
    if not entry or entry.startswith("#"):
        return ""
    while entry.startswith("./"):
        entry = entry[2:]
    return entry.lstrip("/").rstrip("/")


def fork_local_exclude(repo: Path, write: bool, instruction_targets: Iterable[str] = ("agents",)) -> tuple[list[str], list[str]]:
    """Exclude PSE scaffolding in .git/info/exclude so a fork's upstream sees none of it.

    Returns (entries added or to add, tracked paths left to upstream). Setup never edits a tracked
    file in this mode, so tracked records or any instruction file Setup would write stop it before any write.
    """
    repo = repo.resolve()
    exclude = git_exclude_path(repo) if _git(repo, "rev-parse", "--git-dir").returncode == 0 else None
    if exclude is None:
        raise SetupError("--fork-local requires a Git checkout")
    if exclude.is_symlink():
        raise SetupError(f"git exclude target is a symlink: {exclude}")
    records = find_records_dir(repo).as_posix()
    written = [INSTRUCTION_TARGETS[name] for name in parse_instruction_targets(instruction_targets)]
    # CLAUDE.md stays excluded for a local import even when Setup does not write it.
    managed = {records, "CLAUDE.md", *HOOK_CONFIG_PATHS, *written}
    tracked = _git(repo, "ls-files", "--", *sorted(managed)).stdout.split()
    blocking = [path for path in tracked if path in written or path.startswith(records + "/")]
    if blocking:
        raise SetupError("--fork-local will not modify tracked upstream files: " + ", ".join(blocking))
    lines = exclude.read_text(encoding="utf-8").splitlines() if exclude.is_file() else []
    present = {normalize_exclude_entry(line) for line in lines}
    skipped = sorted(p for p in managed if any(t == p or t.startswith(p + "/") for t in tracked))
    added = [f"/{path}" for path in sorted(managed - set(skipped)) if path not in present]
    if write and added:
        exclude.parent.mkdir(parents=True, exist_ok=True)
        prefix = "\n" if lines and lines[-1].strip() else ""
        with exclude.open("a", encoding="utf-8") as stream:
            stream.write(prefix + "# PSE fork-local scaffolding\n" + "".join(f"{entry}\n" for entry in added))
    return added, skipped


def _has_legacy_pointer(text: str) -> bool:
    return any(paragraph.strip() and is_pointer_paragraph(paragraph) for paragraph in text.split("\n\n"))


def _audit_claude_md(repo: Path) -> dict:
    claude = repo / "CLAUDE.md"
    if not claude.is_file():
        return {
            "drift": True,
            "status": "missing",
            "detail": "CLAUDE.md is missing (Claude Code needs `@AGENTS.md` in root CLAUDE.md to load shared guidance automatically).",
        }
    text = claude.read_text(encoding="utf-8", errors="replace")
    if not CLAUDE_IMPORT_RE.search(text):
        return {
            "drift": True,
            "status": "unwired",
            "detail": "CLAUDE.md exists without an `@AGENTS.md` import line.",
        }
    return {"drift": False, "status": "current", "detail": ""}


def _audit_git_exclude(repo: Path) -> dict:
    exclude_path = git_exclude_path(repo)
    agents_tracked = is_git_tracked(repo, "AGENTS.md")
    redundant_tracked_agents: list[str] = []
    duplicate_managed_entries: list[str] = []
    if exclude_path is not None and exclude_path.is_file():
        seen_managed: set[str] = set()
        for line in exclude_path.read_text(encoding="utf-8", errors="replace").splitlines():
            norm = normalize_exclude_entry(line)
            if not norm:
                continue
            if norm == "AGENTS.md" and agents_tracked:
                redundant_tracked_agents.append(line.strip())
            if norm in MANAGED_EXCLUDE_PATHS:
                if norm in seen_managed:
                    duplicate_managed_entries.append(line.strip())
                else:
                    seen_managed.add(norm)
    return {
        "drift": bool(redundant_tracked_agents or duplicate_managed_entries),
        "path": str(exclude_path) if exclude_path and exclude_path.is_file() else None,
        "agents_tracked": agents_tracked,
        "redundant_tracked_agents": redundant_tracked_agents,
        "duplicate_managed_entries": duplicate_managed_entries,
    }


def _is_placeholder_cell(cell: str) -> bool:
    stripped = cell.strip()
    return not stripped or bool(PLACEHOLDER_CELL_RE.fullmatch(stripped))


def _audit_context_stubs(context_text: str) -> dict:
    if not context_text:
        return {
            "drift": False,
            "placeholders": [],
            "empty_glossary_rows": [],
            "duplicated_retained_records": False,
        }
    placeholders: list[str] = []
    for label, pattern in CONTEXT_PLACEHOLDER_PATTERNS:
        if pattern.search(context_text) and label not in placeholders:
            placeholders.append(label)
    empty_glossary_rows: list[str] = []
    for table in markdown_tables(context_text):
        section_lower = table["section"].casefold()
        headers_lower = [h.casefold() for h in table["headers"]]
        is_glossary_table = (
            any(word in section_lower for word in ("glossary", "vocabulary", "terminology", "terms"))
            or (len(headers_lower) >= 2 and headers_lower[0] in {"term", "symbol", "word", "name"})
        )
        for row in table["rows"]:
            cells = row["cells"]
            if not cells:
                continue
            if all(_is_placeholder_cell(cell) for cell in cells) or (
                is_glossary_table and len(cells) >= 2 and _is_placeholder_cell(cells[0])
            ):
                empty_glossary_rows.append(f"line {row['index'] + 1}: {row['text'].strip()}")
    duplicated_retained = False
    retained_match = RETAINED_RECORDS_HEADING_RE.search(context_text)
    if retained_match:
        tail = context_text[retained_match.start():]
        if re.search(r"(?i)CONTEXT\.md|^#[ \t]+Scientific context\b|^repository role:", tail, re.MULTILINE):
            duplicated_retained = True
    return {
        "drift": bool(placeholders or empty_glossary_rows or duplicated_retained),
        "placeholders": placeholders,
        "empty_glossary_rows": empty_glossary_rows,
        "duplicated_retained_records": duplicated_retained,
    }


def _inspect_hook_config(path: Path) -> str:
    """Return 'absent' | 'empty_shell' | 'empty_hooks_with_settings' | 'active_or_other'."""
    if not path.is_file():
        return "absent"
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "active_or_other"
    if data == {} and path.parent.name == ".agents":
        return "empty_shell"  # Antigravity keys hooks by name at the top level
    if not isinstance(data, dict) or "hooks" not in data or data["hooks"] != {}:
        return "active_or_other"
    extra_keys = set(data.keys()) - {"hooks", "description"}
    if not extra_keys and ("description" not in data or isinstance(data["description"], str)):
        return "empty_shell"
    return "empty_hooks_with_settings"


def _audit_hook_shells(repo: Path) -> dict:
    empty_shells: list[str] = []
    empty_with_settings: list[str] = []
    for rel in HOOK_CONFIG_PATHS:
        state = _inspect_hook_config(repo / rel)
        if state == "empty_shell":
            empty_shells.append(rel)
        elif state == "empty_hooks_with_settings":
            empty_with_settings.append(rel)
    return {
        "drift": bool(empty_shells),
        "empty_hook_shells": empty_shells,
        "empty_hooks_with_other_settings": empty_with_settings,
    }


def _audit_obsolete_snakemake(repo: Path, context_text: str) -> dict:
    has_snakefile = (repo / "Snakefile").is_file() or (repo / "workflow/Snakefile").is_file()
    matches: list[str] = []
    if not has_snakefile and context_text:
        for pattern in (SNAKEMAKE_HEADING_RE, SNAKEMAKE_DECL_RE):
            for match in pattern.finditer(context_text):
                snippet = match.group(0).strip()
                if snippet not in matches:
                    matches.append(snippet)
    return {
        "drift": bool(matches),
        "has_snakefile": has_snakefile,
        "matches": matches,
    }


def _audit_analysis_authority(repo: Path) -> dict:
    """Read-only authority findings on the committed tree and tracked study folders under analyses/ it does not list.

    Setup never writes the inventory and never guesses a tier; enrollment happens when a study's result is promoted.
    """
    records = find_records_dir(repo)
    footprint = ("committed" if is_git_tracked(repo, f"{records.as_posix()}/CONTEXT.md")
                 else "local" if (repo / records / "CONTEXT.md").is_file() else "skills-only")
    report = {"drift": False, "footprint": footprint, "enrolled": False, "findings": [], "unenrolled_studies": []}
    try:
        checked = validate_repository(repo, project=repo)
        roots: set[str] = set()
        if checked["enrolled"]:
            try:
                roots = {study["root"] for study in load_authority(repo, project=repo)["studies"].values()}
            except AuthorityError:
                pass  # the findings already say why the inventory cannot be read
    except (OSError, RuntimeError) as exc:
        return {**report, "error": str(exc)}
    head = _git(repo, "rev-parse", "--verify", "--quiet", "HEAD^{commit}")
    tracked = (_git(repo, "ls-tree", "-r", "--name-only", "-z", "HEAD", "--", "analyses").stdout.split("\0")
               if head.returncode == 0 else [])
    root_prefixes = tuple(root.removesuffix("/") + "/" for root in roots)
    folders = {"/".join(name.split("/")[:2]) for name in tracked
               if name.count("/") >= 2 and not name.startswith(root_prefixes)}
    report.update(drift=bool(checked["findings"]), enrolled=checked["enrolled"], findings=checked["findings"],
                  unenrolled_studies=sorted(folder for folder in folders - roots
                                            if not folder.split("/")[1].startswith(("_", "."))))
    return report


def _refresh_next_steps(report: dict, *, applied: bool = False) -> list[str]:
    steps: list[str] = []
    proto = report["agents_protocol"]
    if proto["drift"]:
        if proto["action"] == "manual":
            steps.append("Manually reconcile duplicate or unmatched PSE Protocol markers in root AGENTS.md.")
        elif proto["action"] in ("create", "insert", "regenerate") and not applied:
            steps.append("Run with `--refresh --approve` to regenerate the managed PSE Protocol block in AGENTS.md.")
        elif proto["missing"]:
            steps.append(
                "Resolve missing roles via `--reconcile --approve --role <analysis|tool|hybrid>`: "
                + "; ".join(proto["missing"])
            )
        missing_targets = [path for path, ok in proto["targets"].items() if not ok]
        if missing_targets:
            steps.append(
                "Scaffold missing core scientific record(s) via `--reconcile --approve --role <analysis|tool|hybrid>`: "
                + ", ".join(missing_targets)
            )
    if report["git_exclude"]["drift"] and not applied:
        steps.append("Run with `--refresh --approve` to remove redundant or duplicate managed entries from .git/info/exclude.")
    if report["hook_shells"]["empty_hook_shells"]:
        shells = ", ".join(report["hook_shells"]["empty_hook_shells"])
        steps.append(f"Pass `--refresh --approve --prune-empty-hooks` if approved to remove empty repo-local hook shell(s): {shells}.")
    if report["claude_md"]["drift"]:
        steps.append("Review root CLAUDE.md and add `@AGENTS.md` (preserving existing guidance) for Claude Code automatic loading.")
    if report["context_stubs"]["drift"]:
        steps.append(
            f"Review {report['records_dir']}/CONTEXT.md manually with the investigator to replace unfilled template stubs, "
            "empty glossary rows, or duplicated `Retained source records` blocks (never blindly overwrite user prose)."
        )
    if report["obsolete_snakemake"]["drift"]:
        steps.append(
            f"Review and remove the obsolete Snakemake adoption/deferral boilerplate from {report['records_dir']}/CONTEXT.md "
            "(no Snakefile is present)."
        )
    migration = report["records_migration"]
    if migration["status"] == "ready":
        steps.append("Optionally move the legacy records directory with `--refresh --migrate-records-dir` "
                     "(preview), then `--refresh --migrate-records-dir --approve`.")
    elif migration["status"] == "split-brain":
        steps.append(migration["detail"])
    authority = report["analysis_authority"]
    if authority["drift"]:
        steps.append(f"Resolve the {INVENTORY} findings with the study owner (`check_analysis_authority.py validate`); "
                     "Setup never edits analyses/.")
    if authority["unenrolled_studies"]:
        where = {"committed": "on its next promotion",
                 "local": "only if the repository's owners accept a tracked inventory, since it is visible upstream",
                 "skills-only": "only if the owners later accept a tracked inventory"}[authority["footprint"]]
        steps.append(f"Optionally enroll {', '.join(authority['unenrolled_studies'])} in {INVENTORY} {where}; "
                     "the study owner names each tier.")
    steps.append(f"Run `python3 scripts/workflow/install_pse_hooks.py --diagnose --repo {report['repository']}` to check user-level hook runtime/status-message drift.")
    return steps


def refresh_report(repo: Path) -> dict:
    repo = repo.resolve()
    if not repo.is_dir():
        raise SetupError(f"repository does not exist: {repo}")
    routing = routing_report(repo)
    agents = repo / "AGENTS.md"
    agents_text = agents.read_text(encoding="utf-8", errors="replace") if agents.is_file() else ""
    records = find_records_dir(repo)
    context = repo / records / "CONTEXT.md"
    context_text = context.read_text(encoding="utf-8", errors="replace") if context.is_file() else ""
    agents_protocol = {
        "drift": (not routing["satisfied"]) or (not all(routing["targets"].values())),
        "block": routing["block"],
        "action": routing["action"],
        "satisfied": routing["satisfied"],
        "has_legacy_pointer": _has_legacy_pointer(agents_text),
        "repository_role": routing["repository_role"],
        "agent_role": routing["agent_role"],
        "missing": routing["missing"],
        "targets": routing["targets"],
        "diff": routing["diff"],
    }
    claude_md = ({"drift": False, "status": "opted-out", "detail": ""} if instruction_block_opted_out(context_text)
                 else _audit_claude_md(repo))
    git_exclude = _audit_git_exclude(repo)
    context_stubs = _audit_context_stubs(context_text)
    hook_shells = _audit_hook_shells(repo)
    obsolete_snakemake = _audit_obsolete_snakemake(repo, context_text)
    analysis_authority = _audit_analysis_authority(repo)
    advisory = legacy_pack_advisory(
        routing["settings"]["packs"],
        routing["settings"]["include_skills"],
        routing["settings"]["exclude_skills"],
    )
    report = {
        "mode": "refresh",
        "applied": False,
        "repository": str(repo),
        "source_commit": source_commit(),
        "records_dir": records.as_posix(),
        "records_migration": records_migration_state(repo),
        "dirty_tracked_files": dirty_tracked_files(repo),
        "advisories": [advisory] if advisory else [],
        "has_drift": any((
            agents_protocol["drift"],
            claude_md["drift"],
            git_exclude["drift"],
            context_stubs["drift"],
            hook_shells["drift"],
            obsolete_snakemake["drift"],
            analysis_authority["drift"],
        )),
        "agents_protocol": agents_protocol,
        "claude_md": claude_md,
        "git_exclude": git_exclude,
        "context_stubs": context_stubs,
        "hook_shells": hook_shells,
        "obsolete_snakemake": obsolete_snakemake,
        "analysis_authority": analysis_authority,
    }
    report["next_steps"] = _refresh_next_steps(report, applied=False)
    return report


def _clean_git_exclude(exclude_path: Path, agents_tracked: bool) -> list[str]:
    if exclude_path.is_symlink():
        raise SetupError(f"git exclude target is a symlink: {exclude_path}")
    if not exclude_path.is_file():
        return []
    raw = exclude_path.read_text(encoding="utf-8")
    kept: list[str] = []
    removed: list[str] = []
    seen_managed: set[str] = set()
    for line in raw.splitlines(keepends=True):
        norm = normalize_exclude_entry(line)
        if norm == "AGENTS.md" and agents_tracked:
            removed.append(line.strip())
            continue
        if norm in MANAGED_EXCLUDE_PATHS:
            if norm in seen_managed:
                removed.append(line.strip())
                continue
            seen_managed.add(norm)
        kept.append(line)
    if removed:
        exclude_path.write_text("".join(kept), encoding="utf-8")
    return removed


def apply_refresh(repo: Path, *, allow_dirty: bool = False, prune_empty_hooks: bool = False) -> dict:
    repo = repo.resolve()
    before = refresh_report(repo)
    if before["dirty_tracked_files"] and not allow_dirty:
        dirty_list = ", ".join(before["dirty_tracked_files"])
        raise SetupError(
            f"refusing to apply refresh on a dirty working tree (tracked edits: {dirty_list}); "
            "commit or stash changes, or pass --allow-dirty"
        )
    routing = routing_report(repo)
    agents = repo / "AGENTS.md"
    if routing["action"] == "manual":
        raise SetupError("root AGENTS.md has duplicate or unmatched PSE Protocol markers; reconcile it manually first")
    if routing["action"] in ("create", "insert", "regenerate"):
        check_target(agents, repo)
    exclude_path = Path(before["git_exclude"]["path"]) if before["git_exclude"]["path"] else None
    if before["git_exclude"]["drift"] and exclude_path is not None and exclude_path.is_symlink():
        raise SetupError(f"git exclude target is a symlink: {exclude_path}")
    shells_to_prune = list(before["hook_shells"]["empty_hook_shells"]) if prune_empty_hooks else []
    for rel in shells_to_prune:
        check_target(repo / rel, repo)

    applied_actions: list[str] = []
    if routing["action"] in ("create", "insert", "regenerate"):
        agents.write_text(routing["proposed"], encoding="utf-8")
        applied_actions.append(f"updated AGENTS.md managed PSE Protocol block ({routing['action']})")
    removed_exclude_entries: list[str] = []
    if before["git_exclude"]["drift"] and exclude_path is not None:
        removed_exclude_entries = _clean_git_exclude(exclude_path, before["git_exclude"]["agents_tracked"])
        if removed_exclude_entries:
            applied_actions.append(f"cleaned {len(removed_exclude_entries)} redundant/duplicate entry(ies) from .git/info/exclude")
    pruned_hook_shells: list[str] = []
    for rel in shells_to_prune:
        target = repo / rel
        if _inspect_hook_config(target) == "empty_shell":
            target.unlink()
            pruned_hook_shells.append(rel)
            applied_actions.append(f"removed empty repo-local hook shell: {rel}")

    after = refresh_report(repo)
    next_steps = _refresh_next_steps(after, applied=True)
    after["next_steps"] = next_steps
    routing_ok = after["agents_protocol"]["satisfied"] and all(after["agents_protocol"]["targets"].values())
    return {
        "mode": "refresh",
        "applied": True,
        "repository": str(repo),
        "applied_actions": applied_actions,
        "removed_exclude_entries": removed_exclude_entries,
        "pruned_hook_shells": pruned_hook_shells,
        "advisories": after["advisories"],
        "routing_satisfied": routing_ok,
        "after": after,
        "next_steps": next_steps,
    }


def refresh_text(result: dict) -> str:
    applied = bool(result.get("applied"))
    report = result["after"] if applied else result
    lines = [f"Refresh {'applied' if applied else 'preview'}: {report['repository']}", ""]
    if applied:
        lines.append("Applied mechanical fixes:")
        lines.extend([f"- {item}" for item in result["applied_actions"]] or ["- none"])
        lines.append("")
    dirty = report["dirty_tracked_files"]
    lines.append(f"Tracked Git state: {'dirty (' + ', '.join(dirty) + ')' if dirty else 'clean'}")
    proto = report["agents_protocol"]
    lines.append(
        f"1. AGENTS.md managed block: {proto['block']} "
        f"(action: {proto['action']}; repository role: {proto['repository_role'] or 'missing'}; "
        f"agent role: {proto['agent_role'] or 'missing'})"
    )
    if proto["has_legacy_pointer"]:
        lines.append("   - legacy PSE pointer paragraph detected")
    for item in proto["missing"]:
        lines.append(f"   - missing: {item}")
    for path, ok in proto["targets"].items():
        if not ok:
            lines.append(f"   - missing core record: {path}")
    claude = report["claude_md"]
    lines.append(f"2. CLAUDE.md @AGENTS.md import: {claude['status']}")
    if claude["detail"]:
        lines.append(f"   - {claude['detail']}")
    excl = report["git_exclude"]
    lines.append(f"3. .git/info/exclude: {'drift detected' if excl['drift'] else 'clean'}")
    if excl["redundant_tracked_agents"]:
        lines.append(f"   - tracked AGENTS.md redundantly listed: {', '.join(excl['redundant_tracked_agents'])}")
    if excl["duplicate_managed_entries"]:
        lines.append(f"   - duplicate managed entries: {', '.join(excl['duplicate_managed_entries'])}")
    stubs = report["context_stubs"]
    lines.append(f"4. {report['records_dir']}/CONTEXT.md review items: {'review needed' if stubs['drift'] else 'clean'}")
    for item in stubs["placeholders"]:
        lines.append(f"   - {item}")
    for item in stubs["empty_glossary_rows"]:
        lines.append(f"   - empty glossary/table row ({item})")
    if stubs["duplicated_retained_records"]:
        lines.append("   - duplicated `## Retained source records` block containing nested CONTEXT.md")
    hooks = report["hook_shells"]
    snake = report["obsolete_snakemake"]
    hook_snake_drift = hooks["drift"] or snake["drift"]
    lines.append(f"5. Repo-local hook shells & Snakemake boilerplate: {'drift detected' if hook_snake_drift else 'clean'}")
    for rel in hooks["empty_hook_shells"]:
        lines.append(f"   - empty repo-local hook shell (removable with --prune-empty-hooks): {rel}")
    for rel in hooks["empty_hooks_with_other_settings"]:
        lines.append(f"   - preserved config with empty hooks and other user settings: {rel}")
    for item in snake["matches"]:
        lines.append(f"   - obsolete Snakemake boilerplate (no Snakefile present; review item): {item}")
    authority = report["analysis_authority"]
    state = authority.get("error") or ("enrolled" if authority["enrolled"] else f"not enrolled (no tracked {INVENTORY})")
    lines.append(f"6. Analysis authority: {state}; {len(authority['findings'])} finding(s)")
    for item in authority["findings"]:
        lines.append(f"   - {item['path']}: {item['message']}")
    for folder in authority["unenrolled_studies"]:
        lines.append(f"   - unenrolled study folder (enrollment preview): {folder}")
    migration = report["records_migration"]
    if migration["status"] != "none":
        lines.append(f"7. Records directory: {report['records_dir']} ({migration['detail']})")
    for advisory in report.get("advisories", ()):
        lines += ["", advisory]
    if proto["diff"] and not applied:
        lines += ["", "Proposed AGENTS.md diff:", proto["diff"].rstrip("\n")]
    lines += ["", "Next steps:", *[f"- {step}" for step in result["next_steps"]]]
    if not applied:
        lines += ["", "No files were written by this preview."]
    return "\n".join(lines) + "\n"


def records_migration_state(repo: Path) -> dict:
    """Whether a legacy `docs/scientific/` records directory can move to `docs/pse/`."""
    legacy, current = (repo / LEGACY_RECORDS).is_dir(), (repo / RECORDS).is_dir()
    if legacy and current:
        return {"status": "split-brain", "detail": f"both {RECORDS.as_posix()}/ and {LEGACY_RECORDS.as_posix()}/ "
                f"exist; PSE reads {find_records_dir(repo).as_posix()}/. Merge them by hand, keeping one."}
    if legacy:
        return {"status": "ready", "detail": f"legacy {LEGACY_RECORDS.as_posix()}/ can move to {RECORDS.as_posix()}/"}
    return {"status": "none", "detail": ""}


def legacy_mentions(repo: Path) -> list[str]:
    """Text files still naming the legacy records directory, for the investigator to review; never rewritten."""
    listed = _git(repo, "ls-files", "--cached", "--others", "--exclude-standard")
    names = set(listed.stdout.splitlines()) if listed.returncode == 0 else set()
    names |= {path.relative_to(repo).as_posix() for path in (repo / RECORDS).rglob("*") if path.is_file()}
    found = []
    for name in sorted(names):
        path = repo / name
        try:
            if path.is_file() and not path.is_symlink() and LEGACY_RECORDS.as_posix() + "/" in path.read_text(encoding="utf-8"):
                found.append(name)
        except (OSError, UnicodeDecodeError):
            continue
    return found


def migrate_records_dir(repo: Path, *, apply: bool = False, allow_dirty: bool = False) -> dict:
    """Preview or apply the move of legacy `docs/scientific/` to `docs/pse/`; nothing is deleted."""
    repo = repo.resolve()
    state = records_migration_state(repo)
    legacy = LEGACY_RECORDS.as_posix()
    tracked = _git(repo, "ls-files", "--", legacy).stdout.splitlines() if state["status"] == "ready" else []
    exclude = git_exclude_path(repo) if _git(repo, "rev-parse", "--git-dir").returncode == 0 else None
    exclude_lines = exclude.read_text(encoding="utf-8").splitlines() if exclude and exclude.is_file() else []
    excluded = any(normalize_exclude_entry(line) == legacy for line in exclude_lines)
    result = {"mode": "migrate-records-dir", "applied": False, "repository": str(repo), **state,
              "tracked_files": tracked, "exclude_update": excluded, "actions": [], "mentions": []}
    if state["status"] != "ready" or not apply:
        result["mentions"] = legacy_mentions(repo) if state["status"] == "ready" else []
        return result
    if (dirty := dirty_tracked_files(repo)) and not allow_dirty:
        raise SetupError(f"refusing to move records on a dirty working tree (tracked edits: {', '.join(dirty)}); "
                         "commit or stash changes, or pass --allow-dirty")
    for path in (repo / LEGACY_RECORDS, repo / RECORDS):
        if path.is_symlink() or path.parent.is_symlink():
            raise SetupError(f"records path is a symlink: {path}")
    if exclude is not None and exclude.is_symlink():
        raise SetupError(f"git exclude target is a symlink: {exclude}")
    if tracked:
        moved = _git(repo, "mv", "--", legacy, RECORDS.as_posix())
        if moved.returncode:
            raise SetupError(f"git mv failed: {moved.stderr.strip()}")
        result["actions"].append(f"git mv {legacy} {RECORDS.as_posix()} ({len(tracked)} tracked file(s))")
    if (repo / LEGACY_RECORDS).exists():  # untracked records, or any left behind by git mv
        (repo / RECORDS).mkdir(parents=True, exist_ok=True)
        for item in sorted((repo / LEGACY_RECORDS).iterdir()):
            if (repo / RECORDS / item.name).exists():
                raise SetupError(f"{RECORDS.as_posix()}/{item.name} already exists; move {item} by hand")
            shutil.move(str(item), str(repo / RECORDS / item.name))
        (repo / LEGACY_RECORDS).rmdir()
        result["actions"].append(f"moved untracked records from {legacy}/ to {RECORDS.as_posix()}/")
    if excluded:
        exclude.write_text("".join(f"/{RECORDS.as_posix()}\n" if normalize_exclude_entry(line) == legacy else line + "\n"
                                   for line in exclude_lines), encoding="utf-8")
        result["actions"].append(f"replaced /{legacy} with /{RECORDS.as_posix()} in .git/info/exclude")
    routing = routing_report(repo)
    if routing["action"] == "regenerate":  # the managed block names the records directory
        (repo / "AGENTS.md").write_text(routing["proposed"], encoding="utf-8")
        result["actions"].append("regenerated the AGENTS.md managed PSE Protocol block for the new records path")
    result.update(applied=True, mentions=legacy_mentions(repo), **records_migration_state(repo))
    return result


def migration_text(result: dict) -> str:
    lines = [f"Records migration {'applied' if result['applied'] else 'preview'}: {result['repository']}", ""]
    lines.append(f"Status: {result['status']}" + (f" ({result['detail']})" if result["detail"] else ""))
    if not result["applied"] and result["status"] == "ready":
        lines.append(f"Tracked files moved with git mv: {len(result['tracked_files'])}; other files move on disk.")
        if result["exclude_update"]:
            lines.append(f"The .git/info/exclude entry for {LEGACY_RECORDS.as_posix()} becomes /{RECORDS.as_posix()}.")
    lines.extend(f"- {action}" for action in result["actions"])
    if result["mentions"]:
        lines += ["", f"Files still naming {LEGACY_RECORDS.as_posix()}/ (review by hand; not rewritten):",
                  *[f"- {name}" for name in result["mentions"]]]
    if not result["applied"]:
        lines += ["", "No files were written by this preview."]
    return "\n".join(lines) + "\n"


ECOSYSTEM_ORGS = {"idaes": "IDAES", "prommis": "prommis", "watertap-org": "watertap-org", "project-pareto": "project-pareto"}
STACK_PATTERNS = {
    "idaes": r"\bidaes(?:-pse)?\b", "watertap": r"\bwatertap\b", "prommis": r"\bprommis\b",
    "pyomo": r"\bpyomo\b", "pareto": r"\bproject[-_]pareto\b|\bpareto\b",
}
DEPENDENCY_FILES = ("pyproject.toml", "setup.py", "setup.cfg", "environment.yml", "environment.yaml")
SKILL_HOMES = (".claude/skills", ".codex/skills", ".agents/skills", ".gemini/skills", ".cursor/skills")


def detect(repo: Path) -> dict:
    """Read-only facts that choose a footprint and packs; nothing is written."""
    repo = repo.resolve()
    if not repo.is_dir():
        raise SetupError(f"repository does not exist: {repo}")
    remotes = {}
    for line in _git(repo, "remote", "-v").stdout.splitlines():
        name, url, *_ = line.split() + [""]
        remotes.setdefault(name, url)
    orgs = sorted({label for url in remotes.values() for org, label in ECOSYSTEM_ORGS.items()
                   if re.search(rf"(?i)github\.com[:/]{re.escape(org)}/", url)})
    files = set(_git(repo, "ls-files", "--cached", "--others", "--exclude-standard").stdout.splitlines())
    templates = find_pr_templates(repo)
    disclosure = any(LLM_DISCLOSURE_RE.search((repo / name).read_text(encoding="utf-8", errors="replace"))
                     for name in templates)
    dependency_text = "\n".join((repo / name).read_text(encoding="utf-8", errors="replace")
                                for name in (*DEPENDENCY_FILES, *sorted(p.name for p in repo.glob("requirements*.txt")))
                                if (repo / name).is_file())
    stack = sorted(name for name, pattern in STACK_PATTERNS.items() if re.search(pattern, dependency_text, re.I))
    skills = sorted({path.name for home in (Path.home(), repo) for root in SKILL_HOMES
                     for path in (home / root).glob("prommis-*") if path.is_dir()})
    upstream = bool(orgs) or "upstream" in remotes
    shared = upstream or bool(templates)
    packs = ["core"] + (["idaes"] if orgs or set(stack) - {"pyomo"} else [])
    plugins = ["pse"]
    if any(name.endswith((".tex", ".qmd", ".typ", ".pptx", ".mplstyle")) for name in files):
        plugins.append("pse-visualize")
    if any(name.endswith(".bib") for name in files):
        plugins.append("pse-sources")
    return {
        "repository": str(repo),
        "os": sys.platform,
        "remotes": remotes,
        "ecosystem_orgs": orgs,
        "upstream_remote": upstream,
        "tracks_agents_md": is_git_tracked(repo, "AGENTS.md"),
        "pr_templates": templates,
        "pr_template_llm_disclosure": disclosure,
        "python_stack": stack,
        "notebooks": any(name.endswith(".ipynb") for name in files),
        "latex": any(name.endswith(".tex") for name in files),
        "quarto": any(name.endswith(".qmd") for name in files),
        "records": {RECORDS.as_posix(): (repo / RECORDS).is_dir(), LEGACY_RECORDS.as_posix(): (repo / LEGACY_RECORDS).is_dir()},
        "prommis_skills": skills,
        "analysis_authority": _audit_analysis_authority(repo),
        "recommended_footprint": "skills-only" if shared else "committed",
        "recommended_packs": packs,
        "recommended_plugins": plugins,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare, reconcile, or refresh PSE scientific records and AGENTS.md routing.")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--detect", action="store_true", help="print read-only JSON facts that choose a footprint and packs")
    parser.add_argument("--check-routing", action="store_true")
    parser.add_argument("--status-only", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--reconcile", action="store_true")
    parser.add_argument("--refresh", action="store_true", help="audit or safely refresh an existing PSE repository")
    parser.add_argument("--approve", "--apply", dest="approve", action="store_true")
    parser.add_argument("--allow-dirty", action="store_true", help="allow --refresh --approve on a repo with tracked Git edits")
    parser.add_argument("--prune-empty-hooks", action="store_true",
                        help="with --refresh --approve, remove confirmed empty repo-local hook shells")
    parser.add_argument("--migrate-records-dir", action="store_true",
                        help="with --refresh, preview (or with --approve, apply) moving docs/scientific/ to docs/pse/")
    parser.add_argument("--json", dest="as_json", action="store_true", help="emit machine-readable JSON for --refresh")
    parser.add_argument("--role", choices=sorted(ROLE_VALUES))
    parser.add_argument("--agent-role", help="confirmed scientific discipline and specialization")
    parser.add_argument("--responsibilities", help="one paragraph of project-specific responsibilities")
    parser.add_argument("--source-data-adoption", choices=ADOPTION_VALUES,
                        help="record none, Zotero-curated sources, or project data adoption")
    parser.add_argument("--optional", default="", help="comma-separated optional records to scaffold if absent")
    parser.add_argument("--footprint", choices=FOOTPRINTS,
                        help="skills-only writes nothing; local keeps records out of Git; committed tracks them")
    parser.add_argument("--fork-local", action="store_true", help="the same as --footprint local")
    parser.add_argument("--instruction-targets",
                        help="comma-separated: agents (default), claude, copilot, cursor, gemini, or none "
                             "(recorded in CONTEXT.md)")
    parser.add_argument("--packs", help="comma-separated PSE packs recorded as `pse packs:` (empty removes the line)")
    parser.add_argument("--include-skills", help="comma-separated skills added beyond the packs")
    parser.add_argument("--exclude-skills", help="comma-separated skills removed from the packs")
    parser.add_argument("--workflow-rigor", choices=RIGOR_VALUES)
    parser.add_argument("--prose-gate", choices=PROSE_GATE_VALUES)
    args = parser.parse_args()
    if args.detect:
        try:
            print(json.dumps(detect(args.repo), indent=2))
            return 0
        except (OSError, SetupError) as exc:
            parser.exit(1, f"detect failed: {exc}\n")
    if args.fork_local:
        if args.footprint not in (None, "local"):
            parser.error("--fork-local is --footprint local")
        args.footprint = "local"
    settings = {key: value for key, value in zip(SETTING_KEYS, (
        args.packs, args.include_skills, args.exclude_skills, args.workflow_rigor, args.prose_gate)) if value is not None}
    if args.status_only:
        if not args.check_routing or args.approve or args.reconcile or args.refresh:
            parser.error("--status-only requires a read-only --check-routing")
        try:
            print(json.dumps({"block": routing_report(args.repo)["block"], "commit": source_commit()}))
            return 0
        except (OSError, SetupError, ValueError):
            return 1
    if args.refresh and args.reconcile:
        parser.error("--refresh and --reconcile cannot be combined")
    if args.refresh and any((args.role, args.agent_role, args.responsibilities, args.source_data_adoption, args.optional,
                             settings)):
        parser.error("--role, --agent-role, --responsibilities, --source-data-adoption, --optional, and PSE settings "
                     "belong to --reconcile, not --refresh")
    if args.footprint and not args.reconcile:
        parser.error("--footprint and --fork-local require --reconcile")
    if args.migrate_records_dir and not args.refresh:
        parser.error("--migrate-records-dir requires --refresh")
    if (args.allow_dirty or args.prune_empty_hooks or args.as_json) and not args.refresh:
        parser.error("--allow-dirty, --prune-empty-hooks, and --json require --refresh")
    if not (args.check_routing or args.reconcile or args.refresh):
        parser.error("specify --reconcile, --check-routing, or --refresh")
    if args.refresh and args.migrate_records_dir:
        try:
            result = migrate_records_dir(args.repo, apply=args.approve, allow_dirty=args.allow_dirty)
            print(json.dumps(result, indent=2) if args.as_json else migration_text(result), end="\n" if args.as_json else "")
            return 0 if result["status"] != "split-brain" else 1
        except (OSError, SetupError, ValueError) as exc:
            parser.exit(1, f"records migration failed: {exc}\n")
    if args.refresh:
        try:
            if args.approve:
                result = apply_refresh(
                    args.repo,
                    allow_dirty=args.allow_dirty, prune_empty_hooks=args.prune_empty_hooks,
                )
            else:
                result = refresh_report(args.repo)
            if args.as_json:
                print(json.dumps(result, indent=2))
            else:
                print(refresh_text(result), end="")
            if args.check_routing:
                final_proto = (result["after"] if args.approve else result)["agents_protocol"]
                return 0 if final_proto["satisfied"] and all(final_proto["targets"].values()) else 1
            return 0
        except (OSError, SetupError, ValueError) as exc:
            parser.exit(1, f"refresh failed: {exc}\n")
    if args.footprint == "skills-only":
        # Skills-only never writes and never deletes: records already present stay for a later footprint.
        records = find_records_dir(args.repo.resolve())
        kept = f"; existing records under {records.as_posix()}/ are kept" if (args.repo / records).is_dir() else ""
        print(f"Footprint skills-only: no repository file or .git/info/exclude entry is written{kept}. "
              "Toggle installed skills with install.py --layout flat --packs <list>.")
        return 0
    if args.approve and args.role is None:
        parser.error("--role is required with --approve/--apply")
    optional = [item for item in args.optional.split(",") if item]
    try:
        plan = plan_reconciliation(args.repo, args.role, args.source_data_adoption, optional, settings,
                                   args.instruction_targets)
        if args.footprint == "local":
            # Exclude before any record exists, so no PSE file ever appears in git status.
            added, skipped = fork_local_exclude(args.repo, write=args.approve, instruction_targets=plan["instruction_targets"])
            verb = "Added" if args.approve else "Would add"
            print(f"Fork-local: {verb} to .git/info/exclude: {', '.join(added) or 'nothing (already excluded)'}")
            if skipped:
                print(f"Fork-local: tracked upstream, left unchanged and not excluded: {', '.join(skipped)}")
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
