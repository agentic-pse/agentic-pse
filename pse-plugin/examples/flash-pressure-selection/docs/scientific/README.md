# Scientific records

The [scientific context](CONTEXT.md) owns the question, equations, verification
tolerances, and claim limits. [Input provenance](../../analyses/flash-pressure-selection/inputs/provenance.md)
identifies the source rows and units. The [stream table](../../analyses/flash-pressure-selection/results/streams.csv)
and [decision table](../../analyses/flash-pressure-selection/results/decision.csv)
carry both candidates and both screens.

The [short article](latex/main.tex) and its project-only
[bibliography snapshot](latex/references.bib) form the manuscript handoff.

**Independent review (2026-12-01): Supported.** At commit `2286974d78ee`, a fresh
reviewer looked up the NIST WebBook Antoine correlations and molar masses and
solved the binary tie line with the lever rule before reading the scripts. The
results matched the retained tables: 53.39 mol% and 49.26 wt% at 0.52 bar,
61.09 mol% and 57.10 wt% at 0.56 bar, with dew and bubble pressures of 0.504
and 0.632 bar. Margins against 52 wt% are −2.74 and +5.10 percentage points.
Swapping mole for mass fractions failed the basis test.

**Investigator approval (2026-12-01).** The owner approved the reviewed result
at `2286974d78ee`, plus one added conclusion sentence that states the unevaluated
scope, for teaching use within the ideal-solution model, the two specified
pressures, and this feed.
