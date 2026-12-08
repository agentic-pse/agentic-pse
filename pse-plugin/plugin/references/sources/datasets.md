# Scientific datasets

A scientific dataset lives beside the code that reads it, in Git, and states
its own units, basis, and sources. A colleague, CI job, or fresh worktree then
reads the same values with no external registry, database, or service.

## Principles

**Units travel with the column:** every numeric column states its unit, either
in a header suffix (`T_K`, `P_kPa`, `w_MEA_kg_per_kg`) or in a `dataset.toml`
`[columns.<name>]` entry. A bare `T` or `P` lets a reader apply the wrong unit
without any error.

**One name, one meaning:** a `dataset.toml` declares each column once, and that
declaration governs every file it lists. Two files that silently switch from
mass to molar basis under the same header then fail the check instead of
corrupting a fit.

**Every row has a source:** each value traces to a declared source with a kind
and a citation; when a table mixes sources, a `source_key` column names the
source of each row. Pilot-plant runs, vendor data, digitized curves,
simulations, and unpublished measurements are as valid as journal tables, so
no Zotero key or DOI is ever required.

**Censoring is a separate column:** a below- or above-limit value is stored as
its numeric limit, with `<` or `>` in the column named by `censor`. `<0.01`
inside a numeric column is unreadable by numeric code and indistinguishable
from a typo.

**Hashes prove the bytes:** a `dataset.toml` records the SHA-256 of each listed
file, so any edit, including a one-character typo fix, is visible and
deliberate. The checker prints the new hash, so recording an intended edit is
one line.

**Copy with a lock:** a dataset copied from another repository keeps its own
copy and a `dataset.toml` whose `[origin]` names the upstream repository,
commit, and path. The hashes prove the copy is unedited offline; checking
against a local upstream checkout reveals upstream changes. Unlocked copies
drift apart without anyone noticing.

**Legacy headers stay:** when downstream code expects an existing unitless
header, keep it and declare its unit in `dataset.toml` rather than renaming the
column. Renaming breaks every reader for no scientific gain.

## Tier 0: self-describing CSV

Use a plain CSV when one file from one source can describe itself:

```csv
source_key,source_locator,T_K,P_kPa
busch-2026,Table 2 row 2,303.2,8.0
```

- Numeric headers end in a unit suffix after an underscore (including `_per_`
  compounds such as `w_MEA_kg_per_kg`).
- Provenance lives in `source_*` columns (`source_key`, `source_locator`,
  `source_row`, `source_table`). These columns need no unit.
- No `dataset.toml` is required.

## Tier 1: `dataset.toml` beside the files

Add `dataset.toml` in the directory that holds the files when headers are
legacy or unitless, a dataset spans several files, a table mixes sources, or the
files were copied from another repository:

```toml
schema = 1
id = "amine-co2-vle"
title = "CO2 partial pressure over aqueous amine solutions"
basis = "mole"                 # amount or composition basis; "n/a" when none applies

[sources.lit-a]
kind = "literature"            # literature | pilot-plant | digitized | simulation | vendor | unpublished
citation = "First Author (Year), Table 3"
doi = "10.xxxx/xxxxx"          # optional: doi, bibkey, zotero_key, locator, url, note

[sources.campaign-2]
kind = "pilot-plant"
citation = "Absorber campaign 2, steady-state runs 14-31"

[[files]]
path = "vle.csv"
sha256 = "<64 hex>"

[columns.P_CO2_kPa]
unit = "kPa"
uncertainty = "u_P_CO2_kPa"    # optional: column holding uncertainty in the same unit
censor = "P_CO2_flag"          # optional: column holding <, >, or blank

[origin]                       # only for a copy taken from another repository
repository = "https://github.com/<org>/<repo>"
commit = "<40 hex>"
path = "data/vle"
```

Required: `schema = 1`, `id`, `basis`, at least one source with `kind` and
`citation`, a `path` and `sha256` for each file, and a `unit` for each numeric
column. Optional top-level fields are `title`, `description`, `license`, and
`note`. File paths are relative to `dataset.toml` and stay inside its
directory. Non-CSV files (a parameter JSON, a PDF table export) may be listed
for hash checking; only CSV files are read for columns.

With more than one source, every listed CSV needs a `source_key` column whose
values name declared sources. An uncertainty column takes the unit of the
column that names it. Text columns such as a phase label need no declaration.

## Checking

```bash
python3 <plugin>/scripts/sources/check_dataset.py [PATH ...] [--strict] [--json] [--origin-root DIR]
python3 <plugin>/scripts/sources/check_dataset.py --init PATH
```

The checker uses only the Python 3.11 standard library and never writes files.
`PATH` is a `dataset.toml`, a directory searched recursively for
`dataset.toml` (bare CSVs in it are not scanned, so sweep folders stay out),
or an explicitly named CSV checked as Tier 0. The default is the working
directory. Exit codes: `0` clean, `1` errors (or warnings under `--strict`),
`2` usage error or unreadable path.

Errors:

- A `dataset.toml` that does not parse, misses a required field, has an
  unknown key, or still contains `TODO`.
- A listed file that is missing, escapes the `dataset.toml` directory, or no
  longer matches its SHA-256 (the message prints the file's actual hash).
- An empty or duplicate header, or a row with the wrong number of cells.
- A numeric column without a declared unit, or a declared column that appears
  in no listed file.
- An `uncertainty` or `censor` reference to a missing column.
- A non-numeric cell in a declared column, including `<0.01` that belongs in a
  `censor` column.
- A `source_key` value with no declared source, or no `source_key` column when
  several sources are declared.

Warnings:

- A Tier 0 CSV with a numeric column lacking a unit suffix, or with no
  `source_*` column.
- The same file hash in two manifests when neither declares `[origin]`.
- With `--origin-root DIR` (a local checkout of the `[origin]` repository), a
  copy whose upstream file has changed or disappeared.

`--init PATH` prints a starter `dataset.toml` for a directory's CSV files or one
CSV: hashes computed, numeric columns listed with `unit = "TODO"` (and any
header suffix noted in a comment so compound units or species labels are never
silently misread), and `TODO` for basis and sources. Replace every `TODO`, save
it beside the files, and run the check.

A clean check confirms structure, units, sources, and bytes. It does not
establish that the values are correct, that the source is suitable, or that the
basis matches the model; those remain scientific judgments for Analyze and
Review.

## Run outputs are not datasets

Per-case sweep results follow [analysis sets](../workflow/analysis-sets.md):
one table per sweep, not one file per case. A `dataset.toml` is for retained
inputs and reference data, not for regenerable run output.
