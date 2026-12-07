#!/usr/bin/env python3
"""Prepare or reconcile the root scientific-records layout and AGENTS.md PSE Protocol block."""

from __future__ import annotations

import argparse
import difflib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Iterable

try:
    from .pse_hook_common import (
        AGENT_ROLE_DECLARATION, DECLARATION_LINE, HEADING, ROLE_VALUES,
        agent_role_state, glossary_paths, has_source, markdown_tables,
        read_glossaries, repository_role, role_state,
    )
except ImportError:
    from pse_hook_common import (
        AGENT_ROLE_DECLARATION, DECLARATION_LINE, HEADING, ROLE_VALUES,
        agent_role_state, glossary_paths, has_source, markdown_tables,
        read_glossaries, repository_role, role_state,
    )


ROOT = Path(__file__).resolve().parents[2]
ASSETS = ROOT / "assets" / "workflow" / "project"
PROTOCOL_TEMPLATE = ROOT / "assets" / "workflow" / "protocol.md"
SKILL_ROUTING = ROOT / "assets" / "workflow" / "skill-routing.txt"
ROLE_MODELS_TEMPLATE = ROOT / "assets" / "workflow" / "role-models.json"
ROLE_MODELS_LINK = ".agents/role-models.json"
ROLE_PROFILE = Path(".agents/role-profiles/pse.json")  # relative to the user's home
BLOCK_BEGIN, BLOCK_END = "<!-- PSE:BEGIN PROTOCOL -->", "<!-- PSE:END PROTOCOL -->"
# CSE is the plugin's former name; its blocks are replaced in place.
BLOCK_MARKER = re.compile(r"<!-- (PSE|CSE):(BEGIN|END) PROTOCOL -->")
AGENT_ROLE_SECTION = re.compile(r"(?ms)^## Agent role[ \t]*\n.*?(?=^#{1,2}[ \t]|\Z)")
ADOPTION_SECTION = re.compile(r"(?ms)^## Source/data adoption[ \t]*\n.*?(?=^#{1,2}[ \t]|\Z)")
ADOPTION_DECL = re.compile(r"(?mi)^source/data adoption:[ \t]*(none|zotero|project-data)[ \t]*$")
ADOPTION_VALUES = ("none", "zotero", "project-data")
ADOPTION_POINTER = "Use the source/data adoption recorded in `docs/scientific/CONTEXT.md`."
LEGACY_POINTER_RE = re.compile(
    r"use (?:the installed )?pse(?: skills?)? and read docs/scientific/(?:readme|context)\.md(?: before [^.]+)?\."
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
    "decisions": "decisions/README.md", "writing": "writing/STYLE.md", "writing-rules": "writing/RULES.md",
}
CLAUDE_IMPORT_RE = re.compile(r"(?m)^[ \t]*@(?:\./)?AGENTS\.md[ \t]*$")
MANAGED_EXCLUDE_PATHS = frozenset({
    "AGENTS.md", "CLAUDE.md", "docs/scientific", ".codex/hooks.json", ".claude/settings.json",
    ".agents/hooks.json", ROLE_MODELS_LINK,
})
HOOK_CONFIG_PATHS = (".codex/hooks.json", ".claude/settings.json", ".agents/hooks.json")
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
    """Return (existing PSE or legacy CSE block or None, status) where status is missing|present|malformed."""
    markers = list(BLOCK_MARKER.finditer(text))
    if not markers:
        return None, "missing"
    if [m.groups() for m in markers] not in ([(name, "BEGIN"), (name, "END")] for name in ("PSE", "CSE")):
        return None, "malformed"
    return text[markers[0].start():markers[1].end()], "present"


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
    return strip_retired_orchestration("\n\n".join(paragraphs) + "\n")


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
    if rendered_adoption is None:
        if existing is not None:
            rendered_adoption = "zotero" if ADOPTION_POINTER in existing.splitlines() else None
        elif persisted_adoption in ("zotero", "project-data"):
            rendered_adoption = persisted_adoption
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
    else:
        proposed = strip_retired_orchestration(before.replace(existing, rendered))
        if proposed != before:
            action = "regenerate"
            after = proposed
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
        "role_models": role_models_state(repo),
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
    lines += ["", *role_models_text(plan["role_models"])]
    if plan.get("role_models_actions"):
        lines += [f"- {action}" for action in plan["role_models_actions"]]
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
    actions = ensure_role_models_link(repo)
    applied = {**plan, "repository_role": role, "agent_role": resolved_agent_role,
               "role_models": role_models_state(repo), "role_models_actions": actions}
    return {
        "applied": True,
        "repository": str(repo),
        "plan": plan_text(applied).replace("No files were written by this preview.", "Approved plan applied."),
    }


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


def role_models_state(repo: Path, home: Path | None = None) -> dict:
    """Report the repo's `.agents/role-models.json` link to the user's PSE role profile."""
    profile = (Path.home() if home is None else home) / ROLE_PROFILE
    link = repo / ROLE_MODELS_LINK
    profile_state = ("present" if profile.is_file() else "missing"
                     if not (profile.exists() or profile.is_symlink()) else "unusable")
    target = None
    if link.parent.is_symlink() or (link.parent.exists() and not link.parent.is_dir()):
        status = "blocked"
    elif link.is_symlink():
        target = os.readlink(link)
        ours = os.path.realpath(link.parent / target) == os.path.realpath(profile)
        status = "broken" if not link.exists() else "linked" if ours else "foreign"
    else:
        status = "standalone" if link.exists() else "missing"
    top = _git(repo, "rev-parse", "--show-toplevel")
    excluded = tracked = None
    if top.returncode == 0 and top.stdout.strip():
        tracked = is_git_tracked(repo, ROLE_MODELS_LINK)
        excluded = _git(repo, "check-ignore", "-q", "--no-index", "--", ROLE_MODELS_LINK).returncode == 0
    return {
        "status": status, "target": target, "profile": str(profile), "profile_state": profile_state,
        "excluded": excluded, "tracked": tracked,
        "drift": status in ("missing", "broken", "foreign") or profile_state == "missing"
                 or (excluded is False and not tracked),
    }


def role_models_text(state: dict) -> list[str]:
    notes = {
        "linked": "linked to the PSE role profile",
        "missing": "missing; `--approve` links it to the PSE role profile",
        "broken": "broken symlink; `--approve` repairs it",
        "foreign": f"links to {state['target']}, not the PSE role profile; `--approve` relinks it",
        "standalone": "standalone file preserved; Setup leaves it unlinked",
        "blocked": ".agents is a symlink or not a directory; link it manually",
    }
    lines = [f"Role models ({ROLE_MODELS_LINK}): {state['status']} ({notes[state['status']]})"]
    if state["profile_state"] == "missing":
        lines.append(f"- PSE role profile missing: {state['profile']}; `--approve` seeds the bundled default")
    elif state["profile_state"] == "unusable":
        lines.append(f"- PSE role profile is not a readable file: {state['profile']}; fix it manually")
    if state["excluded"] is False and not state["tracked"]:
        lines.append(f"- {ROLE_MODELS_LINK} is not Git-ignored; `--approve` adds it to .git/info/exclude")
    return lines


def ensure_role_models_link(repo: Path, home: Path | None = None) -> list[str]:
    """Seed the user's PSE role profile if absent, link the repo to it, and keep the link untracked."""
    state = role_models_state(repo, home)
    profile, link, actions = Path(state["profile"]), repo / ROLE_MODELS_LINK, []
    if state["profile_state"] == "missing":
        profile.parent.mkdir(parents=True, exist_ok=True)
        with profile.open("xb") as stream:  # never overwrite a user profile
            stream.write(ROLE_MODELS_TEMPLATE.read_bytes())
        actions.append(f"seeded PSE role profile {profile} from the bundled default")
    if state["status"] in ("missing", "broken", "foreign"):
        if state["status"] != "missing":
            link.unlink()
        link.parent.mkdir(exist_ok=True)
        link.symlink_to(profile)
        actions.append(f"linked {ROLE_MODELS_LINK} -> {profile} ({state['status']})")
    if state["excluded"] is False and not state["tracked"]:
        exclude = git_exclude_path(repo)
        top = Path(_git(repo, "rev-parse", "--show-toplevel").stdout.strip()).resolve()
        entry = "/" + (repo / ROLE_MODELS_LINK).relative_to(top).as_posix()
        if exclude is None or exclude.is_symlink():
            actions.append(f"skipped Git exclude for {ROLE_MODELS_LINK}: exclude file is missing or a symlink")
        else:
            exclude.parent.mkdir(parents=True, exist_ok=True)
            text = exclude.read_text(encoding="utf-8") if exclude.is_file() else ""
            exclude.write_text(text + ("\n" if text and not text.endswith("\n") else "") + entry + "\n",
                               encoding="utf-8")
            actions.append(f"added {entry} to .git/info/exclude")
    return actions


def _has_legacy_pointer(text: str) -> bool:
    if not text.strip():
        return False
    canonical = next(
        p.strip() for p in (ASSETS / "AGENTS.md").read_text(encoding="utf-8").split("\n\n")
        if "MUST use the installed PSE skills" in p
    )
    for paragraph in text.split("\n\n"):
        stripped = paragraph.strip()
        if stripped and (LEGACY_POINTER_RE.fullmatch(" ".join(stripped.split()).casefold()) or stripped == canonical):
            return True
    return False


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
                "Resolve missing roles via `--reconcile --approve --role <analysis|tool> --agent-role \"<role>\"`: "
                + "; ".join(proto["missing"])
            )
        missing_targets = [path for path, ok in proto["targets"].items() if not ok]
        if missing_targets:
            steps.append(
                "Scaffold missing core scientific record(s) via `--reconcile --approve --role <analysis|tool>`: "
                + ", ".join(missing_targets)
            )
    if report["role_models"]["drift"] and not applied:
        steps.append(f"Run with `--refresh --approve` to seed the PSE role profile and link {ROLE_MODELS_LINK} to it.")
    if report["git_exclude"]["drift"] and not applied:
        steps.append("Run with `--refresh --approve` to remove redundant or duplicate managed entries from .git/info/exclude.")
    if report["hook_shells"]["empty_hook_shells"]:
        shells = ", ".join(report["hook_shells"]["empty_hook_shells"])
        steps.append(f"Pass `--refresh --approve --prune-empty-hooks` if approved to remove empty repo-local hook shell(s): {shells}.")
    if report["claude_md"]["drift"]:
        steps.append("Review root CLAUDE.md and add `@AGENTS.md` (preserving existing guidance) for Claude Code automatic loading.")
    if report["context_stubs"]["drift"]:
        steps.append(
            "Review docs/scientific/CONTEXT.md manually with the investigator to replace unfilled template stubs, "
            "empty glossary rows, or duplicated `Retained source records` blocks (never blindly overwrite user prose)."
        )
    if report["obsolete_snakemake"]["drift"]:
        steps.append(
            "Review and remove the obsolete Snakemake adoption/deferral boilerplate from docs/scientific/CONTEXT.md "
            "(no Snakefile is present)."
        )
    steps.append(f"Run `python3 scripts/workflow/install_pse_hooks.py --diagnose --repo {report['repository']}` to check user-level hook runtime/status-message drift.")
    return steps


def refresh_report(repo: Path) -> dict:
    repo = repo.resolve()
    if not repo.is_dir():
        raise SetupError(f"repository does not exist: {repo}")
    routing = routing_report(repo)
    agents = repo / "AGENTS.md"
    agents_text = agents.read_text(encoding="utf-8", errors="replace") if agents.is_file() else ""
    context = repo / "docs/scientific/CONTEXT.md"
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
    claude_md = _audit_claude_md(repo)
    git_exclude = _audit_git_exclude(repo)
    context_stubs = _audit_context_stubs(context_text)
    hook_shells = _audit_hook_shells(repo)
    obsolete_snakemake = _audit_obsolete_snakemake(repo, context_text)
    role_models = role_models_state(repo)
    report = {
        "mode": "refresh",
        "applied": False,
        "repository": str(repo),
        "source_commit": source_commit(),
        "dirty_tracked_files": dirty_tracked_files(repo),
        "has_drift": any((
            agents_protocol["drift"],
            claude_md["drift"],
            git_exclude["drift"],
            context_stubs["drift"],
            hook_shells["drift"],
            obsolete_snakemake["drift"],
            role_models["drift"],
        )),
        "agents_protocol": agents_protocol,
        "claude_md": claude_md,
        "git_exclude": git_exclude,
        "context_stubs": context_stubs,
        "hook_shells": hook_shells,
        "obsolete_snakemake": obsolete_snakemake,
        "role_models": role_models,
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
    applied_actions += ensure_role_models_link(repo)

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
    lines.append(f"4. docs/scientific/CONTEXT.md review items: {'review needed' if stubs['drift'] else 'clean'}")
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
    role_lines = role_models_text(report["role_models"])
    lines += [f"6. {role_lines[0]}", *(f"   {line}" for line in role_lines[1:])]
    if proto["diff"] and not applied:
        lines += ["", "Proposed AGENTS.md diff:", proto["diff"].rstrip("\n")]
    lines += ["", "Next steps:", *[f"- {step}" for step in result["next_steps"]]]
    if not applied:
        lines += ["", "No files were written by this preview."]
    return "\n".join(lines) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description="Prepare, reconcile, or refresh PSE scientific records and AGENTS.md routing.")
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--check-routing", action="store_true")
    parser.add_argument("--status-only", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument("--reconcile", action="store_true")
    parser.add_argument("--refresh", action="store_true", help="audit or safely refresh an existing PSE repository")
    parser.add_argument("--approve", "--apply", dest="approve", action="store_true")
    parser.add_argument("--allow-dirty", action="store_true", help="allow --refresh --approve on a repo with tracked Git edits")
    parser.add_argument("--prune-empty-hooks", action="store_true",
                        help="with --refresh --approve, remove confirmed empty repo-local hook shells")
    parser.add_argument("--json", dest="as_json", action="store_true", help="emit machine-readable JSON for --refresh")
    parser.add_argument("--role", choices=sorted(ROLE_VALUES))
    parser.add_argument("--agent-role", help="confirmed scientific discipline and specialization")
    parser.add_argument("--responsibilities", help="one paragraph of project-specific responsibilities")
    parser.add_argument("--source-data-adoption", choices=ADOPTION_VALUES,
                        help="record none, Zotero-curated sources, or project data adoption")
    parser.add_argument("--optional", default="", help="comma-separated optional records to scaffold if absent")
    args = parser.parse_args()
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
    if args.refresh and any((args.role, args.agent_role, args.responsibilities, args.source_data_adoption, args.optional)):
        parser.error("--role, --agent-role, --responsibilities, --source-data-adoption, and --optional belong to --reconcile, not --refresh")
    if (args.allow_dirty or args.prune_empty_hooks or args.as_json) and not args.refresh:
        parser.error("--allow-dirty, --prune-empty-hooks, and --json require --refresh")
    if not (args.check_routing or args.reconcile or args.refresh):
        parser.error("specify --reconcile, --check-routing, or --refresh")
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
            print("\n".join(role_models_text(role_models_state(args.repo.resolve()))))
            if report["diff"]:
                print(report["diff"], end="")
            return 0 if report["satisfied"] and all(report["targets"].values()) else 1
    except (OSError, SetupError, ValueError) as exc:
        parser.exit(1, f"reconciliation failed: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
