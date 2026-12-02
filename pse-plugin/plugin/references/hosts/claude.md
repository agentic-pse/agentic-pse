# Claude Code host reference

The PSE plugin is one shared payload for Claude Code and Codex. Claude Code
discovers the same `pse:<skill>` skills, shared `references/`, and scientific
assets. This file records only Claude Code invocation, native interaction,
installation, and diagnostics; it does not copy skills or create generated
agents.

## Invoke and ask

Invoke a stage directly with `/pse:<skill>`, such as `/pse:setup` or
`/pse:review`. Use Claude Code's native structured question prompt for a
material choice about role, purpose, method, evidence, authority, or delivery.
If that native input is unavailable, report the missing capability and pause
only the dependent action.

Claude Code native subagents are optional execution tools. Use them only for
independently bounded work; they are not a required PSE phase, staffing policy,
or generated role definition. If unavailable, continue directly and report the
limitation when it matters.

## Instruction discovery

Claude Code discovers plugin skills from the plugin's native metadata and
project guidance from `CLAUDE.md`. Preserve existing guidance and ensure the
repository root `CLAUDE.md` contains the native import:

```text
@AGENTS.md
```

That import is required before claiming automatic loading of the shared
`AGENTS.md` guidance. A plugin listing does not by itself prove that the
current task loaded the plugin, trusted the repository, or activated hooks.

For disposable local development, load the source directory in place from
the `pse-plugin/` folder of a source checkout:

```bash
claude --plugin-dir <absolute-checkout>/pse-plugin/plugin
claude --plugin-dir plugin plugin details pse@inline
```

The `plugin details` result is the CLI-observed source root and skill
discovery. Hash the observed `plugin/` content for source comparison; do not
require Codex's deployment-root identity file for an inline or local-directory
load.

## Install and update

Add the Git marketplace, then install its `pse` entry:

```bash
claude plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
claude plugin install pse@pse
```

The repository-root `.claude-plugin/marketplace.json` points to
`./pse-plugin/plugin`. The catalog under `pse-plugin/` remains available for
local checkouts. Use one catalog per host; both identify the same `pse@pse`.
These commands require read access to the repository; they do not change its
visibility.

Confirmed on 2026-11-10 by reading the official
[marketplace command reference](https://code.claude.com/docs/en/plugins/cli-reference#plugin-marketplace-add)
and [relative plugin source rules](https://code.claude.com/docs/en/plugins/marketplace-reference#relative-path-plugin-source),
and checking local `claude plugin marketplace add --help`. Git URLs load a
root catalog; entry paths resolve from that root. No catalog-subfolder selector
was confirmed, so the root catalog supplies the Git route. A fresh remote
installation of this change has not been tested.

The `pse-plugin/` folder contains the native local marketplace catalog. With
that folder's absolute path, use Claude Code's marketplace commands:

```bash
claude plugin marketplace add <absolute-checkout>/pse-plugin
claude plugin install pse@pse
claude plugin marketplace update pse
claude plugin update pse@pse
claude plugin list --json
claude plugin marketplace list --json
```

The catalog's only entry is the local `./plugin` source. A local source can be
observed in place during development without reinstalling; an installed
marketplace copy still needs the host's update command when that is how it is
loaded. The Codex [`sync-live.sh --validate`](codex.md) also runs those two
update commands for every Claude Code config home that registers the `pse`
marketplace (`~/.claude` and `~/.t3/provider-homes/claude` by default, or the
`PSE_CLAUDE_CONFIG_DIRS` list), then checks each copy against the source
payload; without the `claude` CLI it skips that step.
`claude plugin validate plugin --json`, run from the source checkout
root, is a native metadata check;
version or author warnings do not authorize adding release numbers to the PSE
manifests.

## Opt-in hooks and diagnostics

Hooks are separate user-owned runtime files and an explicit opt-in. Register
them once at user level (`--user`): they then run in every PSE repository and
worktree and stay silent outside a repository with `docs/scientific/CONTEXT.md`.
A repository registration (`--repo`) remains supported; do not keep both, or
each hook runs twice (`--remove` drops PSE registrations only). Run the
installer from the installed plugin root (the directory containing `skills/`);
from a pse-plugin source checkout, prefix the path with `plugin/`:

```bash
python3 scripts/workflow/install_pse_hooks.py --agent claude --user
python3 scripts/workflow/install_pse_hooks.py \
  --agent claude --remove --repo <absolute-repository>
python3 scripts/workflow/install_pse_hooks.py \
  --agent claude --diagnose --repo <absolute-repository>
python3 scripts/workflow/install_pse_hooks.py --check
```

The installer writes the stable runtime under
`$HOME/.local/share/pse/hooks` and the repository registration under
`.claude/settings.json`. It preserves unrelated configuration, removes only
recognized PSE registrations, keeps each handler's `statusMessage`, remains
safe to repeat, and keeps the four `SessionStart`, `SubagentStart`,
`UserPromptSubmit`, and `Stop` events. `SessionStart` supplies the full stance
and skill routing on startup, resume, clear, and compaction. Subagent entry gets the stance and routing; user prompts get
only prompt-specific skill routing. At Stop, the hook checks terminology on
scientific prose this session wrote, reports advisories on other prose edits,
and reports test-file changes. A changed installed runtime requires
the explicit `--replace-runtime` guard. Plugin discovery, native registration,
enabled state, active-session loading, trust, and observed hook execution are
separate claims; installed files and registrations do not prove host trust or
observed execution. For the exact fresh-session check, close the current
Claude Code session, open a new session in the repository with the plugin
loaded, and verify that `SessionStart` prints the PSE stance with the repository
role, confirmed agent role, and the `AGENTS.md` PSE Protocol pointer.
