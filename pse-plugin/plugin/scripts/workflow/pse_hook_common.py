"""Shared PSE hook project discovery and managed AGENTS.md block rendering."""

import json
from pathlib import Path
import re
from typing import TypedDict


CONTEXT = Path("docs/pse/CONTEXT.md")
LEGACY_CONTEXT = Path("docs/scientific/CONTEXT.md")
CONTEXT_PATHS = (CONTEXT, LEGACY_CONTEXT)  # canonical first; repositories set up before the rename keep working
RECORDS, LEGACY_RECORDS = CONTEXT.parent, LEGACY_CONTEXT.parent
ROLE_VALUES = {"analysis", "tool", "hybrid"}
ROLE_DECLARATION = re.compile(r"(?im)^[ \t]*repository[ \t]+role[ \t]*:[ \t]*([^\r\n]*?)[ \t]*$")
LEGACY_DECLARATION = re.compile(r"(?im)^[ \t]*default[ \t]+deliverable[ \t]*:[ \t]*([^\r\n]*?)[ \t]*$")
DECLARATION_LINE = re.compile(
    r"(?im)^[ \t]*(?:repository[ \t]+role|default[ \t]+deliverable)"
    r"[ \t]*:[ \t]*[^\r\n]*(?:\r?\n|$)"
)
PR_TEMPLATES = (
    ".github/PULL_REQUEST_TEMPLATE.md",
    ".github/pull_request_template.md",
    "PULL_REQUEST_TEMPLATE.md",
    "pull_request_template.md",
    "docs/PULL_REQUEST_TEMPLATE.md",
    "docs/pull_request_template.md",
)
PR_TEMPLATE_DIR = Path(".github/PULL_REQUEST_TEMPLATE")
LLM_DISCLOSURE_RE = re.compile(
    r"(?i)\b(?:LLMs?|large language models?|generative AI|artificial intelligence|AI[- ](?:assist\w*|tools?|generated))\b|\bAI\b"
)


def find_pr_templates(root: Path, tracked: list[str] | set[str] | None = None) -> list[str]:
    """Return repository-relative POSIX paths to all GitHub PR template files."""
    if tracked is not None:
        tracked_set = set(tracked)
        found = [name for name in PR_TEMPLATES if name in tracked_set]
        prefix = PR_TEMPLATE_DIR.as_posix() + "/"
        found.extend(
            sorted(
                path for path in tracked_set
                if path.startswith(prefix) and "/" not in path[len(prefix):] and path.endswith(".md")
            )
        )
        return found
    found = [name for name in PR_TEMPLATES if (root / name).is_file()]
    template_dir = root / PR_TEMPLATE_DIR
    if template_dir.is_dir():
        found.extend(sorted(path.relative_to(root).as_posix() for path in template_dir.glob("*.md") if path.is_file()))
    return found


class RoleState(TypedDict):
    role: str | None
    roles: list[str]
    legacy: list[str]


def role_state(text: str) -> RoleState:
    roles = [match.group(1) for match in ROLE_DECLARATION.finditer(text)]
    legacy = [match.group(1) for match in LEGACY_DECLARATION.finditer(text)]
    role = roles[0] if len(roles) == 1 and roles[0] in ROLE_VALUES and not legacy else None
    return {"role": role, "roles": roles, "legacy": legacy}


def repository_role(context: Path) -> str | None:
    """Return the sole confirmed repository role, or None if unresolved."""
    return role_state(context.read_text(encoding="utf-8"))["role"]


def find_records_dir(root: Path) -> Path:
    """The repository-relative records directory: `docs/pse`, else a legacy `docs/scientific`, else `docs/pse`."""
    for context in CONTEXT_PATHS:
        if (root / context).is_file():
            return context.parent
    return next((records for records in (RECORDS, LEGACY_RECORDS) if (root / records).is_dir()), RECORDS)


def context_root(context: Path) -> Path:
    """The project root owning a context file found by `nearest_context`."""
    match = next((item for item in CONTEXT_PATHS if context.as_posix().endswith("/" + item.as_posix())), CONTEXT)
    return context.parents[len(match.parts) - 1]


def nearest_context(start: Path, boundary: Path) -> Path | None:
    """Return the nearest PSE context at or above start, stopping at boundary."""
    start = start.resolve()
    boundary = boundary.resolve()
    try:
        start.relative_to(boundary)
    except ValueError:
        return None
    for directory in (start, *start.parents):
        for context in CONTEXT_PATHS:
            if (directory / context).is_file():
                return directory / context
        if directory == boundary:
            break
    return None


def declaration_pattern(key: str) -> re.Pattern:
    """One whole `<key>: <value>` line, its value in group 1."""
    words = r"[ \t]+".join(map(re.escape, key.split()))
    return re.compile(r"(?im)^[ \t]*" + words + r"[ \t]*:[ \t]*([^\r\n]*?)[ \t]*(?:\r?\n|\Z)")


def declared_value(text: str, key: str) -> str | None:
    """The value of the last `<key>: <value>` line in CONTEXT.md, or None when undeclared."""
    values = [value.strip().strip("`") for value in declaration_pattern(key).findall(text)]
    return values[-1].casefold() if values and values[-1] else None


def instruction_block_opted_out(text: str) -> bool:
    """Setup recorded `instruction targets: none`, so an absent AGENTS.md block is the investigator's choice."""
    return declared_value(text, "instruction targets") == "none"


def split_csv(value: str | None) -> list[str]:
    return [item.strip() for item in (value or "").split(",") if item.strip()]


class Settings(TypedDict):
    packs: list[str] | None
    include_skills: list[str]
    exclude_skills: list[str]
    workflow_rigor: str | None
    prose_gate: str


RIGOR_VALUES = ("advisory", "gated")
PROSE_GATE_VALUES = ("off", "advisory", "block")


def project_settings(text: str) -> Settings:
    """Optional CONTEXT.md settings; every undeclared value keeps the pre-pack behavior of earlier repositories."""
    packs = declared_value(text, "pse packs")
    include, exclude = split_csv(declared_value(text, "pse include skills")), split_csv(declared_value(text, "pse exclude skills"))
    packs = split_csv(packs) if packs is not None else None
    rigor = declared_value(text, "workflow rigor")
    gate = declared_value(text, "prose gate")
    if rigor is not None and rigor not in RIGOR_VALUES:
        raise ValueError(f"workflow rigor must be one of: {', '.join(RIGOR_VALUES)}")
    if gate is not None and gate not in PROSE_GATE_VALUES:
        raise ValueError(f"prose gate must be one of: {', '.join(PROSE_GATE_VALUES)}")
    # Prose blocks by default only where writing skills are on, which includes every undeclared repository.
    gate = gate or ("block" if "write" in resolve_pack_skills(packs, include, exclude) else "off")
    return {"packs": packs, "include_skills": include, "exclude_skills": exclude,
            "workflow_rigor": rigor, "prose_gate": gate}


AGENT_ROLE_DECLARATION = re.compile(r"(?im)^[ \t]*agent[ \t]+role[ \t]*:[ \t]*([^\r\n]*?)[ \t]*$")
HEADING = re.compile(r"(?m)^#{1,6}[ \t]")


class AgentRoleState(TypedDict):
    role: str | None
    roles: list[str]
    responsibilities: str


def agent_role_state(text: str) -> AgentRoleState:
    """Return the sole declared agent role and the paragraph(s) that follow it."""
    matches = list(AGENT_ROLE_DECLARATION.finditer(text))
    roles = [match.group(1) for match in matches if match.group(1)]
    role = roles[0] if len(roles) == 1 and len(matches) == 1 else None
    responsibilities = ""
    if role:
        rest = text[matches[0].end():]
        heading = HEADING.search(rest)
        responsibilities = (rest[:heading.start()] if heading else rest).strip()
    return {"role": role, "roles": roles, "responsibilities": responsibilities}


def agent_role(context: Path) -> str | None:
    """Return the sole confirmed agent role, or None if unresolved."""
    return agent_role_state(context.read_text(encoding="utf-8"))["role"]


BLOCK_BEGIN, BLOCK_END = "<!-- PSE:BEGIN PROTOCOL -->", "<!-- PSE:END PROTOCOL -->"
# CSE is the plugin's former name; its blocks are replaced in place.
BLOCK_MARKER = re.compile(r"<!-- (PSE|CSE):(BEGIN|END) PROTOCOL -->")
ADOPTION_POINTER = "Use the source/data adoption recorded in `{records}/CONTEXT.md`."
ADOPTION_POINTERS = {ADOPTION_POINTER.format(records=records.as_posix()) for records in (RECORDS, LEGACY_RECORDS)}
ADOPTION_DECL = re.compile(r"(?mi)^source/data adoption:[ \t]*(none|zotero|project-data)[ \t]*$")


def workflow_asset(name: str, folder: str = "assets/workflow") -> Path:
    """The `pse-` copy beside an installed hook runtime, else the plugin's own file."""
    installed = Path(__file__).with_name(f"pse-{name}")
    return installed if installed.is_file() else Path(__file__).resolve().parents[2] / folder / name


def load_packs() -> dict:
    """The plugin's pack manifest: pack membership and the lines used when a pack is off."""
    return json.loads(workflow_asset("packs.json", "").read_text(encoding="utf-8"))


def resolve_pack_skills(packs: list[str] | None = None, include: list[str] | tuple = (),
                        exclude: list[str] | tuple = ()) -> set[str]:
    """Skills enabled by the named packs plus the always-on packs, then the per-skill overrides.

    None enables every pack except auto-suggested ones, which a repository turns on only by naming them.
    """
    manifest = load_packs()["packs"]
    if unknown := set(packs or ()) - set(manifest):
        raise ValueError(f"unknown PSE pack: {', '.join(sorted(unknown))}")
    every = {skill for pack in manifest.values() for skill in pack["skills"]}
    if unknown := (set(include) | set(exclude)) - every:
        raise ValueError(f"unknown PSE skill: {', '.join(sorted(unknown))}")
    enabled = {skill for name, pack in manifest.items()
               if (packs is None and pack["default"] != "auto") or name in (packs or ()) or pack["default"] == "always"
               for skill in pack["skills"]}
    return (enabled | set(include)) - set(exclude)


def scope_lines(text: str, packs: list[str] | None, include: list[str] | tuple = (),
                exclude: list[str] | tuple = (), *, route_orphans: bool = False) -> str:
    """Replace each line naming a disabled skill with the partial lines still valid for it, if any.

    With route_orphans, a skill enabled on its own outside every partial line gets a one-line route.
    """
    enabled, manifest = resolve_pack_skills(packs, include, exclude), load_packs()
    disabled = {skill for pack in manifest["packs"].values() for skill in pack["skills"]} - enabled
    if not disabled:
        return text
    lines = []
    for line in text.split("\n"):
        named = set(re.findall(r"pse:([a-z][a-z-]*)", line))
        if not named & disabled:
            lines.append(line)
        else:
            kept = [item for item in manifest["partial_lines"] if set(item["skills"]) <= named & enabled]
            lines.extend(item["text"] for item in kept)
            covered = {skill for item in kept for skill in item["skills"]}
            lines.extend(f"pse:{skill} — enabled individually; its skill description says when to use it."
                         for skill in sorted(named & enabled - covered) if route_orphans)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


def render_skill_routing(packs: list[str] | None = None, include: list[str] | tuple = (),
                         exclude: list[str] | tuple = ()) -> str:
    routing = workflow_asset("skill-routing.txt").read_text(encoding="utf-8")
    # A pack outside the shared template carries its own line; scoping drops it while the pack is off.
    own = [pack["routing_line"] for pack in load_packs()["packs"].values() if "routing_line" in pack]
    routes = "\n".join(line.strip() for line in (*routing.splitlines(), *own) if line.strip())
    return "\n".join(f"- {line}" for line in scope_lines(routes, packs, include, exclude, route_orphans=True).split("\n"))


def render_protocol(repository_role_value: str, agent_role_value: str | None, responsibilities: str = "",
                    source_data_adoption: str | None = None, packs: list[str] | None = None,
                    include_skills: list[str] | tuple = (), exclude_skills: list[str] | tuple = (),
                    records: str = RECORDS.as_posix()) -> str:
    # Scope the template before inserting the repository's own text, which is never filtered.
    text = scope_lines(workflow_asset("protocol.md").read_text(encoding="utf-8").strip(), packs,
                       include_skills, exclude_skills)
    if not agent_role_value:
        text = re.sub(r"(?m)^\*\*Agent role:\*\*[^\n]*\n", "", text)
    text = text.replace("{agent_role}", agent_role_value or "").replace("{repository_role}", repository_role_value)
    text = text.replace("{records}", records)
    text = text.replace("{skill_routing}", render_skill_routing(packs, include_skills, exclude_skills))
    text = (text.replace("{responsibilities}", responsibilities.strip())
            if responsibilities.strip() else text.replace("{responsibilities}\n\n", ""))
    pointer = ADOPTION_POINTER.format(records=records) if source_data_adoption not in {None, "none"} else ""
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


def block_adoption(block: str, context_text: str = "") -> str | None:
    """An existing block keeps its own source/data pointer; CONTEXT.md names the adoption it points to."""
    if not ADOPTION_POINTERS & set(block.splitlines()):
        return None
    declared = {value.casefold() for value in ADOPTION_DECL.findall(context_text)} - {"none"}
    # A pointer with no single declared adoption keeps the legacy Zotero reading.
    return declared.pop() if len(declared) == 1 else "zotero"


def glossary_paths(root: Path) -> list[Path]:
    """Read the root vocabulary and every local glossary linked by its map."""
    root = root.resolve()
    paths = [root / "GLOSSARY.md"] if (root / "GLOSSARY.md").is_file() else []
    mapping = root / "GLOSSARY-MAP.md"
    if mapping.is_file():
        for link in re.findall(r"\[[^\]]+\]\(([^)]+)\)", mapping.read_text(encoding="utf-8")):
            path = root / link
            if path.name != "GLOSSARY.md":
                continue
            if not path.resolve().is_relative_to(root):
                raise ValueError(f"glossary path escapes the repository: {link}")
            if not path.is_file():
                continue
            if path not in paths:
                paths.append(path)
    return paths


def split_scope(value: str, default: str = "*") -> list[str]:
    return [part.strip().strip("`") for part in value.split(";") if part.strip()] or [default]


def split_table_row(line: str) -> list[str]:
    text = line.strip()
    text = text[1:] if text.startswith("|") else text
    text = text[:-1] if text.endswith("|") and not text.endswith(r"\|") else text
    return [cell.strip().replace(r"\|", "|") for cell in re.split(r"(?<!\\)\|", text)]


def markdown_tables(text: str) -> list[dict]:
    """Keep original row text and positions so migration removes only selected rows."""
    lines = text.splitlines(keepends=True)
    tables = []
    section = ""
    heading = None
    fence = None
    index = 0
    while index < len(lines) - 1:
        marker = re.match(r"^\s*(`{3,}|~{3,})", lines[index])
        if marker:
            fence = None if fence == marker[1][0] else (fence or marker[1][0])
        if marker or fence:
            index += 1
            continue
        if match := re.match(r"^## ([^\n]+)", lines[index]):
            section, heading = match[1].strip(), index
        elif lines[index].startswith("# "):
            section, heading = "", None
        if (lines[index].lstrip().startswith("|") and lines[index + 1].lstrip().startswith("|")
                and all(re.fullmatch(r":?-+:?", cell) for cell in split_table_row(lines[index + 1]))):
            table = {"section": section, "heading": heading, "start": index,
                     "headers": split_table_row(lines[index]), "raw_header": "".join(lines[index:index + 2]), "rows": []}
            index += 2
            while index < len(lines) and lines[index].lstrip().startswith("|"):
                table["rows"].append({"index": index, "text": lines[index], "cells": split_table_row(lines[index])})
                index += 1
            tables.append(table)
        else:
            index += 1
    return tables


def glossary_entries(text: str, locator: str, default_scope: str = "*") -> list[dict]:
    """Read Language entries with zero-based, end-exclusive line spans."""
    lines = text.splitlines()
    entries = []
    current = None
    language = False
    for number, line in enumerate(lines, 1):
        heading = re.match(r"^#{1,6} ", line)
        match = re.match(r"^\*\*(.+?)\*\*:\s*(.*)$", line) if language else None
        if current is not None and (heading or match):
            current["span"][1] = number - 1
        if heading:
            if len(heading[0].strip()) <= 2:
                language = line.strip() == "## Language"
            current = None
        elif match:
            current = {"term": match[1], "meaning": match[2], "avoid": [], "span": [number - 1, len(lines)],
                       "source": "sourceless", "scope": [default_scope], "locator": f"{locator}:{number}"}
            entries.append(current)
        elif current is not None:
            if line.startswith("_Avoid_:"):
                current["avoid"].extend(term.strip() for term in line.split(":", 1)[1].split(",") if term.strip())
            elif line.startswith("Source:"):
                current["source"] = line.split(":", 1)[1].strip() or "sourceless"
            elif line.startswith("Scope:"):
                current["scope"] = split_scope(line.split(":", 1)[1], default_scope)
            elif line.strip():
                current["meaning"] = (current["meaning"] + " " + line.strip()).strip()
    return entries


def has_source(entry: dict) -> bool:
    source = entry["source"].casefold()
    return bool(entry["meaning"] and source and not source.startswith("sourceless")
                and source not in {"none", "unknown", "-", "n/a"} and set(source) - {"-", ":"})


def read_glossaries(root: Path) -> list[dict]:
    root = root.resolve()
    entries = []
    for path in glossary_paths(root):
        path = path.resolve()  # a map link may contain `..`; scopes are repository-relative
        default_scope = "*" if path.parent == root else f"{path.parent.relative_to(root).as_posix()}/*"
        entries.extend(glossary_entries(path.read_text(encoding="utf-8"), str(path), default_scope))
    return entries
