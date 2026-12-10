# Scientific project records

This directory maps the repository's scientific question and retained records.
Source code, canonical reusable data, and model files remain in their
repository owners. Each bounded calculation keeps its retained inputs, scripts,
results, and figures under root `analyses/<short-id>/`. Review checks that
retained evidence. Prose separately inspects writing and final manuscript
cohesion.

This is a PSE project. For scientific or engineering work, use the installed
PSE skills and read this file plus the sections of `CONTEXT.md` the task needs
before selecting the smallest evidence-justified route:

- use Research before Design or Build when equations, sources, assumptions, or
  methods are not yet supported;
- use Diagnose first for an unexplained failed calculation, then Research when
  the scientific or mathematical basis remains unsettled; and
- continue through the applicable PSE handoffs until the requested scientific
  endpoint is complete.

Normal PSE work may ask every material question needed. A task-specific request
not to ask questions does not change the general project doctrine.

- `CONTEXT.md` owns the question, intended use, owners, source/data adoption
  choice, one confirmed repository role (`analysis`, `tool`, or `hybrid`), an
  optional agent role with its responsibilities, and optional PSE settings
  (packs, workflow rigor, prose gate); it links to project vocabulary when a
  root glossary exists.
  Scoped or exception-bearing writing rules live under `## Prose avoid rules`.
- Root `GLOSSARY.md` owns vocabulary entries: term, definition, required
  `Source:`, and optional `Scope:`. Read every glossary linked by an existing
  `GLOSSARY-MAP.md`; PSE never creates a map or requires a companion skills
  plugin.
- Optional `formulation.md`, `methods.md`, `evidence.md`, `decisions/`, and
  `writing/` records are Markdown and are created only when selected.
- LaTeX is reserved for manuscript sources under `latex/`; it is never a
  scientific record file.
