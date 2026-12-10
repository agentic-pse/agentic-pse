// Track D Prototype: Typst + Touying 0.8.0 Engineering Slide Deck
// Generic textbook-scale synthetic benchmark: Post-Combustion CO2 Capture (30 wt% MEA).

#import "pse-deck.typ": *
#import "pfd-pilot.typ": pfd-pilot
#import "@preview/fletcher:0.6.0" as fletcher: diagram, node, edge
#import "@preview/lilaq:0.6.0" as lq

#show: pse-deck.with(
  title: [Process Intensification for Post-Combustion CO#sub[2] Capture],
  subtitle: [A Typst + Touying 0.8.0 Engineering Slide Engine Prototype],
  author: [Agentic PSE Prototype],
  institution: [Generic Synthetic Process Benchmark (30 wt% MEA, 12 mol% CO#sub[2] Flue Gas)],
  date: [Typst 0.15.1 · Touying 0.8.0 · Process-Symbols · Lilaq · Fletcher],
  short-title: [PSE Typst + Touying Pilot · CO#sub[2] Capture Intensification],
)

// Helper for the G21 recurring 3-step checklist on Slides 3–5
#let process-steps = (
  [Absorber mass transfer],
  [Intercooling & heat recovery],
  [Stripper regeneration],
)

// ============================================================================
// SLIDE 1 — Title Slide (G5)
// ============================================================================
#pse-title-slide()

// ============================================================================
// SLIDE 2 — Story Spine & Modeling Workflow (Native fletcher 0.6.0 diagram)
// ============================================================================
#pse-slide(
  title: "How process intensification cuts reboiler duty",
  takeaway: [Four coupled modeling stages link solvent thermodynamics directly to thermal duty reduction.],
  section: "Workflow",
  has-visual: true,
)[
  #v(14pt)
  #align(center, {
    set text(size: 11.5pt)
    diagram(
      spacing: (54pt, 24pt),
      node-corner-radius: 5pt,
      node-inset: 10pt,
      edge-stroke: 1.15pt + pse-slate,

      node(
        (0, 0),
        width: 142pt,
        fill: rgb("#EBF4FA"),
        stroke: 1.1pt + pse-blue,
        {
          block(below: 5pt, text(weight: "bold", fill: pse-blue)[1. Thermodynamics])
          text(size: 10.5pt, fill: pse-ink)[Electrolyte VLE,\ CO#sub[2] loading & $Delta H_"abs"$]
        },
        name: <thermo>,
      ),
      node(
        (1, 0),
        width: 142pt,
        fill: pse-surface,
        stroke: 1.1pt + pse-slate,
        {
          block(below: 5pt, text(weight: "bold", fill: pse-slate)[2. Rate-Based Column])
          text(size: 10.5pt, fill: pse-ink)[Film mass transfer &\ temperature bulge]
        },
        name: <col>,
      ),
      node(
        (2, 0),
        width: 142pt,
        fill: rgb("#FEF2EA"),
        stroke: 1.1pt + pse-orange,
        {
          block(below: 5pt, text(weight: "bold", fill: pse-orange)[3. Heat Integration])
          text(size: 10.5pt, fill: pse-ink)[Intercooling, cross-HX\ & rich-split bypass]
        },
        name: <hx>,
      ),
      node(
        (3, 0),
        width: 142pt,
        fill: rgb("#E8F6F1"),
        stroke: 1.1pt + pse-green,
        {
          block(below: 5pt, text(weight: "bold", fill: pse-green)[4. Duty Trade-Off])
          text(size: 10.5pt, fill: pse-ink)[Reboiler duty vs.\ capture fraction]
        },
        name: <opt>,
      ),

      edge(<thermo>, <col>, "-|>", label: text(size: 10pt, fill: pse-muted)[$K_i, Delta H$], label-side: left, label-sep: 5pt),
      edge(<col>, <hx>, "-|>", label: text(size: 10pt, fill: pse-muted)[$T(z), alpha_"rich"$], label-side: left, label-sep: 5pt),
      edge(<hx>, <opt>, "-|>", label: text(size: 10pt, fill: pse-muted)[$Q_"reb", A_"HX"$], label-side: left, label-sep: 5pt),

      // Lean-solvent recycle feedback arrow curving cleanly BELOW boxes 3 -> 2
      edge(
        <hx>, <col>,
        "--|>",
        bend: 38deg,
        stroke: (paint: pse-blue, thickness: 1.1pt, dash: "dashed"),
        label: text(size: 10pt, weight: "bold", fill: pse-blue)[Lean loading recycle $alpha_"lean"$],
        label-side: left,
        label-sep: 5pt,
      ),
    )
  })

  #v(24pt)

  #grid(
    columns: (1fr, 1fr, 1fr),
    column-gutter: 16pt,
    pse-callout(title: "Engineering Question", accent: pse-blue)[
      How much reboiler steam do intercooling and rich-split save across capture targets?
    ],
    pse-callout(title: "Design Basis (Synthetic)", accent: pse-slate)[
      Textbook-scale 30 wt% MEA benchmark treating flue gas at ambient pressure.
    ],
    pse-callout(title: "Decision Scope", accent: pse-green)[
      Compare thermal duty, solvent circulation, and exchanger area before compression.
    ],
  )
]

// ============================================================================
// SLIDE 3 — Step 1: Absorber Stage (G21 Highlighted PFD #1)
// ============================================================================
#pse-slide(
  title: "Step 1: Absorber mass transfer and temperature bulge",
  takeaway: [Exothermic absorption creates a mid-column temperature bulge that pinches equilibrium.],
  section: "Process Steps",
  has-visual: true,
)[
  #pse-two-col(left-fr: 0.88fr, right-fr: 1.52fr, gutter: 16pt,
    {
      pse-step-list(process-steps, active: 0)
      v(16pt)
      [
        - *Counter-current capture:* Lean MEA strips CO#sub[2] from rising flue gas.
        - *Thermal pinch:* Absorption heat raises mid-bed temperature, lowering solubility.
        - *Flow penalty:* Uncooled beds cap rich loading and raise circulation.
      ]
    },
    pfd-pilot(active: "absorber"),
  )
]

// ============================================================================
// SLIDE 4 — Step 2: Cross-Exchange & Intercooling (G21 Highlighted PFD #2)
// ============================================================================
#pse-slide(
  title: "Step 2: Intercooling and rich-split heat recovery",
  takeaway: [Mid-column cooling raises rich loading while rich-split recovers overhead condensation heat.],
  section: "Process Steps",
  has-visual: true,
)[
  #pse-two-col(left-fr: 0.88fr, right-fr: 1.52fr, gutter: 16pt,
    {
      pse-step-list(process-steps, active: 1)
      v(16pt)
      [
        - *Intercooling:* Side-draw cooling suppresses the bulge and boosts driving force.
        - *Cross-exchange:* Hot lean solvent preheats rich feed before stripping.
        - *Rich-split:* Cold bypass feed condenses overhead steam inside the stripper.
      ]
    },
    pfd-pilot(active: "heat-integration"),
  )
]

// ============================================================================
// SLIDE 5 — Step 3: Stripper Regeneration (G21 Highlighted PFD #3)
// ============================================================================
#pse-slide(
  title: "Step 3: Stripper regeneration and thermal trade-off",
  takeaway: [Higher rich loading cuts solvent circulation, reducing sensible and stripping steam demand.],
  section: "Process Steps",
  has-visual: true,
)[
  #pse-two-col(left-fr: 0.88fr, right-fr: 1.52fr, gutter: 16pt,
    {
      pse-step-list(process-steps, active: 2)
      v(16pt)
      [
        - *Three duty terms:* Reboiler supplies desorption, sensible heat, and stripping vapor.
        - *Lower sensible load:* Higher rich loading cuts liquid flow per CO#sub[2] captured.
        - *Condenser relief:* Rich-split knocks down overhead vapor, easing condenser duty.
      ]
    },
    pfd-pilot(active: "stripper"),
  )
]

// ============================================================================
// SLIDE 6 — Duty vs. Capture Performance (Native lilaq 0.6.0 CSV plot)
// ============================================================================
#let curve-rows = csv("data/pilot_curves.csv", row-type: dictionary)
#let xs-cap = curve-rows.map(r => float(r.capture_pct))
#let y-base = curve-rows.map(r => float(r.q_reb_base_mj_kg))
#let y-ic = curve-rows.map(r => float(r.q_reb_ic_mj_kg))
#let y-ic-rs = curve-rows.map(r => float(r.q_reb_ic_rs_mj_kg))

#pse-slide(
  title: "Specific reboiler duty across capture targets",
  takeaway: [Intercooling with rich-split lowers thermal duty across the full range and delays the high-capture pinch.],
  section: "Performance",
  has-visual: true,
)[
  #pse-two-col(left-fr: 1.68fr, right-fr: 0.85fr, gutter: 18pt, align-y: horizon,
    {
      set text(size: 11pt)
      lq.diagram(
        width: 420pt,
        height: 246pt,
        xlim: (69, 99.5),
        ylim: (2.8, 5.0),
        xlabel: [CO#sub[2] capture fraction (%)],
        ylabel: [Specific reboiler duty (MJ / kg CO#sub[2])],
        legend: none,
        grid: (stroke: 0.45pt + rgb("#E3E8EC")),

        // 90% nominal capture target line
        lq.vlines(90, stroke: (paint: pse-muted, thickness: 0.9pt, dash: "dashed")),

        // Continuous model sweep curves (Okabe-Ito + distinct line styles for grayscale clarity)
        lq.plot(
          xs-cap, y-base,
          stroke: (paint: pse-orange, thickness: 2.0pt, dash: (5pt, 3pt)),
          mark: none,
        ),
        lq.plot(
          xs-cap, y-ic,
          stroke: (paint: pse-blue, thickness: 2.0pt, dash: (7pt, 2.5pt, 1.5pt, 2.5pt)),
          mark: none,
        ),
        lq.plot(
          xs-cap, y-ic-rs,
          stroke: (paint: pse-green, thickness: 2.3pt),
          mark: none,
        ),

        // Nominal 90% operating points
        lq.scatter(
          (90, 90, 90),
          (3.78, 3.46, 3.15),
          color: (pse-orange, pse-blue, pse-green),
          size: 7pt,
        ),

        // Direct curve annotations (zero legend box clutter)
        lq.place(71.2, 3.70, align: left, text(size: 10.5pt, weight: "bold", fill: pse-orange)[Baseline (uncooled)]),
        lq.place(71.2, 3.45, align: left, text(size: 10.5pt, weight: "bold", fill: pse-blue)[Absorber intercooling (IC)]),
        lq.place(71.2, 2.91, align: left, text(size: 10.5pt, weight: "bold", fill: pse-green)[Intercooling + rich-split (IC + RS)]),
        lq.place(89.2, 4.84, align: right, text(size: 9.8pt, fill: pse-muted)[Nominal target (90%)]),
        lq.place(90.8, 2.94, align: left, box(
          fill: rgb("#E8F6F1"),
          stroke: 0.6pt + pse-green,
          radius: 2.5pt,
          inset: (x: 5pt, y: 2.5pt),
          text(size: 9.8pt, weight: "bold", fill: pse-green)[−16.7% at 90%],
        )),
      )
    },
    {
      [
        - *Broad savings:* Both modifications shift duty downward across all capture targets.
        - *Pinch mitigation:* Above nominal capture, baseline climbs steeply while IC + RS stays flatter.
        - *Native CSV plot:* Compiled directly from `data/pilot_curves.csv` in Latin Modern fonts.
      ]
      v(12pt)
      pse-callout(title: "Plot Provenance", accent: pse-muted)[
        #text(size: 11.5pt)[Synthetic 30 wt% MEA parametric sweep; lines represent continuous model curves.]
      ]
    },
  )
]

// ============================================================================
// SLIDE 7 — Configuration Comparison (Booktabs Table + Caveats, G12 & G18)
// ============================================================================
#pse-slide(
  title: "Design comparison at the nominal capture target",
  takeaway: [Combining intercooling and rich-split delivers the largest duty reduction with moderate area growth.],
  section: "Comparison",
  has-visual: true,
)[
  #v(8pt)
  #set text(size: 13.5pt)
  #table(
    columns: (2.1fr, 1.15fr, 1.0fr, 1.15fr, 1.0fr, 1.0fr),
    align: (left, right, right, right, right, right),
    stroke: none,
    inset: (x: 9pt, y: 9.5pt),
    fill: (x, y) => if y == 0 { pse-surface } else if y == 3 { rgb("#EBF7F2") } else { none },

    table.hline(stroke: 1.3pt + pse-slate),
    table.header(
      [*Configuration (90% CO#sub[2])*],
      [*Reboiler duty*\ #text(size: 10.5pt, fill: pse-muted)[(MJ/kg CO#sub[2])]],
      [*Duty Δ*\ #text(size: 10.5pt, fill: pse-muted)[(%)]],
      [*Solvent flow*\ #text(size: 10.5pt, fill: pse-muted)[(kg/kg CO#sub[2])]],
      [*Rich loading*\ #text(size: 10.5pt, fill: pse-muted)[(mol/mol)]],
      [*HX area*\ #text(size: 10.5pt, fill: pse-muted)[(× base)]],
    ),
    table.hline(stroke: 0.7pt + pse-slate),

    [Baseline absorber–stripper], [3.78], [0.0], [18.4], [0.46], [1.00],
    table.hline(stroke: 0.35pt + pse-rule),
    [Absorber intercooling (IC)], [3.46], [−8.5], [16.1], [0.50], [1.14],
    table.hline(stroke: 0.35pt + pse-rule),
    [#text(weight: "bold", fill: pse-green)[IC + rich-split (selected)]],
    [#text(weight: "bold", fill: pse-green)[3.15]],
    [#text(weight: "bold", fill: pse-green)[−16.7]],
    [#text(weight: "bold")[15.4]],
    [#text(weight: "bold")[0.51]],
    [#text(weight: "bold")[1.22]],
    table.hline(stroke: 1.3pt + pse-slate),
  )

  #v(20pt)

  #pse-two-col(left-fr: 1fr, right-fr: 1fr, gutter: 18pt,
    pse-callout(title: "Operating Advantage", accent: pse-green)[
      Lower circulation trims pump power and column diameter while cutting reboiler steam by one sixth.
    ],
    pse-callout(title: "Claim Limits (G18)", accent: pse-orange)[
      Synthetic 30 wt% MEA basis; excludes CO#sub[2] compression, solvent degradation, and CAPEX.
    ],
  )
]

// ============================================================================
// SLIDE 8 — Why Typst + Touying vs. Beamer (Measured Prototype Evidence)
// ============================================================================
#pse-slide(
  title: "Why Typst + Touying outperforms Beamer",
  takeaway: [Compile-time overflow guards, single-source PFDs, and single-pass builds remove Beamer traps.],
  section: "Engine Assessment",
  has-visual: true,
)[
  #v(4pt)
  #set text(size: 13pt)
  #table(
    columns: (1.15fr, 1.5fr, 2.05fr),
    align: (left, left, left),
    stroke: none,
    inset: (x: 9pt, y: 8pt),
    fill: (x, y) => if y == 0 { pse-surface } else if x == 2 { rgb("#F3F8FC") } else { none },

    table.hline(stroke: 1.2pt + pse-slate),
    table.header(
      [*Capability*],
      [*LaTeX Beamer*],
      [#text(fill: pse-blue)[*Typst 0.15.1 + Touying 0.8.0*]],
    ),
    table.hline(stroke: 0.7pt + pse-slate),

    [*Build*],
    [2–3 `lualatex` passes (5–15 s)],
    [#text(weight: "bold", fill: pse-green)[Single pass, $approx$1.3 s] (full deck)],
    table.hline(stroke: 0.35pt + pse-rule),

    [*Overflow*],
    [Silent footer clipping],
    [#text(weight: "bold", fill: pse-blue)[Compile-time `assert`] (slide + pt excess)],
    table.hline(stroke: 0.35pt + pse-rule),

    [*G21 PFDs*],
    [N external PDFs, scale drift],
    [1 native `process-symbols` helper],
    table.hline(stroke: 0.35pt + pse-rule),

    [*Visuals*],
    [External Matplotlib / TikZ],
    [Native `lilaq` CSV + `fletcher`, LM fonts],
    table.hline(stroke: 0.35pt + pse-rule),

    [*Telemetry*],
    [`pdftotext` scraping],
    [Structured JSON (`typst query`)],
    table.hline(stroke: 1.2pt + pse-slate),
  )

  #v(14pt)

  #pse-callout(title: "Adoption Trade-Offs", accent: pse-orange)[
    *Keep Beamer* for mandated `.tex` venues; *adopt Typst + Touying* for defenses and iteration (`.pptx` notes in `README.md`).
  ]
]
