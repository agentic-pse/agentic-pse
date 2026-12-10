# PSE Stop hook

PSE registers one optional `Stop` hook for Claude Code, Codex, and Antigravity.
This reference owns what the hook checks, how to install and diagnose it, and
how to observe it. Each host reference adds only where that host stores the
registration, how it trusts hooks, and how it reports the result:
[Claude Code](claude.md#opt-in-hooks-and-diagnostics),
[Codex](codex.md#opt-in-hooks-and-diagnostics), and
[Antigravity](antigravity.md#opt-in-hook-and-diagnostics).

## What the hook checks

At Stop, the hook checks terminology on scientific prose the session wrote,
reports advisories on other prose edits and reader-facing identifiers, and
notes an unconfirmed repository role once. It dates the session from its
transcript and compares against what Git held then, so no session-start hook is
needed. It stays silent outside a repository with `docs/pse/CONTEXT.md` (or a
legacy `docs/scientific/CONTEXT.md`). A block that Setup recorded as unwanted
(`instruction targets: none`) is not drift.

**Authority comes from Git, not the transcript:** the hook also runs the
[analysis authority check](../workflow/analysis-sets.md#analysis-authority) on
the staged tree, whatever the prose gate or workflow rigor, and reports
findings such as a force-added `.pse-runs/` file, an unlisted file under an
enrolled `results/`, or a stale fingerprint. Because it reads Git objects, a
session without a readable transcript gets the same verdict. Each new verdict
is reported once per session and never blocks; repository CI is the merge
gate. A runtime installed before the checker shipped reports that it is
missing until `--replace-runtime` updates it.

**Refresh only the managed block safely:** when the managed block in root
`AGENTS.md` differs from the rendered one, the hook rewrites that block alone,
provided the file is committed with no staged edit. Unstaged text outside the
markers is kept byte for byte, and an earlier uncommitted refresh does not
block a later one; uncommitted edits inside the managed block itself are
replaced. It edits nothing else, only
reporting drift, when the block is missing, malformed, or legacy `CSE`, or when
the file has staged edits, is untracked, a symlink, or unwritable. It notes
either outcome once per session, and does not edit on a Stop that cannot
deliver the notice.

## Install, move, and diagnose

**One registration per host:** hooks are separate user-owned runtime files and
an explicit opt-in; installing the plugin does not enable them. Register once at
user level (`--user`) so the hook runs in every PSE repository and worktree. A
repository registration (`--repo`) remains supported, but do not keep both, or
the hook runs twice; `--remove` drops PSE registrations only.

Run the installer from the installed plugin root `<plugin>` (the directory
containing `skills/`; `pse-plugin/plugin` in a source checkout), with `<host>`
set to `claude`, `codex`, or `antigravity`:

```bash
python3 <plugin>/scripts/workflow/install_pse_hooks.py --agent <host> --user
python3 <plugin>/scripts/workflow/install_pse_hooks.py \
  --agent <host> --remove --repo <absolute-repository>
python3 <plugin>/scripts/workflow/install_pse_hooks.py \
  --agent <host> --diagnose --repo <absolute-repository>
python3 <plugin>/scripts/workflow/install_pse_hooks.py --check
```

The installer writes the stable runtime under `$HOME/.local/share/pse/hooks`,
preserves unrelated configuration, replaces only recognized PSE registrations,
remains safe to repeat, and registers only `Stop`. Installing or removing also
drops the `SessionStart`, `SubagentStart`, and `UserPromptSubmit` entries of
earlier versions. A changed installed runtime requires the explicit
`--replace-runtime` guard.

## Observe the hook

**Installed is not observed:** plugin discovery, native registration, enabled
state, active-session loading, trust, and observed hook execution are separate
claims. Installed files and registrations do not prove host trust or observed
execution.

For the exact fresh-session check, open a new session in the repository and
complete the host's listing step, if it has one. Then have the agent create a
new scratch file `docs/pse/pse-hook-check-<random>.md`, never an
existing path, containing `The schema changed.` and finish its turn: the hook
returns the agent to work with `avoid 'schema'`. Then delete only that scratch
file.

A user-level registration also runs in headless JSON sessions, in resumed
sessions, and in newly created Git worktrees, returning the agent to revise
flagged scientific prose.
