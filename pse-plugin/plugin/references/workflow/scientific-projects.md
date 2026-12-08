# Scientific project records

Use `docs/pse/CONTEXT.md` as the short scientific map. It owns one
investigator-confirmed `repository role: analysis`, `tool`, or `hybrid`;
Setup recommends a role from purpose and owners and confirms it on every run.
An `agent role:` line with its responsibilities is optional.

**One records directory, legacy still read:** PSE reads `docs/pse/` and, when
that is absent, a repository's earlier `docs/scientific/` directory, so
repositories set up before the rename keep working unchanged. Setup's
`--refresh --migrate-records-dir` moves the legacy directory on approval; when
both exist, PSE reads `docs/pse/` and the investigator merges the two by hand.

**Settings are optional lines:** `CONTEXT.md` may record `pse packs: <csv>`,
`pse include skills: <csv>`, `pse exclude skills: <csv>`, `workflow rigor:
advisory | gated`, `prose gate: off | advisory | block`, and `instruction
targets: none` (Setup writes no instruction file). An undeclared
setting keeps the behavior the repository had before settings existed: every
pack except auto-suggested ones, [gated rigor](operating-model.md#workflow-rigor),
and a blocking prose gate whenever writing skills are on (otherwise `off`).
Project vocabulary belongs in root `GLOSSARY.md`, using this format:

```markdown
# Heat transfer

## Language

**Heat flux**:
Heat transfer rate per unit area.
_Avoid_: heat flow density
Source: project-approved paper, equation 2
Scope: `analyses/*`; `src/heat/*`
```

PSE requires `Source:`; mark a missing source `sourceless` and report it for
review. `Scope:` is optional. A root glossary without scope applies throughout
the repository; a map-listed glossary defaults to its own directory. Explicit
scopes are repository-relative POSIX globs in code spans, separated by semicolons.
The avoid list uses commas; omit an empty list. A sourced term is allowed only
within its scope. If root `GLOSSARY-MAP.md` exists, read every present glossary
it links, as well as any root glossary. A missing mapped file is absent because
glossaries are created lazily. PSE never creates a map.

A synonym with its own scope, exceptions, or other writing information is not
vocabulary. Keep it in `docs/pse/CONTEXT.md` under `## Prose avoid rules`,
with Avoid, Prefer, Meaning, Scope, Exceptions, and Evidence columns. Separate
scopes and exception phrases with semicolons; preserve extra columns during
migration. This table owns project writing rules, not definitions.

Record confirmed personal preferences in `~/.config/pse/config.toml` only after
preview and approval. When personal and repository rules overlap for the same
avoided phrase, ask the user which owner to retain or how to split the scopes;
never choose precedence silently.

The personal file uses TOML array-of-tables entries:

```toml
[[terminology]]
Avoid = "contact"
Prefer = "stages"
Meaning = "Use equilibrium stages for the modeled extraction sequence."
Scope = ["analyses/**/*.qmd"]
Exceptions = ["MSContactor", "contact mechanics"]
Evidence = "confirmed user correction and task locator"
```

The personal entries require all six fields; Exceptions may be empty.
Matching is case-insensitive and phrase-bounded. An exception suppresses only
the matching occurrence inside that exact exception phrase. Identical behavioral
rules are not conflicts. Different rules for the same avoided phrase are a
configuration error only where their scopes overlap; report both locators.

Run `scripts/workflow/check_prose.py` from the project root, or supply `--root`;
add `--config` for personal rules. The checker and Stop hook read glossary
entries, scopes, synonym-avoids, and the `## Prose avoid rules` table.
The checker reports Avoid → Prefer with the rule locator; semantic review still decides
whether wording is scientifically correct.

The shared PSE-created record owner is `docs/pse/`. Setup always creates
only `README.md` and `CONTEXT.md`. Optional formulation, methods, evidence,
decisions, and writing records are Markdown. Manuscript sources and their
bibliography stay below `docs/pse/latex/` when writing is enabled;
LaTeX is never used for a scientific record. Temporary source synthesis may
use the ignored `docs/pse/.research/` path.

For an analysis role, emphasize data and source authority, retained analyses,
results, figures, uncertainty, and validation. For a tool role,
emphasize equation and implementation owners, interfaces, failure behavior,
reference cases, tolerances, and numerical verification. Fill the core with the repository's real scientific question, owners, and
paths; do not copy generic ADR starters or write blank headings or placeholder
files. Source code, canonical
reusable data, and main model files remain in their natural repository owners.
Do not turn an analysis-only repository into a package or require package and
environment policy as part of PSE setup.

## Tool repository documentation

- **Show the tool at work in its host:** when a `tool` package plugs into an
  external simulator, show a demonstration in the README or documentation with
  visuals, such as a flowsheet screenshot, and the verified results for that
  case. A user judges an integration faster from a working example than from an
  interface description.
- **Documentation a reader can find:** confirm that the documentation host, such
  as Read the Docs or GitHub Pages, is set up and publishing, and link the site
  from the README and package metadata. Pages that are built but not
  discoverable help no user.

## Decision records

Use a scientific decision record only when all four conditions hold:

1. changing the decision later has meaningful cost;
2. a future scientific developer cannot recover the reason from code and
   equations alone;
3. genuine alternatives were considered; and
4. the choice materially affects formulation, numerical behavior, scientific
   validity, reproducibility, ownership, interfaces, or retained evidence.

A reversible library choice does not pass this threshold. A numerical-method
choice that fixes an algorithm, independent reference case, and tolerance
origin normally does. Offer the record; the authorized scientific owner
accepts the scientific judgment.

An analysis-local fit, transform, uncertainty estimate, or figure choice fully
owned by one accepted Design issue, its equations, and its implementation does
not need a separate record when it creates no shared default, public interface,
reusable solver, cross-analysis owner, or hard-to-reverse dependency.

### One owner and sequence

Store accepted records only under `docs/pse/decisions/` in one numbered sequence
across all kinds. Use names such as `0001-one-equation-owner.md`.
Kinds do not create separate sequences. Superseded records stay in Git, link to
the replacement, and their numbers are never reused.

Every record starts with a title and states its `Kind:`. It records five facts:
the consequential setting, genuine alternatives, selected choice, evidence,
and validity boundary. Status, supersession, consequences, and verification
sections are optional until their information is needed.

The repository owns each decision and its scientific basis. PSE may expose a
contradiction and block completion, but it does not arbitrate scientific truth.

Setup establishes or migrates the one accepted record owner. Design reads
applicable records and includes a new or superseding record in the issue only
when the threshold is met. Build reads them before editing and returns a
conflict to Design and the authorized scientific owner. Review checks the
implementation, numerical evidence, and generated views against them; solver
convergence alone cannot establish compliance.
