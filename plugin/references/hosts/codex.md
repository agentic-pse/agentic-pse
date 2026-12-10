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
codex plugin marketplace add https://github.com/agentic-pse/agentic-pse.git
codex plugin add pse@pse
# Companion plugins from the same catalog:
# codex plugin add pse-visualize@pse
# codex plugin add pse-sources@pse
```

The repository-root `.claude-plugin/marketplace.json` points `pse` to `./plugin`
and lists `git-subdir` entries for
[`pse-visualize`](https://github.com/agentic-pse/pse-visualize) and
[`pse-sources`](https://github.com/agentic-pse/pse-sources) (each companion
repository also ships its own standalone root catalog).
These commands require read access to the repository; they do not change its
visibility.

Confirmed on 2026-11-10 by reading OpenAI's
[plugin packaging documentation](https://developers.openai.com/plugins/build/plugins#how-local-marketplaces-work)
and [CLI commands](https://learn.chatgpt.com/docs/developer-commands?surface=cli),
and checking local `codex plugin --help`, `codex plugin add --help`, and
`codex plugin marketplace add --help`. Codex accepts Git URLs and a root Claude-compatible catalog. Sparse
paths limit checkout content; no catalog-subfolder selector was confirmed.
A fresh remote installation of this change has not been tested.

Codex reads the same native local marketplace catalog in the repository root
as Claude Code. Install PSE as `pse@pse` with that checkout's absolute path:

```bash
codex plugin marketplace add <absolute-checkout>
codex plugin add pse@pse
codex plugin list --json
codex plugin marketplace list --json
```

The catalog serves `pse` from the local `./plugin` source alongside `git-subdir`
entries for the sibling repositories. Codex copies it into
its plugin cache, so rerun `codex plugin add pse@pse` to refresh the cache
after the source changes. Do not install a second copy through another
marketplace.

From the root of a source checkout (not from the installed plugin),
`sync-live.sh` stages, validates, and refreshes `pse@pse`:

```bash
./scripts/sync-live.sh --check
./scripts/sync-live.sh --validate
```

`--check` validates the source tree and stages the `pse` payload without changing
host state. `--validate` requires a committed source tree, adds or updates `pse@pse`
in Codex, and verifies that `pse@pse` matches this checkout's payload. It then
refreshes and checks registered [Claude Code copies](claude.md) and refreshes
installed user Stop-hook registrations. On failure it removes any marketplace or
`pse@pse` install it created; an existing `pse@pse` keeps the refreshed cache
because a local marketplace keeps no prior copy. Both modes report the source
commit and payload hash for content identity. They are not the ordinary offline
source check and do not install hooks automatically.

### Flat skills without the plugin

To install only chosen feature packs, copy flat skills into the Codex user
skills folder with the root `install.py` (any OS, Python 3.11+ standard
library only; on native Windows run `py install.py`):

```bash
python3 install.py --layout flat --target ~/.codex/skills --packs core,study
```

Skills then appear as `pse-<skill>` (invoke `$pse-setup`) beside shared
guidance in `pse-shared/`; each `agents/openai.yaml` prompt is rewritten to the
same name. Rerun with other `--packs`, `--include-skills`, or
`--exclude-skills` to add or remove skills; only folders recorded in the
`pse-shared/.pse-install-manifest.json` are removed. The [generic host reference](generic.md#flat-layout-with-feature-packs)
lists every option. Use either `pse@pse` or a flat install, not both. A flat
install is not refreshed by `sync-live.sh`; rerun `install.py` after updating
the checkout.

## Opt-in hooks and diagnostics

Install, diagnose, and observe the hook as the shared
[PSE Stop hook](stop-hooks.md) reference says, with `--agent codex`. The
installer registers handlers in either the user-level `$HOME/.codex/hooks.json`
(`--user`) or repository `.codex/hooks.json` (`--repo`).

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

For the fresh-session check, confirm that `/hooks` lists the PSE Stop hook as
trusted before writing the scratch file.

A trusted user-level registration also runs in headless `codex exec --json`
sessions and resumed turns, including in newly created Git worktrees. A
repository `.codex/hooks.json` is skipped in such a worktree even when the
worktree inherits project trust, because hook trust is keyed to the absolute
path of that `hooks.json` file, so headless agents that create worktrees need
the user-level registration.
