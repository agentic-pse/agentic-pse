# Agentic PSE architecture

This document owns the repository layout, the skill and reference structure,
the files Setup writes, and the architectural decisions for core `pse`. The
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
  packs.json                      Feature-pack membership (`core`, `study`, `idaes`) and routing lines
  skills/<skill>/SKILL.md         Callable core skills (pse:<skill>) and agents/openai.yaml
  references/
    workflow/                     Operating model, method, testing, domain standards, datasets, review
    hosts/                        Host guides and the shared Stop-hook reference
  assets/workflow/                Project templates, managed protocol, and host hook templates
  scripts/workflow/               Deterministic checks, setup, datasets, analysis authority, hooks
examples/                         Worked tool and analysis studies (outside the payload)
scripts/                          Offline validation, package inventory, kit lock/sync, local sync helpers
tests/                            Front-door, doctrine, trigger, example, installation, and safeguard tests
```

Installed payloads are identified by source commit and SHA-256 tree hash
(`scripts/package_inventory.py`), not release numbers.

## Modular plugin family and skills

Agentic PSE separates core scientific modeling and review (`pse`) from
visualization/manuscripts (`pse-visualize`) and bibliographic/extraction tools
(`pse-sources`). Core owns 10 skills under the `pse:<skill>` namespace:

| Group | Skills | Role |
|---|---|---|
| Research and design | `setup`, `research`, `diagnose`, `design` | Prepare records, inspect sources and failures, and settle equations, methods, and checks before code |
| Execute and deliver | `build`, `analyze` | Implement models and run studies with retained records |
| Independent checks | `review`, `audit` | Check scientific support and practice leanness |
| Retained data | `data` | Validate `dataset.toml` and Tier 0 CSV datasets and trace lineage |
| Ecosystem | `idaes` | Apply IDAES-family conventions and preflight upstream pull requests (`upstream_preflight.py`) |

Companion plugins (`pse-visualize` and `pse-sources`) interoperate softly via
`plugin/kit/CONTRACT.md` when installed and never require one another at runtime.

## Feature packs and install layouts

`plugin/packs.json` owns membership of core's three packs: `core` (always on),
`study` (`design`, `analyze`, `audit`, `data`), and `idaes` (`auto`: on only
where a repository or install names it). `install.py` reads it for the `flat`
layout (`--packs`, `--include-skills`, `--exclude-skills`; one `pse-<skill>/`
per skill plus `pse-shared/`). Legacy pre-split pack names (`figures`, `sources`,
`writing`) in existing `CONTEXT.md` files are accepted and ignored with one
advisory so repositories refresh without drift loops.

## Thin skills, single-owner references, and shared kit

Each `SKILL.md` stays under 12 KB and declares `pse-routing.direct` and
`pse-routing.conditional` references. Every principle has one owning reference
under `plugin/references/` or `plugin/kit/CONTRACT.md`. Core owns the canonical
shared kit (`plugin/kit/` plus `install.py`, `install.sh`, `scripts/{package_inventory.py,check-installed.py,sync-kit.py}`,
`tests/{test_payload.py,test_install_script.py,test_skill_triggers.py}`, and
`.github/check-public-hygiene.sh`), synchronized byte-identically to companion
repositories via `scripts/sync-kit.py` and verified by `kit.lock.json`.

## Setup write surface and opt-in Stop hook

`plugin/scripts/workflow/setup_scientific_project.py` previews before writing.
`--detect` prints read-only JSON with `recommended_footprint`,
`recommended_packs`, and `recommended_plugins`. `install_pse_hooks.py` registers
the optional Stop hook for Claude Code, Codex, and Antigravity, bundling
`kit/check_prose.py`, `kit/manuscript_text.py`, `kit/BANNED.md`, and
`kit/pse_contract.py` so a core-only install preserves its prose gate.

## Key architectural decisions

| Decision | Rationale |
|---|---|
| Modular three-plugin family (`pse`, `pse-visualize`, `pse-sources`) with hash-locked `kit/` | Core numerical and review workflows stay lean without TeX/Typst/OpenCV/Zotero weight, while `kit.lock.json` prevents cross-repo contract and prose-gate drift. |
| Self-contained at runtime | No plugin requires another plugin, hosted service, Zotero, Snakemake, or specific model provider; every cross-plugin mention states a fallback when absent. |
| Role-aware `analysis` and `tool` tracks | Packages need derivative invariants and work-count gates without manuscript ceremony; studies need retained results and claim promotion. |
| Git and issue tracker as sole state | No parallel lifecycle database; commits, issues, and retained analysis files stay authoritative, and `analyses/authority.json` is the one checked inventory of reportable files. |
| Source commit + tree hash identity | Installed copies are verified byte-for-byte against source without version-number ceremony. |
| Advisory science, deterministic mechanics | Scripts enforce terminology, inventory, kit hashes, links, and skill discoverability; scientific truth stays with the investigator and domain evidence. |
