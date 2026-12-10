# Selecting a binary flash pressure

Flash an equimolar benzene–toluene feed at 350 K and choose between 0.52 and
0.56 bar. Maximize benzene recovery in the vapor subject to a minimum
52 wt% benzene in that product. Both component balances close at the
reporting scale. The preliminary screen treats 53.4 mol% as if it met the
mass specification and chooses 0.52 bar. The vapor contains 49.3 wt% benzene
there. The 0.56 bar case is the only qualifying choice, with 57.1 wt% benzene
and 65.1% recovery.

![Vapor benzene mass percentage versus the 52 wt% specification at the two candidate pressures](analyses/flash-pressure-selection/figures/vapor-purity.svg)

## Reproduce

From **this example directory**, run with Python 3.11 or newer.

```bash
python3 analyses/flash-pressure-selection/scripts/run.py
```

Append a scratch output directory, such as `/tmp/flash-pressure-replay`,
to leave the retained results and figure as they are. The numerical replay
uses only the Python standard library and runs offline.

## Walk through the study

1. **`pse:design`** defines the two-pressure choice and the product mass
   specification in the [scientific context](docs/pse/CONTEXT.md).
2. **`pse:build`** evaluates the published Antoine correlations, applies
   Raoult's law, and bisects the Rachford–Rice equation.
   [Input provenance](analyses/flash-pressure-selection/inputs/provenance.md)
3. **`pse:analyze`** retains the feed, liquid and vapor component flows and
   evaluates the specification from vapor component mass flows.
   [Stream table](analyses/flash-pressure-selection/results/streams.csv),
   [both screens](analyses/flash-pressure-selection/results/decision.csv)
4. **`pse:review`** calls for a fresh reviewer to recompute closure, purity and
   recovery from the retained streams, check the ranking and figure, and
   bound the claim. A fresh reviewer recomputed the flash by a different
   method and found the claim Supported (see the [scientific records](docs/pse/README.md)).
5. **`pse-visualize:write`** (when installed) carries the supported conclusion into a short article after
   investigator approval of the reviewed revision for teaching use.

## The one result-level test

From the repository root, run:

```bash
python3 -m unittest discover -s tests -p test_flash_pressure_selection.py -v
```

The test runs the example in scratch space, checks the individual phase flows
against the binary tie line and lever rule, recomputes each component balance,
and checks purity, recovery, specification margins, and the winner on each
basis. The numerical comparisons use half the reporting increment of
0.1 mol/h or 0.1 percentage point.

For a falsification check, a scratch copy assigned the vapor mole fraction
to the audited mass-fraction field. Its stream table was identical to the
retained one. The test rejected the purity at both pressures and the audited
eligibility at 0.52 bar.

## Build the article

From this example directory, with `latexmk`, `pdflatex`, BibTeX, and
`rsvg-convert` available:

```bash
bash docs/pse/latex/scripts/build_main.sh /tmp/flash-pressure-article
```

The build uses the retained figure and the local bibliography. It is separate
from routine numerical validation.
