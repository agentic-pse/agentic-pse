# Claude Code host reference

The PSE plugin is one shared payload for every host. Claude Code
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
loaded. The local [`sync-live.sh --validate`](codex.md) helper also runs those two
update commands for every Claude Code config home that registers the `pse`
marketplace (`~/.claude` and the active `CLAUDE_CONFIG_DIR` by default, or the
`PSE_CLAUDE_CONFIG_DIRS` list, separated like `PATH`),
then checks each copy against the source payload; without the `claude` CLI it
skips that step.
`claude plugin validate plugin --json`, run from the source checkout
root, is a native metadata check;
version or author warnings do not authorize adding release numbers to the PSE
manifests.

## Opt-in hooks and diagnostics

Install, diagnose, and observe the hook as the shared
[PSE Stop hook](stop-hooks.md) reference says, with `--agent claude`. A
repository registration lives in `.claude/settings.json`; the installer keeps
each handler's `statusMessage`. For the fresh-session check, confirm that
`/hooks` lists the PSE Stop hook before writing the scratch file.

A user-level registration also runs in headless
`claude --print --output-format json` sessions, keeps checking on resumed
sessions, and leaves the JSON output intact.
