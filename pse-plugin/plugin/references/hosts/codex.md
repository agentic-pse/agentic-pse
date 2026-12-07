# Codex host reference

The PSE plugin is one shared payload for every host. Codex exposes
the same `pse:<skill>` skills, shared `references/`, and scientific assets;
this file records only Codex invocation, native interaction, installation, and
diagnostics. It does not add a second skill tree or require another host.

## Invoke and ask

Invoke a stage directly with `$pse:<skill>`, such as `$pse:setup` or
`$pse:review`. Shared skills own the scientific question, evidence, and claim
limits. Use Codex's native structured question input for a material choice
about role, purpose, method, evidence, authority, or delivery. If that native
input is unavailable, report the missing capability and pause only the dependent
action.

## Instruction discovery

Codex discovers the installed plugin's `skills/` directory from its native
plugin metadata and discovers project guidance from the repository's
`AGENTS.md` files. Confirm the actual installed entry and source with:

```bash
codex plugin list --json
```

The source checkout remains authoritative. Do not infer a source path from a
cache directory, and do not claim that a listed plugin means the current task
has loaded it or that hooks are trusted and active.

## Install and update

Add the Git marketplace, then install its `pse` entry:

```bash
codex plugin marketplace add https://github.com/tannerpolley/agentic-pse.git
codex plugin add pse@pse
```

The repository-root `.claude-plugin/marketplace.json` points to
`./pse-plugin/plugin`. The catalog under `pse-plugin/` remains available for
local checkouts. Use one catalog per host; both identify the same `pse@pse`.
These commands require read access to the repository; they do not change its
visibility.

Confirmed on 2026-11-10 by reading OpenAI's
[plugin packaging documentation](https://developers.openai.com/plugins/build/plugins#how-local-marketplaces-work)
and [CLI commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli),
and checking local `codex plugin --help`, `codex plugin add --help`, and
`codex plugin marketplace add --help`. Codex accepts Git URLs and a root Claude-compatible catalog. Sparse
paths limit checkout content; no catalog-subfolder selector was confirmed.
A fresh remote installation of this change has not been tested.

Codex reads the same native local marketplace catalog in the `pse-plugin/`
folder as Claude Code. Install PSE as `pse@pse` with that folder's absolute path:

```bash
codex plugin marketplace add <absolute-checkout>/pse-plugin
codex plugin add pse@pse
codex plugin list --json
codex plugin marketplace list --json
```

The catalog's only entry is the local `./plugin` source. Codex copies it into
its plugin cache, so rerun `codex plugin add pse@pse` to refresh the cache
after the source changes. Do not install a second copy through another
marketplace.

From the `pse-plugin/` folder of a source checkout (not from the installed plugin),
`sync-live.sh` wraps that install with the Zotero runtime and checks:

```bash
./scripts/sync-live.sh --check
./scripts/sync-live.sh --validate
```

`--check` builds and checks the Zotero runtime without changing host state.
`--validate` requires a committed source tree, installs the Zotero runtime,
runs the two commands above, and verifies that `pse@pse` is enabled from this
checkout with a current cache. It then refreshes and checks the
[Claude Code copy](claude.md) the same way. On failure it restores the prior Zotero runtime
and removes a marketplace or `pse@pse` install it created; an existing
`pse@pse` keeps the refreshed cache because a local marketplace keeps no prior
copy. Both modes report the source commit and payload hash for content
identity. They are not the ordinary offline source check and do not install
hooks automatically.

## Opt-in hooks and diagnostics

Hooks are separate user-owned runtime files and an explicit opt-in. Register
them once at user level (`--user`): they then run in every PSE repository and
worktree and stay silent outside a repository with `docs/scientific/CONTEXT.md`.
A repository registration (`--repo`) remains supported; do not keep both, or
each hook runs twice (`--remove` drops PSE registrations only). Run the
installer from the installed plugin root (the directory containing `skills/`);
from a pse-plugin source checkout, prefix the path with `plugin/`:

```bash
python3 scripts/workflow/install_pse_hooks.py --agent codex --user
python3 scripts/workflow/install_pse_hooks.py \
  --agent codex --remove --repo <absolute-repository>
python3 scripts/workflow/install_pse_hooks.py \
  --agent codex --diagnose --repo <absolute-repository>
python3 scripts/workflow/install_pse_hooks.py --check
```

The installer writes the stable runtime under
`$HOME/.local/share/pse/hooks` and registers handlers in either the user-level
`$HOME/.codex/hooks.json` (`--user`) or repository `.codex/hooks.json`
(`--repo`). It preserves unrelated configuration, replaces only recognized
PSE registrations, remains safe to repeat, and registers only `Stop`.
Installing or removing also drops the `SessionStart`, `SubagentStart`, and
`UserPromptSubmit` entries of earlier versions. At Stop, the hook checks
terminology on scientific prose this session wrote, reports advisories on other
prose edits and reader-facing identifiers, and notes an unconfirmed repository
role once. It dates the session from its
transcript and compares against what Git held then, so no session-start hook is
needed. A
changed installed runtime requires the explicit `--replace-runtime` guard.

Codex never runs a hook that lacks persisted trust. When running Codex headless
or through a host without an interactive hook review screen, use the installer's
trust step below. After
registering, the installer asks `codex app-server` (`hooks/list`, then one `config/value/write` upsert under
`hooks.state`) to record trust for exactly the PSE hooks it wrote to the
selected registration source, and prints which it trusted. It never adds trust
for other hooks. Codex keys trust by a hook's position, so when removing a PSE
entry moves one of your hooks, the installer carries over the trust that
unchanged hook already had. Codex ignores project hooks until the project itself is trusted;
user-level hooks remain independent of project trust. Trust is recorded in the
`CODEX_HOME` of the `codex` CLI the installer runs (`PSE_CODEX_BIN` selects
it), so run it with the same Codex home the agents use. Trust is keyed to the
absolute registration path; separate repository registrations in worktrees
have separate trust, while a user-level registration is shared. If the `codex` CLI is missing, the call fails or times out
(30 s), or Codex lists no PSE hooks, the registration stays and the installer
warns that Codex will skip the hooks until trusted (for example with `/hooks`
in the Codex TUI). `--diagnose` reports `codex_hook_trust` (`trusted`,
`untrusted`, or `unknown` when Codex is unavailable) without changing anything.
It checks active PSE hooks from both an existing repository
`.codex/hooks.json` and the user-level `.codex/hooks.json` under `--home`,
and lists each source path.

Plugin availability, native registration, enabled state, active-session
loading, trust, and observed hook execution are separate claims; installed
files and registrations do not prove observed execution. For the
exact fresh-session check, open a new Codex session in the repository, confirm
`/hooks` lists the PSE Stop hook as trusted, then have the agent create a new
scratch file `docs/scientific/pse-hook-check-<random>.md`, never an existing
path, containing `The schema changed.` and finish its turn: the hook returns the
agent to work with `avoid 'schema'`. Then delete only that scratch file.

A trusted user-level (`--user`) registration also runs in headless
`codex exec --json` sessions and resumed turns, including in newly created Git
worktrees. A repository `.codex/hooks.json` is skipped in such a worktree even
when the worktree inherits project trust, because hook trust is keyed to the
absolute path of that `hooks.json` file, so headless agents that create
worktrees need the user-level registration.
