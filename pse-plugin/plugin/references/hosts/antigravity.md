# Antigravity host reference

The PSE plugin is one shared payload for every host. Antigravity discovers the
same skills, shared `references/`, and scientific assets. This file records
only Antigravity invocation, native interaction, installation, and diagnostics.

## Invoke and ask

Describe the task, or name the stage as `pse:<skill>`, such as `pse:setup` or
`pse:review`. Antigravity lists each skill under its own name (`setup`,
`review`) and loads the full `SKILL.md` only when it is used. Use the native
`ask_question` tool for a material choice about role, purpose, method,
evidence, authority, or delivery. If that tool is unavailable, report the
missing capability and pause only the dependent action.

## Instruction discovery

Antigravity reads `AGENTS.md` and `GEMINI.md` natively in every folder from the
working directory up to the repository root. The managed PSE Protocol in root
`AGENTS.md` therefore loads without an import file or a copy in `GEMINI.md`.
Each rule file is cut at 24,000 bytes, so keep the protocol near the top, where
Setup places it.

## Install and update

Install the plugin for every project from a source checkout with the
Antigravity CLI (`agy`; some installs name it `antigravity`):

```bash
git clone https://github.com/tannerpolley/agentic-pse.git
agy plugin validate agentic-pse/pse-plugin/plugin
agy plugin install agentic-pse/pse-plugin/plugin
agy plugin list
```

`install` copies the directory to `~/.gemini/config/plugins/pse`. Run it again
after updating the checkout; it replaces the copy. `agy plugin disable pse` and
`agy plugin uninstall pse` switch it off or remove it. `validate` warns that
`plugin.json` has no version. PSE identifies content by source commit, so the
warning does not authorize adding release numbers.

Without the CLI, or to share PSE through one repository, use the root
`install.sh` helper:

```bash
./install.sh --target ~/.gemini/config/plugins/pse
./install.sh --target <project>/.agents/plugins/pse
```

| Location | Scope | What Antigravity reads |
|---|---|---|
| `~/.gemini/config/plugins/pse` | Every project | The whole plugin |
| `<project>/.agents/plugins/pse` | One repository | The whole plugin |
| `~/.gemini/config/skills` | Every project | `<skill>/SKILL.md`, one folder deep |
| `<project>/.agents/skills` | One repository | `<skill>/SKILL.md`, one folder deep |

Use a plugin location. The two `skills` folders are searched one folder deep, so
a complete PSE directory placed inside one is not found, and a single skill
copied there loses its links to `references/`, `BANNED.md`, and `scripts/`. To
keep PSE somewhere else, list its skills folder in `~/.gemini/config/skills.json`
or `<project>/.agents/skills.json`:

```json
{"entries": [{"path": "~/.local/share/agentic-pse/skills"}]}
```

Choose one method; two copies list every skill twice.

Confirmed on 2026-12-03 with Antigravity CLI 1.5.21 in an empty home directory:
`plugin validate`, `install`, repeated `install`, `list`, and `uninstall`, and
discovery of a copy or symlink made by `install.sh` in the user plugin folder.
`plugin list` does not show plugins in a project's `.agents/plugins`; loading
from there and from `skills.json` follows Antigravity's customization guide and
has not been observed.

## Opt-in hook and diagnostics

The hook is a separate user-owned file and an explicit opt-in; installing the
plugin does not enable it. Register it once at user level (`--user`): it then
runs in every PSE repository and worktree and stays silent outside a repository
with `docs/scientific/CONTEXT.md`. A repository registration (`--repo`) remains
supported; do not keep both, or the hook runs twice. Run the installer from the
installed plugin root (the directory containing `skills/`); from a pse-plugin
source checkout, prefix the path with `plugin/`:

```bash
python3 scripts/workflow/install_pse_hooks.py --agent antigravity --user
python3 scripts/workflow/install_pse_hooks.py \
  --agent antigravity --remove --repo <absolute-repository>
python3 scripts/workflow/install_pse_hooks.py \
  --agent antigravity --diagnose --repo <absolute-repository>
python3 scripts/workflow/install_pse_hooks.py --check
```

The installer writes the stable runtime under `$HOME/.local/share/pse/hooks` and
one named hook, `pse-test-gate`, in `~/.gemini/config/hooks.json` (`--user`) or
`<repository>/.agents/hooks.json` (`--repo`). PSE owns that name: installing
replaces the entry, removing deletes it, and every other named hook is
preserved. An `"enabled": false` you set on the entry survives reinstalling.
Antigravity documents no separate trust step for hooks. A changed installed runtime
requires the explicit `--replace-runtime` guard.

The hook registers only `Stop`. It checks terminology on scientific prose this
conversation wrote, gives advisories on other prose and reader-facing
identifiers, and notes an unconfirmed repository role once. It also notes once
per conversation, without editing files, a managed `AGENTS.md` block that needs
a Setup refresh or a broken `.agents/role-models.json` link. It reads the
conversation's transcript for the start time and the files the agent wrote, and
takes the starting content from Git. Antigravity's Stop result can only let the
agent stop or continue it with a reason, so:

- prose that must be fixed continues the agent with the findings;
- an unreadable transcript, an unconfirmed repository role, or setup drift
  continues it once per conversation to state the notice in its final reply;
- other advisories accompany those messages and otherwise go to the hook's
  standard error; and
- the hook continues a turn at most once, and never after a cancelled or failed
  run. A notice held back for that reason appears at the next turn.

The CLI keeps a complete `transcript_full.jsonl` beside the shortened
`transcript.jsonl` that it names to hooks; the hook prefers the complete one.
Work done by Antigravity subagents is recorded in their own conversations and is
not attributed to the conversation that started them.

Plugin discovery, registration, enabled state, and observed hook execution are
separate claims; installed files do not prove observed execution. For the exact
fresh-session check, open a new conversation in the repository, then have the
agent create a new scratch file `docs/scientific/pse-hook-check-<random>.md`,
never an existing path, containing `The schema changed.` and finish its turn:
the hook returns the agent to work with `avoid 'schema'`. Then delete only that
scratch file.

A user-level (`--user`) registration also runs in headless
`agy --print --output-format json` sessions, in newly created Git worktrees, and
in resumed `--conversation` turns, continuing the agent on flagged scientific
prose. When the hook continues a headless JSON turn, the `response` field joins
the assistant text from before and after the continuation.
