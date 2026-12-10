"""Shared PSE hook project discovery and managed AGENTS.md block rendering."""

import json
from pathlib import Path
import re
import sys
from typing import Iterable, TypedDict

_KIT_DIR = (
    Path(__file__).resolve().parent
    if Path(__file__).with_name("pse_contract.py").is_file()
    else Path(__file__).resolve().parents[2] / "kit"
)
if str(_KIT_DIR) not in sys.path:
    sys.path.insert(0, str(_KIT_DIR))

from pse_contract import (  # noqa: E402, F401
    BIB_EXPORT_DECLARATION,
    CONTEXT,
    CONTEXT_PATHS,
    DECLARATION_LINE,
    LEGACY_CONTEXT,
    LEGACY_DECLARATION,
    LEGACY_RECORDS,
    RECORDS,
    ROLE_DECLARATION,
    ROLE_VALUES,
    RoleState,
    bibliography_is_current,
    context_root,
    declaration_pattern,
    declared_value,
    find_records_dir,
    glossary_entries,
    glossary_paths,
    has_source,
    markdown_tables,
    nearest_context,
    read_glossaries,
    repository_role,
    role_state,
    split_scope,
    split_table_row,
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
    # Check core settings before returning; prose blocks by default unless opted down.
    resolve_pack_skills(packs, include, exclude)
    gate = gate or "block"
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


LEGACY_COMPANION_PACKS = frozenset({"figures", "sources", "writing"})
LEGACY_COMPANION_SKILLS = frozenset({
    "beamer", "digitize", "flowsheet", "latex", "plot", "prose",
    "quarto", "tikz", "touying", "write", "zotero",
})


def legacy_pack_advisory(packs: list[str] | None = None, include: Iterable[str] = (),
                         exclude: Iterable[str] = ()) -> str | None:
    """Return one advisory line when CONTEXT.md names pre-split companion packs or skills, else None."""
    ignored_packs = list(dict.fromkeys(p for p in (packs or ()) if p in LEGACY_COMPANION_PACKS))
    ignored_skills = list(dict.fromkeys(s for s in (*include, *exclude) if s in LEGACY_COMPANION_SKILLS))
    if not ignored_packs and not ignored_skills:
        return None
    parts = []
    if ignored_packs:
        parts.append(f"pse packs ({', '.join(ignored_packs)})")
    if ignored_skills:
        parts.append(f"companion skills ({', '.join(ignored_skills)})")
    return (f"Advisory: legacy {' and '.join(parts)} ignored in core; "
            "companion skills now live in pse-visualize and pse-sources when installed.")


def _flat_install_manifest() -> dict | None:
    if Path(__file__).with_name("pse-protocol.md").is_file():
        manifest_path = Path(__file__).with_name("pse-install-manifest.json")
    else:
        manifest_path = Path(__file__).resolve().parents[2] / ".pse-install-manifest.json"
    if not manifest_path.is_file():
        return None
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("layout") == "flat" else None


def resolve_pack_skills(packs: list[str] | None = None, include: list[str] | tuple = (),
                        exclude: list[str] | tuple = ()) -> set[str]:
    """Skills enabled by the named packs plus the always-on packs, then the per-skill overrides.

    None enables every pack except auto-suggested ones, which a repository turns on only by naming them.
    Legacy pre-split companion packs (`figures`, `sources`, `writing`) and moved companion skill names are
    accepted and ignored so existing repositories refresh without errors or Stop-hook drift loops.
    """
    manifest = load_packs()["packs"]
    active_packs = None if packs is None else [p for p in packs if p not in LEGACY_COMPANION_PACKS]
    if unknown := set(active_packs or ()) - set(manifest):
        raise ValueError(f"unknown PSE pack: {', '.join(sorted(unknown))}")
    every = {skill for pack in manifest.values() for skill in pack["skills"]}
    active_include = [s for s in include if s not in LEGACY_COMPANION_SKILLS]
    active_exclude = [s for s in exclude if s not in LEGACY_COMPANION_SKILLS]
    if unknown := (set(active_include) | set(active_exclude)) - every:
        raise ValueError(f"unknown PSE skill: {', '.join(sorted(unknown))}")
    enabled = {skill for name, pack in manifest.items()
               if (active_packs is None and pack["default"] != "auto") or name in (active_packs or ()) or pack["default"] == "always"
               for skill in pack["skills"]}
    resolved = (enabled | set(active_include)) - set(active_exclude)
    flat = _flat_install_manifest()
    if flat is not None and isinstance(flat.get("skills"), list):
        resolved &= {skill for skill in flat["skills"] if isinstance(skill, str)}
    return resolved


def _format_protocol_skill_refs(text: str, every: set[str]) -> str:
    if _flat_install_manifest() is None or not every:
        return text
    alternatives = "|".join(re.escape(skill) for skill in sorted(every))
    text = text.replace("pse:<skill>", "pse-<skill>")
    return re.sub(rf"(?<![\w.-])pse:({alternatives})(?![\w-])", r"pse-\1", text)


def scope_lines(text: str, packs: list[str] | None, include: list[str] | tuple = (),
                exclude: list[str] | tuple = (), *, route_orphans: bool = False) -> str:
    """Replace each line naming a disabled skill with the partial lines still valid for it, if any.

    With route_orphans, a skill enabled on its own outside every partial line gets a one-line route.
    """
    enabled, manifest = resolve_pack_skills(packs, include, exclude), load_packs()
    every = {skill for pack in manifest["packs"].values() for skill in pack["skills"]}
    disabled = every - enabled
    if not disabled:
        return text
    sep = "-" if _flat_install_manifest() is not None else ":"
    lines = []
    for line in text.split("\n"):
        named = {
            match.group(1)
            for match in re.finditer(r"(?<![\w.-])pse[:-]([a-z][a-z0-9-]*)(?![\w-])", line)
            if match.group(1) in every
        }
        if not named & disabled:
            lines.append(line)
        else:
            kept = [item for item in manifest["partial_lines"] if set(item["skills"]) <= named & enabled]
            lines.extend(item["text"] for item in kept)
            covered = {skill for item in kept for skill in item["skills"]}
            lines.extend(f"pse{sep}{skill} — enabled individually; its skill description says when to use it."
                         for skill in sorted(named & enabled - covered) if route_orphans)
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines))


def render_skill_routing(packs: list[str] | None = None, include: list[str] | tuple = (),
                         exclude: list[str] | tuple = ()) -> str:
    manifest = load_packs()["packs"]
    every = {skill for pack in manifest.values() for skill in pack["skills"]}
    routing = workflow_asset("skill-routing.txt").read_text(encoding="utf-8")
    # A pack outside the shared template carries its own line; scoping drops it while the pack is off.
    own = [pack["routing_line"] for pack in manifest.values() if "routing_line" in pack]
    routes = "\n".join(line.strip() for line in (*routing.splitlines(), *own) if line.strip())
    scoped = scope_lines(routes, packs, include, exclude, route_orphans=True)
    formatted = _format_protocol_skill_refs(scoped, every)
    return "\n".join(f"- {line}" for line in formatted.split("\n") if line)


def render_protocol(repository_role_value: str, agent_role_value: str | None, responsibilities: str = "",
                    source_data_adoption: str | None = None, packs: list[str] | None = None,
                    include_skills: list[str] | tuple = (), exclude_skills: list[str] | tuple = (),
                    records: str = RECORDS.as_posix()) -> str:
    # Scope the template before inserting the repository's own text, which is never filtered.
    every = {skill for pack in load_packs()["packs"].values() for skill in pack["skills"]}
    text = scope_lines(workflow_asset("protocol.md").read_text(encoding="utf-8").strip(), packs,
                       include_skills, exclude_skills)
    text = _format_protocol_skill_refs(text, every)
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
