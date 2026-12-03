#!/usr/bin/env python3
"""Check scientific prose and report test changes when an agent stops."""

from __future__ import annotations

from datetime import datetime
import fnmatch
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import time

from pse_hook_common import nearest_context, repository_role
from check_prose import IDENTIFIER_SUFFIXES, identifier_warnings, violations


# Registrations from earlier versions may still name these events. They must stay silent successes:
# a nonzero exit at UserPromptSubmit would block the user's prompt.
RETIRED_EVENTS = {"SessionStart", "SubagentStart", "UserPromptSubmit"}
TEST_PARTS = {"test", "tests", "testing"}
MAX_INPUT_BYTES = 1024 * 1024
SCHEMA_VERSION = 6
ROLE_CORRECTION = ("Repository role is not confirmed in docs/scientific/CONTEXT.md; ask the investigator to run "
                   "pse:setup.")
CLAUDE_WRITE_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
ANTIGRAVITY_WRITE_TOOLS = {"write_file", "edit_file", "write_to_file", "replace_file_content",
                           "multi_replace_file_content"}
PATCH_TARGET = re.compile(r"\*\*\* (?:Add File|Update File|Move to): (.+?)(?:\\n|\n|$)")
PATCH_DELETE = re.compile(r"\*\*\* Delete File: (.+?)(?:\\n|\n|$)")
PATCH_MOVE_FROM = re.compile(r"\*\*\* Update File: (.+?)(?:\\n|\n)\*\*\* Move to: ")
DELETE_COMMAND = re.compile(r"\b(?:rm|unlink|mv|rmdir|git\s+(?:rm|mv|clean|checkout|restore|reset)|rmtree|remove)\b")
DIR_DELETE_COMMAND = re.compile(
    r"(?:^|\s)-[a-zA-Z]*[rR]|--recursive|[*?\[]|\b(?:mv|rmdir|rmtree|git\s+(?:mv|clean|checkout|restore|reset))\b"
)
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
    return (repository, found.parents[2], found) if found else None


def state_path(event: dict[str, object], repository: Path, project: Path) -> Path:
    """One file per session and project, shared by every checkout so a move into a worktree keeps it."""
    session = event.get("session_id")
    if not isinstance(session, str) or not session:
        raise HookError("hook input has no session ID")
    common = git(repository, "rev-parse", "--path-format=absolute", "--git-common-dir")
    scope = project.relative_to(repository).as_posix()
    name = hashlib.sha256(f"{session}\0{scope}".encode()).hexdigest() + ".json"
    return Path(common.decode(errors="surrogateescape").strip()) / "pse-test-advisory" / name


def is_test_path(path: str) -> bool:
    item = PurePosixPath(path)
    parts = {part.casefold() for part in item.parts[:-1]}
    name = item.name.casefold()
    suffix = item.suffix.casefold()
    return bool(parts & TEST_PARTS or name.startswith("test_") or name.endswith(f"_test{suffix}"))


def is_scientific_prose(path: Path, project: Path) -> bool:
    """Return True for scientific/manuscript prose (.tex, .qmd, docs/scientific/**/*.md, analyses/**/*.md)."""
    suffix = path.suffix.lower()
    if suffix in {".tex", ".qmd"}:
        return True
    if suffix == ".md":
        try:
            relative = path.resolve().relative_to(project.resolve()).as_posix()
        except ValueError:
            return False
        return relative.startswith(("docs/scientific/", "analyses/"))
    return False


def file_record(path: Path) -> str:
    raw = os.readlink(path).encode(errors="surrogateescape") if path.is_symlink() else path.read_bytes()
    return hashlib.sha256(raw).hexdigest()


def blob_sha256(repository: Path, reference: str | None, relative: str) -> str | None:
    if not reference:
        return None
    try:
        raw = git(repository, "cat-file", "blob", f"{reference}:{relative}")
    except HookError:
        return None
    return hashlib.sha256(raw).hexdigest()


def dirty_tests(repository: Path, project: Path) -> dict[str, str | None]:
    """Hash only changed or untracked test files reported by git status."""
    scope = project.relative_to(repository).as_posix() or "."
    raw = git(repository, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", scope)
    tokens = raw.split(b"\0")
    candidates: set[str] = set()
    index = 0
    while index < len(tokens):
        entry = tokens[index]
        index += 1
        if len(entry) < 4:
            continue
        xy = entry[:2].decode("ascii", errors="replace")
        candidates.add(entry[3:].decode(errors="surrogateescape"))
        if ("R" in xy or "C" in xy) and index < len(tokens):
            if tokens[index]:
                candidates.add(tokens[index].decode(errors="surrogateescape"))
            index += 1
    records: dict[str, str | None] = {}
    for repository_relative in sorted(candidates):
        path = repository / repository_relative
        try:
            project_relative = path.relative_to(project).as_posix()
        except ValueError:
            continue
        if is_test_path(project_relative):
            records[repository_relative] = file_record(path) if (path.is_symlink() or path.is_file()) else None
    return records


def test_paths_between(repository: Path, project: Path, old_head: str | None, new_head: str | None) -> set[str]:
    if old_head == new_head:
        return set()
    scope = project.relative_to(repository).as_posix() or "."
    raw_items: list[bytes] = []
    if old_head and new_head:
        try:
            raw_items = git(repository, "diff", "--no-renames", "--name-only", "-z", old_head, new_head, "--", scope).split(b"\0")
        except HookError:
            raw_items = git(repository, "ls-tree", "-r", "--name-only", "-z", new_head, "--", scope).split(b"\0")
    elif active := (new_head or old_head):
        try:
            raw_items = git(repository, "ls-tree", "-r", "--name-only", "-z", active, "--", scope).split(b"\0")
        except HookError:
            raw_items = []
    found: set[str] = set()
    for item in raw_items:
        if not item:
            continue
        repository_relative = item.decode(errors="surrogateescape")
        try:
            project_relative = (repository / repository_relative).relative_to(project).as_posix()
        except ValueError:
            continue
        if is_test_path(project_relative):
            found.add(repository_relative)
    return found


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


def antigravity_calls(calls: list, cwd: str) -> tuple[set[Path], list[str]]:
    """Files written and shell commands run by one Antigravity record's `tool_calls`."""
    written: set[Path] = set()
    commands: list[str] = []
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
            commands.append(arguments["CommandLine"])
    return written, commands


def session_activity(event: dict[str, object], main: Path) -> tuple[set[Path], set[Path], list[str]] | None:
    """Files written, paths explicitly deleted/moved, and shell commands from this session's transcript.

    Returns None when the transcript is unreadable. Claude Code records Edit, Write, MultiEdit,
    NotebookEdit, and Bash inputs (subagent transcripts sit beside the session's); Codex records
    apply_patch headers and shell calls in tool-call inputs; Antigravity records write, edit, and
    run_command calls under `tool_calls`. Relative paths resolve against the call's workdir or the
    turn's cwd, after one leading `cd`.
    """
    # ponytail: prose written by scripts, cp, or mv, or through a relative path after a later cd, escapes the check.
    written: set[Path] = set()
    deleted: set[Path] = set()
    commands: list[str] = []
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
                        ag_written, ag_commands = antigravity_calls(record["tool_calls"], cwd)
                        written |= ag_written
                        commands += ag_commands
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
                                commands.append(tool_input["command"])
                    elif not isinstance(payload, dict):
                        continue
                    elif record.get("type") in {"session_meta", "turn_context"}:
                        cwd = str(payload.get("cwd") or cwd)
                    elif payload.get("type") in {"custom_tool_call", "function_call"}:
                        call = str(payload.get("input") or payload.get("arguments") or "")
                        workdir = match[1] if (match := WORKDIR.search(call)) else cwd
                        for target in PATCH_TARGET.findall(call):
                            written.add(Path(workdir, target.strip().rstrip("\\\"'")).resolve())
                        for pattern in (PATCH_DELETE, PATCH_MOVE_FROM):
                            for target in pattern.findall(call):
                                deleted.add(Path(workdir, target.strip().rstrip("\\\"'")).resolve())
                        written |= shell_writes(call, workdir)
                        if "*** Begin Patch" not in call and payload.get("name") not in {"apply_patch", "read_file", "view_image"}:
                            commands.append(call)
    except OSError:
        return None
    return written, deleted, commands


def deleted_by_session(path: Path, relative: str, deleted_paths: set[Path], shell_commands: list[str]) -> bool:
    """Whether transcript tool calls give evidence that this session deleted or moved `path`."""
    if path.resolve() in deleted_paths:
        return True
    name = path.name
    parents = PurePosixPath(relative).parts[:-1]
    name_patterns = tuple(re.compile(rf"(?<![\w.-]){re.escape(token)}(?![\w.-])") for token in {relative, name})
    parent_patterns = tuple(
        re.compile(rf"(?<![\w.-]){re.escape(part)}(?:/(?:[*?\[]|(?![\w.-]))|(?![\w./-]))")
        for part in parents
    )
    for command in shell_commands:
        if not DELETE_COMMAND.search(command):
            continue
        if any(pattern.search(command) for pattern in name_patterns):
            return True
        if parent_patterns and DIR_DELETE_COMMAND.search(command) and any(
            pattern.search(command) for pattern in parent_patterns
        ):
            return True
        for token in re.findall(r"[^\s'\"\\<>|;&()]+", command):
            cleaned = token[2:] if token.startswith("./") else token
            if any(ch in cleaned for ch in "*?[") and (
                fnmatch.fnmatch(relative, cleaned) or (not parents and fnmatch.fnmatch(name, cleaned))
            ):
                return True
    return False


def staged_deletion_before(repository: Path, relative: str, since: float) -> bool:
    """True when `relative` is absent from the Git index and the index predates `since`."""
    try:
        index_path = Path(git(repository, "rev-parse", "--path-format=absolute", "--git-path", "index")
                          .decode(errors="surrogateescape").strip())
        if not index_path.is_file() or index_path.lstat().st_ctime >= since:
            return False
        return not git(repository, "ls-files", "--", relative)
    except (HookError, OSError):
        return False


def save(path: Path, value: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")  # overlapping Stops never share one
    temporary.write_text(json.dumps(value, sort_keys=True) + "\n", encoding="utf-8")
    temporary.replace(path)


def load_state(path: Path, transcript: Path | None) -> tuple[dict, bool]:
    """The session's state, and whether its start time is known."""
    try:
        state = json.loads(path.read_text(encoding="utf-8"))
        since_value = state.get("since") if isinstance(state, dict) else None
        if (isinstance(state, dict) and state.get("schema_version") == SCHEMA_VERSION
                and isinstance(since_value, (int, float)) and not isinstance(since_value, bool)
                and isinstance(state.get("tests"), dict)):
            return state, True
    except (OSError, ValueError):
        pass
    since = session_started(transcript)
    # Without a start time, everything already on disk predates the checks.
    return {"schema_version": SCHEMA_VERSION, "since": since if since is not None else time.time() + 1.0, "tests": {}}, since is not None


def test_baseline(
    repository: Path,
    project: Path,
    since: float,
    deletions: tuple[set[Path], list[str]] | None = None,
) -> dict[str, object]:
    """This checkout's tests as the session found them: its commit then, and edits older than the session."""
    dirty = {}
    deleted_paths, shell_commands = deletions or (set(), [])
    for relative, record in dirty_tests(repository, project).items():
        path = repository / relative
        if os.path.lexists(path):
            if path.lstat().st_ctime < since:
                dirty[relative] = record
            continue
        # A missing test has no inode of its own: directory mtime alone is bumped by unrelated file writes,
        # so require both a post-start directory change and session deletion evidence to attribute it.
        existing = next(item for item in (path, *path.parents) if os.path.lexists(item))
        if (existing.lstat().st_ctime < since
                or staged_deletion_before(repository, relative, since)
                or not deleted_by_session(path, relative, deleted_paths, shell_commands)):
            dirty[relative] = record
    return {"head": head_at(repository, since), "dirty": dirty}


def test_changes(
    state: dict,
    repository: Path,
    project: Path,
    deletions: tuple[set[Path], list[str]] | None = None,
) -> str:
    """Test files changed in this checkout since the last report, named once; the snapshot then advances."""
    # ponytail: another session's test edits in the same checkout are reported here too.
    baseline = state["tests"].get(str(repository)) or test_baseline(repository, project, state["since"], deletions)
    current = {"head": commit(repository, "HEAD"), "dirty": dirty_tests(repository, project)}
    state["tests"][str(repository)] = current
    old_head, old_dirty = baseline.get("head"), baseline["dirty"]
    new_head, new_dirty = current["head"], current["dirty"]
    candidates = set(old_dirty) | set(new_dirty) | test_paths_between(repository, project, old_head, new_head)
    if not candidates:
        return ""
    added, changed, deleted = [], [], []
    for path in sorted(candidates):
        before = old_dirty[path] if path in old_dirty else blob_sha256(repository, old_head, path)
        after = new_dirty[path] if path in new_dirty else blob_sha256(repository, new_head, path)
        if before is None and after is not None:
            added.append(path)
        elif before is not None and after is None:
            deleted.append(path)
        elif before != after:
            changed.append(path)
    groups = {"added": added, "changed": changed, "deleted": deleted}
    parts = [f"{kind} {', '.join(paths)}" for kind, paths in groups.items() if paths]
    return f"PSE: tests {'; '.join(parts)}." if parts else ""


def check(event: dict[str, object]) -> tuple[list[str], list[str], list[str]]:
    """Prose that must be fixed, reports the reader must see, and advisories."""
    failures: list[str] = []
    reports: list[str] = []
    advisories: list[str] = []
    found = project_from(event)
    if found is None:
        return failures, reports, advisories
    repository, project, scientific_context = found
    transcript = transcript_file(event)
    path = state_path(event, repository, project)
    state, dated = load_state(path, transcript)
    if not dated:
        advisories.append("PSE found no session start time, so it reports test changes from now on.")
    if repository_role(scientific_context) is None and not state.get("role_noted"):
        reports.append(ROLE_CORRECTION)
        state["role_noted"] = True
    deletions: tuple[set[Path], list[str]] | None = None
    try:
        activity = session_activity(event, transcript) if transcript else None
        written = activity[0] if activity is not None else None
        if activity is not None:
            deletions = (activity[1], activity[2])
        if written is None and not state.get("transcript_noted"):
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
                    failures += violations(scientific, root=root)
                if ordinary:
                    advisories += violations(ordinary, root=root)
                advisories += identifier_warnings(paths, root=root)
    except (OSError, UnicodeError, ValueError, HookError, subprocess.TimeoutExpired) as exc:
        failures = []
        advisories.append(f"PSE prose check did not run: {exc}")
    try:
        if report := test_changes(state, repository, project, deletions):
            reports.append(report)
        if event.get("can_continue", True):  # otherwise nothing is delivered now; the next turn reports it
            save(path, state)
    except (OSError, UnicodeError, HookError, subprocess.TimeoutExpired) as exc:
        advisories.append(f"PSE test check did not run: {exc}")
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
        request = [] if failures else ["Include this PSE report in your final reply; it needs no other work:"]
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
