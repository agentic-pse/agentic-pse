# Agentic PSE architecture

This document owns the repository layout, the modular organization split, the
skill and reference structure, the files Setup writes, and the architectural
decisions for core `pse`. The [plugin README](../plugin/README.md) owns
installation and use; the [contributor guide](CONTRIBUTING.md) owns validation.

## Repository and plugin layout

```text
.claude-plugin/marketplace.json   Root marketplace catalog (local ./plugin plus git-subdir entries for pse-visualize and pse-sources)
install.py                        Stdlib installer (Linux, macOS, Windows): plugin or flat pack layouts
install.sh                        POSIX shim forwarding to install.py
kit.lock.json                     SHA-256 lockfile of payload and repository kit files
plugin/                           Installable payload (staged by scripts/package_inventory.py)
  .claude-plugin/ .codex-plugin/ .antigravity-plugin/   Host plugin metadata
  kit/                            Canonical shared kit (CONTRACT.md, BANNED.md, pse_contract.py, check_prose.py, manuscript_text.py)
  README.md                       Plugin user guide
  packs.json                      Feature-pack membership (`core`, `study`, `idaes`) and routing lines
  skills/<skill>/SKILL.md         15 callable core skills (pse:<skill>) and agents/openai.yaml
  references/
    workflow/                     Operating model, method, testing, domain standards, datasets, review
    idaes/                        Ecosystem routing, modeling playbooks, and upstream conventions
    hosts/                        Host guides and the shared Stop-hook reference
  assets/workflow/                Project templates, managed protocol, and host hook templates
  scripts/idaes/                  Environment inventory and five model checks with shared JSON output
  scripts/workflow/               Deterministic checks, setup, datasets, analysis authority, hooks
examples/                         Worked tool and analysis studies (outside the payload)
scripts/                          Offline validation, package inventory, kit lock/sync, local sync helpers
tests/                            Front-door, doctrine, trigger, example, installation, and safeguard tests
```

Installed payloads are identified by source commit and SHA-256 tree hash
(`scripts/package_inventory.py`), not release numbers.

## Modular organization architecture and core skills

The `agentic-pse` organization separates scientific modeling and review from
heavy rendering toolchains, bibliographic companions, and benchmark reporting:

- **[`agentic-pse/agentic-pse`](https://github.com/agentic-pse/agentic-pse) (`pse`):**
  15 core workflow, numerical diagnosis, modeling, dataset, audit, and IDAES
  skills under `pse:<skill>`, canonical shared `plugin/kit/`, and worked studies.
- **[`agentic-pse/pse-visualize`](https://github.com/agentic-pse/pse-visualize) (`pse-visualize`):**
  9 engineering visualization, flowsheet, document/slide rendering, writing,
  and prose-inspection skills (`plot`, `tikz`, `flowsheet`, `latex`, `quarto`,
  `beamer`, `touying`, `write`, `prose`) under `pse-visualize:<skill>` when installed.
- **[`agentic-pse/pse-sources`](https://github.com/agentic-pse/pse-sources) (`pse-sources`):**
  3 bibliographic verification, Zotero evidence, and figure-digitization skills
  (`cite`, `zotero`, `digitize`) under `pse-sources:<skill>` when installed, plus the
  `pse-zotero` Python package.
- **[`agentic-pse/benchmarks`](https://github.com/agentic-pse/benchmarks):**
  public evaluation methodology and redacted aggregate leaderboards keyed by
  source commit and payload tree hash.

Core owns 15 skills under the `pse:<skill>` namespace:

| Group | Skills | Role |
|---|---|---|
| Research and design | `setup`, `research`, `diagnose`, `design` | Prepare records, inspect sources and failures, and settle equations, methods, and checks before code |
| Execute and deliver | `build`, `analyze` | Implement models and run studies with retained records |
| Independent checks | `review`, `audit` | Check scientific support and practice leanness |
| Retained data | `data` | Validate `dataset.toml` and Tier 0 CSV datasets and trace lineage |
| Ecosystem | `idaes` | Apply IDAES-family conventions and preflight upstream pull requests (`upstream_preflight.py`) |
| Diagnosis and initialization | `idaes-diagnose`, `idaes-scale-init` | Diagnose solver failures, scale equations, and initialize models |
| Model construction | `idaes-properties`, `idaes-units-flowsheets`, `idaes-costing` | Verify property and reaction packages, connect units, and check costing order |

Companion plugins (`pse-visualize` and `pse-sources`) interoperate softly via
`plugin/kit/CONTRACT.md` when installed and never require one another at runtime.
The root `.claude-plugin/marketplace.json` catalog exposes `pse` (`./plugin`)
alongside `git-subdir` entries for `pse-visualize` and `pse-sources` so Claude
Code and Codex users can install any combination from one marketplace, while
each companion repository also ships its own root `.claude-plugin/marketplace.json`
pointing to `./plugin` for standalone and local-checkout installation.

## Feature packs and install layouts

`plugin/packs.json` owns membership of core's three packs: `core` (always on:
`setup`, `diagnose`, `build`, `review`, `research`), `study` (`design`,
`analyze`, `audit`, `data`), and `idaes` (`auto`: on only where a repository or
install names it). `install.py` reads it for the `flat` layout (`--packs`,
`--include-skills`, `--exclude-skills`; one `<plugin>-<skill>/` per skill plus
`<plugin>-shared/`). Each plugin manages only `<plugin>-(shared|<its skills>)`
folders, so co-installing `pse`, `pse-visualize`, and `pse-sources` into one
flat skills directory never collides. Legacy pre-split pack names (`figures`,
`sources`, `writing`) in existing `CONTEXT.md` files are accepted and ignored
with one advisory so repositories refresh without drift loops.

## Thin skills, single-owner references, and shared kit

Each `SKILL.md` stays under 12 KB and declares `pse-routing.direct` and
`pse-routing.conditional` references. Every principle has one owning reference
under `plugin/references/` or `plugin/kit/CONTRACT.md`. Core owns the canonical
shared kit (`plugin/kit/` plus `install.py`, `install.sh`,
`scripts/{package_inventory.py,check-installed.py,sync-kit.py}`,
`tests/{test_payload.py,test_install_script.py,test_skill_triggers.py}`, and
`.github/check-public-hygiene.sh`), synchronized byte-identically one-way to
companion repositories via `scripts/sync-kit.py --sync-to` and verified in every
repository by `kit.lock.json`.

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
| Modular organization architecture (`agentic-pse`, `pse-visualize`, `pse-sources`, `benchmarks`) with one-way hash-locked `kit/` | Core numerical modeling and review stay lean without TeX/Typst/OpenCV/Zotero weight, companion repositories validate their own rendering and bibliographic stacks, `benchmarks` publishes methodology without exposing private evaluation tasks, and `kit.lock.json` prevents cross-repo contract or prose-gate drift. |
| Unified root marketplace catalog plus standalone per-repo catalogs | Core's `.claude-plugin/marketplace.json` lets Claude Code and Codex users install `pse@pse`, `pse-visualize@pse`, and `pse-sources@pse` from one source via `git-subdir`, while each companion repository's `./plugin` catalog supports standalone and offline local-checkout workflows. |
| Self-contained at runtime | No plugin requires another plugin, hosted service, Zotero, Snakemake, or specific model provider; every cross-plugin mention states a fallback when absent. |
| Role-aware `analysis` and `tool` tracks | Packages need derivative invariants and work-count gates without manuscript ceremony; studies need retained results and claim promotion. |
| Git and issue tracker as sole state | No parallel lifecycle database; commits, issues, and retained analysis files stay authoritative, and `analyses/authority.json` is the one checked inventory of reportable files. |
| Source commit + tree hash identity | Installed copies are verified byte-for-byte against source without version-number ceremony. |
| Advisory science, deterministic mechanics | Scripts enforce terminology, inventory, kit hashes, links, and skill discoverability; scientific truth stays with the investigator and domain evidence. |
