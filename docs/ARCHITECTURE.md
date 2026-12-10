# Agentic PSE architecture

This document owns the repository layout, the skill and reference structure,
the files Setup writes, and the architectural decisions. The
[plugin README](../plugin/README.md) owns installation and use; the
[contributor guide](CONTRIBUTING.md) owns validation.

## Repository and plugin layout

```text
.claude-plugin/marketplace.json   Root marketplace catalog (points to ./plugin)
install.py                        Stdlib installer (Linux, macOS, Windows): plugin or flat pack layouts
install.sh                        POSIX shim forwarding to install.py
kit.lock.json                     SHA-256 lockfile of payload and repository kit files
plugin/                           Installable payload (staged by scripts/package_inventory.py)
  .claude-plugin/ .codex-plugin/ .antigravity-plugin/   Host plugin metadata
  kit/                            Canonical shared kit (CONTRACT.md, BANNED.md, pse_contract.py, check_prose.py, manuscript_text.py)
  README.md                       Plugin user guide
  packs.json                      Feature-pack membership, routing lines, and per-skill extra_assets
  skills/<skill>/SKILL.md         Callable skills (pse:<skill>) and agents/openai.yaml
  references/
    workflow/                     Operating model, method, testing, domain standards, review, writing
    sources/                      Zotero Companion, bibliography snapshot, figure plot types
    visualize/                    Plotting, LaTeX, process diagrams, Quarto, slide decks, release QA
    hosts/                        Host guides and the shared Stop-hook reference
  assets/                         Project templates, process-symbol library, Matplotlib/LaTeX/Quarto starters
  scripts/{workflow,sources,visualize}/   Deterministic checks, setup, hooks, citation and figure tools
examples/                         Worked tool and analysis studies (outside the payload)
scripts/                          Offline validation, package inventory, kit lock/sync, local sync helpers
tests/                            Front-door, doctrine, trigger, example, installation, and safeguard tests
pse-zotero/                       Optional source-linked Zotero and scientific data companion
```

Installed payloads are identified by source commit and SHA-256 tree hash
(`scripts/package_inventory.py`), not release numbers.

## Skills

All 21 skills share one `pse:<skill>` namespace:

| Group | Skills | Role |
|---|---|---|
| Research and design | `setup`, `research`, `diagnose`, `design` | Prepare records, inspect sources and failures, and settle equations, methods, and checks before code |
| Execute and deliver | `build`, `analyze`, `write` | Implement models, run studies with retained records, and write from accepted evidence |
| Independent checks | `review`, `prose`, `audit` | Check scientific support, writing quality, and practice leanness |
| Sources | `zotero`, `data`, `digitize` | Return source-linked evidence, data lineage, and digitized figure values |
| Visualize | `plot`, `tikz`, `flowsheet`, `latex`, `quarto`, `beamer`, `touying` | Render figures, diagrams, documents, decks, and posters from retained values |
| Ecosystem | `idaes` | Apply IDAES-family conventions and preflight upstream pull requests (`upstream_preflight.py`) |

PSE does not divide, assign, or route work between agents; that belongs to the
user and their host. Source and Visualize skills return outputs to the invoking
stage rather than adding workflow phases.

## Feature packs and install layouts

`plugin/packs.json` owns membership of the six packs: `core` (always on),
`study`, `figures`, `sources`, `writing`, and `idaes` (`auto`: on only where a
repository or install names it). `install.py` reads it for the `flat` layout
(`--packs`, `--include-skills`, `--exclude-skills`; one `pse-<skill>/` per
skill plus `pse-shared/`, with the process-symbol library only when `flowsheet`
or `touying` is selected). The default `plugin` layout carries every skill. A repository's
`pse packs:` settings scope the managed protocol's routing lines.

## Thin skills, single-owner references

Each `SKILL.md` stays under 12 KB and declares `pse-routing.direct` and
`pse-routing.conditional` references, loading conditional ones only on their
stated trigger. Every principle has one owning reference under
`plugin/references/`; skills and other references link to it rather than copy
it. Engineering standards (ASME V&V, CAPE-OPEN, GUM, AACE, ISO 10628) are
aligned with in the owning domain references, never certified. Cited works
resolve in `references/workflow/literature-sources.md`.

## Setup write surface

`plugin/scripts/workflow/setup_scientific_project.py` previews before writing.
`--detect` prints read-only JSON (remotes, ecosystem organizations, PR
template disclosure, Python stack, documents, records, OS, installed
`prommis-*` skills) with a recommended footprint and packs. Footprint
`skills-only` writes nothing; `local` lists every file it will write in
`.git/info/exclude` first; `committed` writes tracked files. `skills-only` is
the recommendation for shared or upstream repositories. The last two write
only `docs/pse/README.md`, a role-aware `docs/pse/CONTEXT.md` (from
`CONTEXT.md` or `CONTEXT-tool.md`), the managed `<!-- PSE:BEGIN PROTOCOL -->`
section in root `AGENTS.md`, thin host pointers chosen with
`--instruction-targets` (`none` is recorded in `CONTEXT.md` so the absent block
is not drift), and the optional records the investigator selects.
`plugin/kit/pse_contract.py` (re-exported by `pse_hook_common.py`) owns records discovery: `docs/pse/` first, then a legacy
`docs/scientific/`. An approved `--refresh` also removes redundant managed
`.git/info/exclude` entries and, when separately approved, empty repo-local
hook shells; `--refresh --migrate-records-dir` moves legacy records. Analysis sets live under
`analyses/<short-id>/`; the main model stays in its natural owner. `--detect`
and `--refresh` also report analysis authority findings and unenrolled study
folders without writing `analyses/`.

## Deterministic checks and the opt-in hook

Validation runs offline with Python (`PyYAML`, `NumPy`, `SciPy`), Git, Bash, and
`ripgrep`. User-facing checks (`check_readiness.py`, `plugin/kit/check_prose.py`,
`check_dataset.py`, `verify_citations.py`, `submission_preflight.py`, `latex_visual_qa.py`,
`upstream_preflight.py`, `check_analysis_authority.py`) live under `plugin/kit/` and `plugin/scripts/`.
`check_analysis_authority.py` validates `analyses/authority.json` against a Git
tree for repository CI, Setup, and the Stop hook, whose installed runtime
bundles it. Readiness accepts any
common TeX engine, and the process-symbol builders (`build.py` on every OS,
`build.sh` on Linux and macOS) accept Typst 0.15 or newer. `install_pse_hooks.py` registers one optional Stop
hook for Claude Code, Codex, and Antigravity, described in
`plugin/references/hosts/stop-hooks.md`.

## Key architectural decisions

| Decision | Rationale |
|---|---|
| Single unified `pse` plugin payload | One installable tree avoids split namespaces, forwarding skills, and drifted copies of scientific rules. |
| Self-contained at runtime | PSE never requires another workflow plugin, hosted service, Zotero, Snakemake, or a specific model provider. |
| Role-aware `analysis` and `tool` tracks | Packages need derivative invariants and work-count gates without manuscript ceremony; studies need retained results and claim promotion. |
| Git and issue tracker as sole state | No parallel lifecycle database; commits, issues, and retained analysis files stay authoritative, and `analyses/authority.json` is the one checked inventory of reportable files. |
| Source commit + tree hash identity | Installed copies are verified byte-for-byte against source without version-number ceremony. |
| Advisory science, deterministic mechanics | Scripts enforce terminology, inventory, links, skill discoverability, and submission preflight; scientific truth stays with the investigator and domain evidence. |
| Optional `pse-zotero/` companion | Bibliography authority stays in Zotero when adopted; `verify_citations.py` works without it. |
