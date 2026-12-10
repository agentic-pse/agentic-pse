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
the root of a source checkout:

```bash
claude --plugin-dir <absolute-checkout>/plugin
claude --plugin-dir plugin plugin details pse@inline
```

The `plugin details` result is the CLI-observed source root and skill
discovery. Hash the observed `plugin/` content for source comparison; do not
require Codex's deployment-root identity file for an inline or local-directory
load.

## Install and update

Add the Git marketplace, then install its `pse` entry:

```bash
claude plugin marketplace add https://github.com/agentic-pse/agentic-pse.git
claude plugin install pse@pse
# Companion plugins from the same catalog:
# claude plugin install pse-visualize@pse
# claude plugin install pse-sources@pse
```

The repository-root `.claude-plugin/marketplace.json` points `pse` to `./plugin`
and lists `git-subdir` entries for
[`pse-visualize`](https://github.com/agentic-pse/pse-visualize) and
[`pse-sources`](https://github.com/agentic-pse/pse-sources) (each companion
repository also ships its own standalone root catalog).
These commands require read access to the repository; they do not change its
visibility.

Confirmed on 2026-11-10 by reading the official
[marketplace command reference](https://code.claude.com/docs/en/plugins/cli-reference#plugin-marketplace-add)
and [relative plugin source rules](https://code.claude.com/docs/en/plugins/marketplace-reference#relative-path-plugin-source),
and checking local `claude plugin marketplace add --help`. Git URLs load a
root catalog; entry paths resolve from that root. No catalog-subfolder selector
was confirmed, so the root catalog supplies the Git route. A fresh remote
installation of this change has not been tested.

The repository root contains the native local marketplace catalog. With
that checkout's absolute path, use Claude Code's marketplace commands:

```bash
claude plugin marketplace add <absolute-checkout>
claude plugin install pse@pse
claude plugin marketplace update pse
claude plugin update pse@pse
claude plugin list --json
claude plugin marketplace list --json
```

The catalog serves `pse` from the local `./plugin` source alongside `git-subdir`
entries for the sibling repositories. A local source can be
observed in place during development without reinstalling; an installed
marketplace copy still needs the host's update command when that is how it is
loaded. The local [`sync-live.sh --validate`](codex.md) helper also runs those two
update commands for every Claude Code config home that registers the `pse`
marketplace (`~/.claude` and the active `CLAUDE_CONFIG_DIR` by default, or the
`PSE_CLAUDE_CONFIG_DIRS` list, separated like `PATH`),
then checks each copy against the source payload; without the `claude` CLI it
skips that step.
`claude plugin validate . --json` and `claude plugin validate plugin --json`,
run from the source checkout root, are native metadata checks;
version or author warnings do not authorize adding release numbers to the PSE
manifests.

### Flat skills without the plugin

To install only chosen feature packs, copy flat skills into a Claude Code
skills folder with the root `install.py` (any OS, Python 3.11+ standard
library only; on native Windows run `py install.py`):

```bash
python3 install.py --layout flat --target ~/.claude/skills --packs core,study
python3 install.py --layout flat --target <project>/.claude/skills --packs all
```

Skills then appear as `pse-<skill>` (invoke `/pse-setup`) beside shared
guidance in `pse-shared/`. Rerun with other `--packs`, `--include-skills`, or
`--exclude-skills` to add or remove skills; only folders recorded in the
`pse-shared/.pse-install-manifest.json` are removed. The [generic host reference](generic.md#flat-layout-with-feature-packs)
lists every option. Use either the plugin or a flat install, not both, or each
skill is listed twice. A flat install is not refreshed by `sync-live.sh`; rerun
`install.py` after updating the checkout.

## Opt-in hooks and diagnostics

Install, diagnose, and observe the hook as the shared
[PSE Stop hook](stop-hooks.md) reference says, with `--agent claude`. A
repository registration lives in `.claude/settings.json`; the installer keeps
each handler's `statusMessage`. For the fresh-session check, confirm that
`/hooks` lists the PSE Stop hook before writing the scratch file.

A user-level registration also runs in headless
`claude --print --output-format json` sessions, keeps checking on resumed
sessions, and leaves the JSON output intact.
