#!/usr/bin/env python3
"""Check scientific prose, report analysis authority findings, and refresh or report PSE setup drift at Stop.

The file name predates this scope; installed registrations and Codex trust entries refer to it.
"""

from __future__ import annotations

from contextlib import suppress
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time

_KIT_DIR = (
    Path(__file__).resolve().parent
    if Path(__file__).with_name("check_prose.py").is_file()
    else Path(__file__).resolve().parents[2] / "kit"
)
if str(_KIT_DIR) not in sys.path:
    sys.path.insert(0, str(_KIT_DIR))

from pse_hook_common import (
    CONTEXT_PATHS, agent_role_state, block_adoption, context_root, instruction_block_opted_out,
    legacy_pack_advisory, managed_block,
    nearest_context, project_settings, render_protocol, repository_role, role_state,
)
from check_prose import IDENTIFIER_SUFFIXES, identifier_warnings, violations

try:
    from check_analysis_authority import validate_repository
except ImportError:  # a runtime installed before the checker shipped
    validate_repository = None


# Registrations from earlier versions may still name these events. They must stay silent successes:
# a nonzero exit at UserPromptSubmit would block the user's prompt.
RETIRED_EVENTS = {"SessionStart", "SubagentStart", "UserPromptSubmit"}
MAX_INPUT_BYTES = 1024 * 1024
SCHEMA_VERSION = 6
ROLE_CORRECTION = ("Repository role is not confirmed in the PSE CONTEXT.md; ask the investigator to run "
                   "pse:setup.")
RECORDS_PREFIXES = tuple(f"{context.parent.as_posix()}/" for context in CONTEXT_PATHS)
CLAUDE_WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
ANTIGRAVITY_WRITE_TOOLS = {"write_file", "edit_file", "write_to_file", "replace_file_content",
                           "multi_replace_file_content"}
PATCH_TARGET = re.compile(r"\*\*\* (?:Add File|Update File|Move to): (.+?)(?:\\n|\n|$)")
PROSE_PATH = r"([^\s'\"\\<>|;&()]+\.(?:md|qmd|tex|py|pptx))\b"
SHELL_TARGET = re.compile(r"(?:>>?|\btee(?:\s+-a)?)\s*['\"]?" + PROSE_PATH)
IN_PLACE = re.compile(r"\b(?:sed|perl)\s+(?:-\S+\s+)*-\w*i")
LEADING_CD = re.compile(r"\s*cd\s+(['\"]?)([^'\"\s;&|]+)\1\s*(?:&&|;|\n)")
WORKDIR = re.compile(r"['\"]?workdir['\"]?\s*:\s*['\"]([^'\"]+)")


class HookError(RuntimeError):
    pass


def emit(value: dict[str, object]) -> None:
    json.dump(value, sys.stdout, separators=(",", ":"))
    sys.stdout.write("\n")


def read_event() -> dict[str, object]:
    raw = sys.stdin.buffer.read(MAX_INPUT_BYTES + 1)
    if len(raw) > MAX_INPUT_BYTES:
        raise HookError("hook input exceeds 1 MiB")
    try:
        value = json.loads(raw or b"{}")
    except json.JSONDecodeError as exc:
        raise HookError(f"invalid hook input: {exc}") from exc
    if not isinstance(value, dict):
        raise HookError("hook input must be a JSON object")
    return value


def git(repository: Path, *arguments: str) -> bytes:
    result = subprocess.run(
        ["git", "-C", str(repository), *arguments],
        capture_output=True,
        check=False,
        timeout=5,
    )
    if result.returncode:
        raise HookError(result.stderr.decode(errors="replace").strip() or "Git inspection failed")
    return result.stdout


def from_antigravity(event: dict[str, object]) -> dict[str, object]:
    """Antigravity's camelCase Stop payload in the field names Claude Code and Codex share."""
    paths = event.get("workspacePaths")
    paths = paths if isinstance(paths, list) else []
    return {
        "session_id": event.get("conversationId"),
        "transcript_path": event.get("transcriptPath"),
        "cwd": event.get("cwd") or next(iter(paths), None),
        "workspaces": paths,
        # Continue at most once per turn, and never revive a run the user cancelled or that failed.
        "can_continue": not event.get("continuationActive")
        and event.get("terminationReason") in (None, "", "NO_TOOL_CALL"),
    }


def project_from(event: dict[str, object]) -> tuple[Path, Path, Path] | None:
    for directory in (event.get("cwd"), *event.get("workspaces", ())):
        if isinstance(directory, str) and directory and (found := project_at(directory)):
            return found
    return None


def project_at(cwd: str) -> tuple[Path, Path, Path] | None:
    result = subprocess.run(
        ["git", "-C", cwd, "rev-parse", "--show-toplevel"],
        capture_output=True,
        text=True,
        check=False,
        timeout=5,
    )
    if result.returncode:
        return None
    repository = Path(result.stdout.strip()).resolve()
    found = nearest_context(Path(cwd), repository)
    return (repository, context_root(found), found) if found else None


def state_path(event: dict[str, object], repository: Path, project: Path) -> Path:
    """One file per session and project, shared by every checkout so a move into a worktree keeps it."""
    session = event.get("session_id")
    if not isinstance(session, str) or not session:
        raise HookError("hook input has no session ID")
    common = git(repository, "rev-parse", "--path-format=absolute", "--git-common-dir")
    scope = project.relative_to(repository).as_posix()
    name = hashlib.sha256(f"{session}\0{scope}".encode()).hexdigest() + ".json"
    return Path(common.decode(errors="surrogateescape").strip()) / "pse-test-advisory" / name


def is_scientific_prose(path: Path, project: Path) -> bool:
    """Return True for scientific/manuscript prose (.tex, .qmd, records-directory or analyses/ Markdown)."""
    suffix = path.suffix.lower()
    if suffix in {".tex", ".qmd"}:
        return True
    if suffix == ".md":
        try:
            relative = path.resolve().relative_to(project.resolve()).as_posix()
        except ValueError:
            return False
        return relative.startswith((*RECORDS_PREFIXES, "analyses/"))
    return False


def checkouts(repository: Path) -> list[tuple[Path, str | None]]:
    """Usable checkouts of the repository with their branch; bare and prunable entries are skipped."""
    blocks = git(repository, "worktree", "list", "--porcelain").decode(errors="surrogateescape").split("\n\n")
    found = []
    for block in blocks:
        fields = dict(line.partition(" ")[::2] for line in block.splitlines() if line)
        path = Path(fields.get("worktree", ""))
        if "worktree" in fields and "bare" not in fields and "prunable" not in fields and path.is_dir():
            found.append((path.resolve(), fields.get("branch")))
    return found


def worktrees(repository: Path) -> list[Path]:
    return [path for path, _ in checkouts(repository)]


def commit(worktree: Path, reference: str) -> str | None:
    try:
        return git(worktree, "rev-parse", "--verify", "-q", f"{reference}^{{commit}}").decode().strip() or None
    except HookError:
        return None


def integrated_line(worktree: Path, branch: str | None) -> str | None:
    """The reviewed line work merges into: the upstream, origin's default, or the local default branch."""
    for reference in ("@{upstream}", "refs/remotes/origin/HEAD", "refs/heads/main", "refs/heads/master"):
        if reference != branch and (found := commit(worktree, reference)):
            return found
    return None


def commit_at(worktree: Path, reference: str, when: float, *, oldest: bool = False) -> str | None:
    """The commit a ref named at a time, from its reflog; a younger ref gives None, or its first commit with oldest."""
    try:
        log = git(worktree, "reflog", "show", "--date=unix", "--format=%H %gd", reference, "--").decode(errors="replace")
    except HookError:
        return None
    entries = re.findall(r"(?m)^([0-9a-f]+) .*@\{(\d+)\}$", log)  # newest first
    return next((sha for sha, stamp in entries if int(stamp) <= when), entries[-1][0] if oldest and entries else None)


def head_at(worktree: Path, when: float) -> str | None:
    return commit_at(worktree, "HEAD", when, oldest=True) or commit(worktree, "HEAD")


def blob(worktree: Path, reference: str, relative: str) -> str | None:
    try:
        return git(worktree, "rev-parse", "--verify", "-q", f"{reference}:{relative}").decode().strip()
    except HookError:
        return None


def written_prose(repository: Path, project: Path, since: float, named: set[Path]) -> list[Path]:
    """Prose among the files this session's calls named that it wrote in any checkout, committed or not.

    A file counts when its content differs both from the integrated line (so text that arrived by
    merging or pulling reviewed work is excluded) and from what the checkout's branch held when the
    session started (so an existing branch checked out mid-session is not attributed to it).
    """
    scope = project.relative_to(repository).as_posix() or "."
    written = []
    for worktree, branch in checkouts(repository):
        if not any(path.is_relative_to(worktree) for path in named):
            continue
        try:
            start = (commit_at(worktree, branch, since) if branch else None) or head_at(worktree, since)
            anchors = [a for a in (integrated_line(worktree, branch), start) if a] or ["HEAD"]
            names = set(git(worktree, "ls-files", "--others", "--exclude-standard", "-z", "--", scope).split(b"\0"))
            exclude = Path(git(worktree, "rev-parse", "--path-format=absolute", "--git-path", "info/exclude")
                           .decode(errors="surrogateescape").strip())
            if exclude.is_file():
                # Fork-local Setup keeps PSE records out of upstream through info/exclude; they are still prose.
                names |= set(git(worktree, "ls-files", "--others", "--ignored", f"--exclude-from={exclude}",
                                 "-z", "--", scope).split(b"\0"))
            for anchor in anchors:
                names |= set(git(worktree, "diff", "--name-only", "-z", anchor, "--", scope).split(b"\0"))
            for item in sorted(names - {b""}):
                relative = item.decode(errors="surrogateescape")
                path = worktree / relative
                if (path.resolve() not in named or path.suffix.lower() not in IDENTIFIER_SUFFIXES
                        or not path.is_file() or path.is_symlink()):
                    continue
                content = git(worktree, "hash-object", "--", relative).decode().strip()
                if all(blob(worktree, anchor, relative) != content for anchor in anchors):
                    written.append(path)
        except (HookError, subprocess.TimeoutExpired):
            continue  # an unreadable checkout is skipped rather than disabling the check for all
    return written


def shell_writes(command: str, workdir: str) -> set[Path]:
    """Prose paths a shell command writes: redirection or tee targets, or any path an in-place sed or perl edits."""
    if match := LEADING_CD.match(command):
        workdir = os.path.join(workdir, os.path.expanduser(match[2]))
    targets = set(SHELL_TARGET.findall(command))
    if IN_PLACE.search(command):
        targets |= set(re.findall(PROSE_PATH, command))
    return {Path(workdir, target).resolve() for target in targets}


def transcript_file(event: dict[str, object]) -> Path | None:
    value = event.get("transcript_path")
    if not isinstance(value, str) or not value:
        return None
    path = Path(value).expanduser()
    # Antigravity names its compact transcript, which truncates long tool calls; the full one sits beside it.
    candidates = [path.with_name("transcript_full.jsonl"), path] if path.name == "transcript.jsonl" else [path]
    return next((item for item in candidates if item.is_file()), None)


def session_started(transcript: Path | None) -> float | None:
    """Unix time of the transcript's first dated record, keeping sub-second precision."""
    if transcript is None:
        return None
    try:
        with transcript.open(encoding="utf-8", errors="replace") as lines:
            for line in lines:
                try:
                    record = json.loads(line)
                    stamp = record.get("timestamp") or record.get("created_at")
                    return datetime.fromisoformat(stamp.replace("Z", "+00:00")).timestamp()
                except (AttributeError, ValueError):
                    continue
    except OSError:
        pass
    return None


def antigravity_writes(calls: list, cwd: str) -> set[Path]:
    """Files written by one Antigravity record's `tool_calls`."""
    written: set[Path] = set()
    for call in calls:
        if not isinstance(call, dict) or not isinstance(call.get("args"), dict):
            continue
        arguments = {}
        for key, value in call["args"].items():
            try:  # the compact transcript stores each argument JSON-encoded
                value = json.loads(value) if isinstance(value, str) and value.startswith('"') else value
            except ValueError:
                pass
            if isinstance(value, str):
                arguments[key] = value
        base = arguments.get("Cwd") or cwd
        if call.get("name") in ANTIGRAVITY_WRITE_TOOLS:
            if target := arguments.get("Path") or arguments.get("TargetFile"):
                written.add(Path(base, target).resolve())
        elif call.get("name") == "run_command" and "CommandLine" in arguments:
            written |= shell_writes(arguments["CommandLine"], base)
    return written


def session_writes(event: dict[str, object], main: Path) -> set[Path] | None:
    """Files this session's transcript shows it wrote, or None when the transcript is unreadable.

    Claude Code records Edit, Write, MultiEdit, NotebookEdit, and Bash inputs (subagent transcripts
    sit beside the session's); Codex records apply_patch headers and shell calls in tool-call inputs;
    Antigravity records write, edit, and run_command calls under `tool_calls`. Relative paths resolve
    against the call's workdir or the turn's cwd, after one leading `cd`.
    """
    # ponytail: prose written by scripts, cp, or mv, or through a relative path after a later cd, escapes the check.
    written: set[Path] = set()
    cwd = str(event.get("cwd") or "")
    try:
        for source in (main, *sorted(main.with_suffix("").glob("subagents/*.jsonl"))):
            with source.open(encoding="utf-8", errors="replace") as lines:
                for line in lines:
                    if not any(marker in line for marker in (
                            '"tool_use"', '"tool_calls"', '_call"', '"turn_context"', '"session_meta"')):
                        continue
                    try:
                        record = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if not isinstance(record, dict):
                        continue
                    message, payload = record.get("message"), record.get("payload")
                    if isinstance(record.get("tool_calls"), list):
                        written |= antigravity_writes(record["tool_calls"], cwd)
                    elif record.get("type") == "assistant" and isinstance(message, dict) and isinstance(message.get("content"), list):
                        for item in message["content"]:
                            if not isinstance(item, dict) or item.get("type") != "tool_use":
                                continue
                            tool_input = item.get("input") if isinstance(item.get("input"), dict) else {}
                            base = record.get("cwd") or cwd
                            if item.get("name") in CLAUDE_WRITE_TOOLS:
                                for key in ("file_path", "notebook_path"):
                                    if isinstance(tool_input.get(key), str):
                                        written.add(Path(base, tool_input[key]).resolve())
                            elif item.get("name") == "Bash" and isinstance(tool_input.get("command"), str):
                                written |= shell_writes(tool_input["command"], base)
                    elif not isinstance(payload, dict):
                        continue
                    elif record.get("type") in {"session_meta", "turn_context"}:
                        cwd = str(payload.get("cwd") or cwd)
                    elif payload.get("type") in {"custom_tool_call", "function_call"}:
                        call = str(payload.get("input") or payload.get("arguments") or "")
                        workdir = match[1] if (match := WORKDIR.search(call)) else cwd
                        for target in PATCH_TARGET.findall(call):
                            written.add(Path(workdir, target.strip().rstrip("\\\"'")).resolve())
                        written |= shell_writes(call, workdir)
    except OSError:
        return None
    return written


def save(path: Path, value: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")  # overlapping Stops never share one
    temporary.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def load_state(path: Path, transcript: Path | None) -> dict:
    """The session's start time and the notices it has already shown."""
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        since_value = state.get("since") if isinstance(state, dict) else None
        if (isinstance(state, dict) and state.get("schema_version") == SCHEMA_VERSION
                and isinstance(since_value, (int, float)) and not isinstance(since_value, bool)):
            return state
    except (OSError, ValueError):
        pass
    since = session_started(transcript)
    # Without a start time, everything already committed predates the check.
    return {"schema_version": SCHEMA_VERSION, "since": since if since is not None else time.time() + 1.0}


def refresh_agents(project: Path, content: bytes) -> str | None:
    """Atomically replace root AGENTS.md if Git holds no staged edit to it; else say why not.

    Unstaged edits are safe: the content is built from the working file, so only the managed block changes.
    """
    agents = project / "AGENTS.md"
    if agents.is_symlink():
        return "it is a symlink"
    head = blob(project, "HEAD", "./AGENTS.md")
    if head is None:
        return "it is not committed in Git"
    if head != blob(project, "", "./AGENTS.md"):
        return "it has staged local edits"
    temporary = agents.with_name(f"AGENTS.md.{os.getpid()}.tmp")
    try:
        temporary.write_bytes(content)
        shutil.copymode(agents, temporary)
        os.replace(temporary, agents)
    except OSError as exc:
        with suppress(OSError):
            temporary.unlink()
        return f"it could not be written: {exc.strerror or exc}"
    return None


def setup_report(project: Path, context: Path, *, refresh: bool = False) -> str | None:
    """The one line on the managed block, or None when it needs nothing.

    With refresh, a stale block in a committed AGENTS.md without staged edits is rewritten; nothing else is ever edited.
    """
    agents = project / "AGENTS.md"
    # surrogateescape and bytes I/O keep line endings and any non-UTF-8 text outside the block intact.
    before = agents.read_bytes().decode("utf-8", errors="surrogateescape") if agents.is_file() else ""
    block, status = managed_block(before)
    text = context.read_text(encoding="utf-8", errors="replace")
    drift, skipped = None, None
    if status == "missing":
        if not instruction_block_opted_out(text):
            drift = "root AGENTS.md has no managed PSE Protocol block"
    elif status == "malformed":
        drift = "root AGENTS.md has duplicate or unmatched PSE Protocol markers"
    elif block.startswith("<!-- CSE:"):
        drift = "root AGENTS.md still has a legacy CSE Protocol block"
    else:
        role, declared = role_state(text)["role"], agent_role_state(text)
        records = context.parent.relative_to(project).as_posix()
        if declared["roles"] and not declared["role"]:
            drift = f"{records}/CONTEXT.md declares an ambiguous or duplicate agent role"
        elif role:
            settings = project_settings(text)
            current = block.replace("\r\n", "\n")
            try:
                expected = render_protocol(role, declared["role"], declared["responsibilities"],
                                           block_adoption(current, text), settings["packs"],
                                           settings["include_skills"], settings["exclude_skills"], records)
            except FileNotFoundError:
                expected = current  # an incomplete runtime has nothing to compare against
            if current != expected:
                if refresh:
                    replacement = expected.replace("\n", "\r\n") if "\r\n" in block else expected
                    content = before.replace(block, replacement).encode("utf-8", errors="surrogateescape")
                    skipped = refresh_agents(project, content)
                    if skipped is None:
                        note = f"PSE setup refreshed the managed PSE Protocol block in root AGENTS.md from {records}/CONTEXT.md."
                        if advisory := legacy_pack_advisory(
                            settings["packs"], settings["include_skills"], settings["exclude_skills"]
                        ):
                            note += f" {advisory}"
                        return note
                drift = ("the managed PSE Protocol block in root AGENTS.md differs from the one the installed "
                         f"PSE renders from {records}/CONTEXT.md")
    if drift is None:
        return None
    if skipped:
        drift += f" (not refreshed automatically because {skipped})"
    return f"PSE setup drift: {drift}. Ask the investigator to run a pse:setup refresh; this hook changed no files."


def authority_report(project: Path) -> str | None:
    """One line on the staged tree's analysis authority findings, or None when it passes."""
    if validate_repository is None:
        return ("PSE analysis authority check unavailable: the installed hook runtime lacks "
                "check_analysis_authority.py; rerun install_pse_hooks.py with --replace-runtime.")
    findings = validate_repository(project, staged=True, project=project)["findings"]
    if not findings:
        return None
    shown = "; ".join(f"{item['path']}: {item['message']}" for item in findings[:10])
    more = f"; and {len(findings) - 10} more" if len(findings) > 10 else ""
    return (f"PSE analysis authority: {len(findings)} finding(s) in the staged tree: {shown}{more}. "
            "Run check_analysis_authority.py validate --staged for the full list; this hook changed no files.")


def check(event: dict[str, object]) -> tuple[list[str], list[str], list[str]]:
    """Prose that must be fixed, one-time notices the reader must see, and advisories."""
    failures: list[str] = []
    reports: list[str] = []
    advisories: list[str] = []
    found = project_from(event)
    if found is None:
        return failures, reports, advisories
    repository, project, scientific_context = found
    transcript = transcript_file(event)
    path = state_path(event, repository, project)
    state = load_state(path, transcript)
    if repository_role(scientific_context) is None and not state.get("role_noted"):
        reports.append(ROLE_CORRECTION)
        state["role_noted"] = True
    if not state.get("setup_drift_noted"):
        try:
            # Edit only on a Stop that can deliver the notice.
            if report := setup_report(project, scientific_context, refresh=bool(event.get("can_continue", True))):
                reports.append(report)
                state["setup_drift_noted"] = True
        except (OSError, ValueError, HookError, subprocess.TimeoutExpired) as exc:
            advisories.append(f"PSE setup check did not run: {exc}")
    authority_cleared = False
    try:
        # Reads Git objects, not the transcript, so every session sees the same verdict; a new verdict is shown once.
        report = authority_report(project)
        if report is None:
            authority_cleared = state.pop("authority_noted", None) is not None
        elif state.get("authority_noted") != report:
            reports.append(report)
            state["authority_noted"] = report
    except (OSError, RuntimeError) as exc:
        advisories.append(f"PSE analysis authority check did not run: {exc}")
    try:
        gate = project_settings(scientific_context.read_text(encoding="utf-8", errors="replace"))["prose_gate"]
    except (OSError, ValueError) as exc:
        gate = "block"
        advisories.append(f"PSE settings unreadable, so the prose gate blocks as before: {exc}")
    try:
        written = session_writes(event, transcript) if transcript and gate != "off" else None
        if written is None and gate != "off" and not state.get("transcript_noted"):
            reports.append("PSE could not read this session's transcript, so it skips the prose check until it can, "
                           "to avoid attributing other sessions' edits.")
            state["transcript_noted"] = True
        if written:
            prefix = project.relative_to(repository)
            active_checkouts = worktrees(repository)
            groups: dict[Path, list[Path]] = {}
            for item in written_prose(repository, project, state["since"], written):
                # A worktree may sit inside another checkout; the deepest one owns the file.
                owner = max((w for w in active_checkouts if item.is_relative_to(w)), key=lambda w: len(w.parts))
                groups.setdefault(owner, []).append(item)
            for owner, paths in groups.items():
                root = owner / prefix
                scientific = [item for item in paths if is_scientific_prose(item, root)]
                ordinary = [item for item in paths if not is_scientific_prose(item, root)]
                if scientific:
                    # `prose gate: advisory` reports scientific prose findings without returning the agent to work.
                    (advisories if gate == "advisory" else failures).extend(violations(scientific, root=root))
                if ordinary:
                    advisories += violations(ordinary, root=root)
                advisories += identifier_warnings(paths, root=root)
    except (OSError, UnicodeError, ValueError, HookError, subprocess.TimeoutExpired) as exc:
        failures = []
        advisories.append(f"PSE prose check did not run: {exc}")
    if event.get("can_continue", True):  # otherwise no notice is delivered now; the next turn shows it
        try:
            save(path, state)
        except OSError as exc:
            advisories.append(f"PSE could not save its session state: {exc}")
    elif authority_cleared:
        # Clearing stale suppression when the staged tree recovers must persist even on non-continuing Stops.
        try:
            persisted = load_state(path, transcript)
            if persisted.pop("authority_noted", None) is not None:
                save(path, persisted)
        except OSError as exc:
            advisories.append(f"PSE could not save its session state: {exc}")
    return failures, reports, advisories


def respond(failures: list[str], reports: list[str], advisories: list[str]) -> None:
    """Claude Code and Codex: block on failures and show everything else to the user."""
    payload: dict[str, object] = {"decision": "block", "reason": "\n".join(failures)} if failures else {}
    if reports or advisories:
        payload["systemMessage"] = "\n".join(reports + advisories)
    if payload:
        emit(payload)


def respond_antigravity(failures: list[str], reports: list[str], advisories: list[str], can_continue: bool) -> None:
    """Antigravity's Stop result holds only `decision` and `reason`, so a report needs one continuation to be seen.

    Advisories never continue a run by themselves: they go along with a continuation, or to stderr.
    """
    if can_continue and (failures or reports):
        request = [] if failures else [("Include this PSE report once in this turn's final reply only "
                                           "(do not repeat it on later turns); it needs no other work:")]
        emit({"decision": "continue", "reason": "\n".join(request + failures + reports + advisories)})
        return
    if failures or reports or advisories:
        print("\n".join(failures + reports + advisories), file=sys.stderr)
    emit({})


def main() -> int:
    if len(sys.argv) != 2 or sys.argv[1] not in {"Stop", *RETIRED_EVENTS}:
        print("usage: pse-test-gate.py Stop", file=sys.stderr)
        return 2
    if sys.argv[1] in RETIRED_EVENTS:
        return 0
    event: dict[str, object] = {}
    antigravity = False
    try:
        event = read_event()
        antigravity = "conversationId" in event
        if antigravity:
            event = from_antigravity(event)
        findings = check(event)
    except (HookError, OSError, subprocess.TimeoutExpired) as exc:
        findings = [], [], [f"PSE hook skipped safely: {exc}"]
    if antigravity:
        respond_antigravity(*findings, can_continue=bool(event.get("can_continue")))
    else:
        respond(*findings)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
