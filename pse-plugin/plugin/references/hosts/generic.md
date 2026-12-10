# Generic agent and IDE host reference

Agentic PSE uses plain Markdown skills (`SKILL.md`), shared references
(`references/`), project records (`AGENTS.md` and `docs/pse/`), and
standard Python scripts. Any coding agent or IDE that reads Markdown files and
runs shell commands can use the full skill surface without a specific
provider, model, or plugin marketplace.

This guide covers hosts such as Cursor, OpenCode, Windsurf, GitHub Copilot, and
custom local agent setups. For native plugin installation and the opt-in hook,
see [Claude Code](claude.md), [Codex](codex.md), and
[Antigravity](antigravity.md).

## Install the plugin files

Clone the repository and run the root `install.py` helper. It needs only
Python 3.11 or newer and its standard library, so the same commands work on
Linux, macOS, and native Windows (use `py install.py` or `python install.py`
there). `./install.sh` forwards every option to it.

```bash
git clone https://github.com/tannerpolley/agentic-pse.git
cd agentic-pse
python3 install.py --target ~/.local/share/agentic-pse
```

This default `plugin` layout copies the whole `pse-plugin/plugin/` directory.
Use `--symlink` (Linux and macOS) to track a local checkout directly, or
`--dry-run` to preview the operation before writing:

```bash
python3 install.py --symlink --target ~/.local/share/agentic-pse --dry-run
python3 install.py --symlink --target ~/.local/share/agentic-pse
```

Keep a `plugin` install intact rather than copying individual `SKILL.md` files
on their own. Each skill links to shared guidance under `../../references/` and
`../../BANNED.md` and runs helper scripts under `scripts/`.

### Flat layout with feature packs

Hosts that read skills one folder deep (`<skills-root>/<name>/SKILL.md`) take
the `flat` layout instead. Point `--target` at that skills root:

```bash
python3 install.py --list-packs
python3 install.py --layout flat --target <project>/.cursor/skills --packs core,figures
python3 install.py --layout flat --target <project>/.cursor/skills --packs all --exclude-skills beamer
```

Each selected skill becomes `<skills-root>/pse-<skill>/SKILL.md`, named
`pse-<skill>` so the name matches its folder, and shared guidance, scripts, and
assets go to `<skills-root>/pse-shared/`. Links inside each `SKILL.md` are
rewritten to `../pse-shared/`, and `<plugin>` in command examples becomes
`<pse-shared>`.

- `--packs` takes pack names from `--list-packs`, or `all`; the `core` pack is
  always installed. `--list-packs --json` prints the same list for scripts.
- `--include-skills` and `--exclude-skills` add or drop single skills; `setup`
  cannot be excluded.
- The flowsheet symbol library ships only when `flowsheet` or `touying` is selected.
- Rerun with a different selection to add or remove packs. The installer
  records what it owns in `pse-shared/.pse-install-manifest.json` and removes
  only those `pse-*` folders; other skills in the same root are left alone. It
  refuses to overwrite an unrecorded `pse-*` folder unless you pass `--force`.
- `--symlink` is a `plugin`-layout option; the flat layout always copies.

Common skill locations:

| Host or IDE | Plugin-layout `--target` | Flat-layout `--target` |
|---|---|---|
| Shared local directory | `~/.local/share/agentic-pse` | |
| Cursor | `<project>/.cursor/skills/pse` | `<project>/.cursor/skills` |
| OpenCode | `<project>/.opencode/skills/pse` | `<project>/.opencode/skills` |
| Windsurf | `<project>/.windsurf/skills/pse` | `<project>/.windsurf/skills` |
| GitHub Copilot | `<project>/.github/skills/pse` | `<project>/.github/skills` |

## Wire project instructions

Run the readiness and project setup commands from the installed plugin root
(the directory containing `skills/` and `scripts/`), or from `pse-shared/` in
a flat install:

```bash
python3 scripts/workflow/check_readiness.py
python3 scripts/workflow/setup_scientific_project.py --repo <project-root> --reconcile
```

After reviewing the preview, run the setup command with `--approve` and the
confirmed `--role` (`analysis`, `tool`, or `hybrid`), `--agent-role`, and
`--responsibilities`. Setup writes `docs/pse/README.md`,
`docs/pse/CONTEXT.md`, and the managed `<!-- PSE:BEGIN PROTOCOL -->`
section in root `AGENTS.md`. On shared or upstream repositories, prefer the
`skills-only` [footprint](../workflow/setup-maintenance.md#footprints), which
writes none of them.

If your host reads a different root instruction file instead of `AGENTS.md`
(such as `.cursorrules` or `.github/copilot-instructions.md`),
keep `AGENTS.md` as the single source of the managed protocol and add a short
pointer in that host file instructing the agent to read `AGENTS.md` and the
installed `skills/` directory (or the `pse-*` skill folders of a flat install).

## Invoke skills and checks

When your host discovers `SKILL.md` directories natively, invoke a stage by
name (for example `pse:setup`, `pse:design`, `pse:build`, `pse:analyze`,
`pse:review`, or `pse:write`); a flat install names them `pse-setup`,
`pse-design`, and so on. Otherwise, tell the agent directly which skill file to
follow:

> Read `<installed-pse>/skills/design/SKILL.md` and follow its instructions
> for this repository.

The automated Stop hook is specific to Claude Code, Codex, and Antigravity. On
other hosts, rely on the managed `AGENTS.md` protocol and run the prose checker
directly when reviewing scientific writing:

```bash
python3 <installed-pse>/scripts/workflow/check_prose.py <files-or-directories>
```
