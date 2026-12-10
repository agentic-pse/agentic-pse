// Single-source recurring highlighted PFD (G21) built natively on `process-symbols`.
// Parameterized by `active: none | "absorber" | "heat-integration" | "stripper"`.

#import "../../plugin/assets/visualize/process-symbols/lib.typ": (
  draw, ink, flowsheet,
  packed-column, heat-exchanger, pump, distillation-column,
)

#let hi-blue = rgb("#0072B2")
#let hi-orange = rgb("#D55E00")
#let hi-green = rgb("#009E73")
#let hi-violet = rgb("#6F4C9B")
#let hi-fill = rgb("#EBF4FA")
#let muted-line = rgb("#A8B4BC")
#let muted-text = rgb("#7A8690")

#let pfd-pilot(active: none, scale-pct: 112%) = {
  let is-abs = active == "absorber" or active == none
  let is-hx = active == "heat-integration" or active == none
  let is-str = active == "stripper" or active == none

  let line-stroke(on, color, dash: "solid", w-on: 1.4pt, w-off: 0.65pt) = (
    paint: if on { color } else { muted-line },
    thickness: if on { w-on } else { w-off },
    dash: dash,
  )

  let lbl(at, text-body, on, anchor: "north") = draw.content(
    at,
    align(center, text(
      font: "Latin Modern Sans",
      size: 7.8pt,
      weight: if on { "bold" } else { "regular" },
      fill: if on { if active == none { ink } else { hi-blue } } else { muted-text },
    )[#text-body]),
    anchor: anchor,
  )

  let stream-lbl(at, text-body, on, anchor: "south", color: ink) = draw.content(
    at,
    align(center, text(
      font: "Latin Modern Sans",
      size: 7.0pt,
      weight: if on { "bold" } else { "regular" },
      fill: if on { color } else { muted-text },
    )[#text-body]),
    anchor: anchor,
  )

  let arrow(stroke, ..pts) = draw.line(
    ..pts,
    stroke: stroke,
    mark: (end: "stealth", scale: 0.65),
  )

  let zone(a, b, tag) = {
    draw.rect(
      a, b,
      radius: 6pt,
      fill: hi-fill,
      stroke: (paint: hi-blue, thickness: 1.1pt, dash: (4pt, 2.5pt)),
    )
    draw.content(
      ((a.at(0) + b.at(0)) / 2, b.at(1) + 4),
      anchor: "south",
      box(
        fill: hi-blue,
        radius: 2.5pt,
        inset: (x: 6pt, y: 2.5pt),
        text(font: "Latin Modern Sans", size: 6.8pt, weight: "bold", fill: white)[#tag],
      ),
    )
  }

  block(
    width: 100%,
    {
      align(center, scale(scale-pct, reflow: true, flowsheet({
        // Invisible frame anchor so all 3 active states share identical bounding boxes
        draw.rect((-18, -82), (416, 98), stroke: none, fill: none)

        // --- 1. Highlight zone behind the active subsystem (badge sits cleanly above) ---
        if active == "absorber" {
          zone((26, -72), (104, 74), "Active: Absorber")
        } else if active == "heat-integration" {
          zone((106, -79), (256, 74), "Active: Heat Integration")
        } else if active == "stripper" {
          zone((268, -72), (370, 74), "Active: Stripper")
        }

        // --- 2. Process equipment (ISO 10628-style process-symbols) ---
        packed-column((65, 4), "abs")
        pump((134, -52), "p-rich")
        heat-exchanger((188, -14), "hx-cross")
        heat-exchanger((188, 45), "hx-trim")
        heat-exchanger((134, 6), "hx-ic")
        distillation-column((298, 4), "str")

        // --- 3. Process streams (active highlighted, inactive muted) ---
        // Flue gas inlet & treated gas outlet
        arrow(
          line-stroke(is-abs, hi-violet, dash: (2pt, 1.8pt)),
          (-6, -36), "abs.gas-inlet",
        )
        arrow(
          line-stroke(is-abs, hi-violet, dash: (2pt, 1.8pt)),
          "abs.gas-outlet", (65, 63), (-6, 63),
        )

        // Absorber intercooler loop (mid-column draw -> Intercooler -> return routed below symbol)
        arrow(
          line-stroke(is-hx, hi-blue),
          (95, 6), "hx-ic.inlet",
        )
        arrow(
          line-stroke(is-hx, hi-blue),
          "hx-ic.outlet", (154, 6), (154, -13), (95, -13),
        )

        // Rich MEA: Absorber bottom -> Pump -> Cross-HX -> Stripper feed
        arrow(
          line-stroke(is-abs or is-hx, hi-blue),
          "abs.liquid-outlet", (65, -52), "p-rich.inlet",
        )
        arrow(
          line-stroke(is-hx, hi-blue),
          "p-rich.outlet", (162, -45), (162, -14), "hx-cross.inlet",
        )
        arrow(
          line-stroke(is-hx or is-str, hi-blue),
          "hx-cross.outlet", (258, -14), (258, 4), "str.feed",
        )

        // Rich-split cold bypass branch (dashed green, broken cleanly across vertical hot-lean line at x=188)
        draw.line(
          (162, -34), (183, -34),
          stroke: line-stroke(is-hx, hi-green, dash: (3.5pt, 2pt)),
        )
        arrow(
          line-stroke(is-hx, hi-green, dash: (3.5pt, 2pt)),
          (193, -34), (246, -34), (246, 24), (286, 24),
        )

        // Hot Lean MEA: Stripper bottoms -> Cross-HX -> Trim Cooler process ports -> Absorber top
        arrow(
          line-stroke(is-str or is-hx, hi-orange),
          "str.bottoms", (336, -23), (336, -58), (188, -58), "hx-cross.utility-in",
        )
        arrow(
          line-stroke(is-hx, hi-orange),
          "hx-cross.utility-out", (188, 18), (214, 18), (214, 45), "hx-trim.outlet",
        )
        arrow(
          line-stroke(is-abs or is-hx, hi-blue),
          "hx-trim.inlet", "abs.liquid-inlet",
        )

        // CO2 overhead product from Stripper condenser
        arrow(
          line-stroke(is-str, hi-violet, dash: (2pt, 1.8pt)),
          "str.distillate", (408, 31),
        )

        // --- 4. Equipment labels (nouns, zero overlap with streams or highlight borders) ---
        lbl((65, -58), [Absorber], is-abs)
        lbl((134, -67), [Rich pump], is-hx)
        lbl((134, 22), [Intercooler], is-hx, anchor: "south")
        lbl((204, -10), [Cross-HX], is-hx, anchor: "south-west")
        lbl((188, 61), [Lean cooler], is-hx, anchor: "south")
        lbl((298, -38), [Stripper], is-str)

        // --- 5. Stream annotations ---
        stream-lbl((6, -33), [Flue gas], is-abs, anchor: "south", color: hi-violet)
        stream-lbl((4, 66), [Treated gas], is-abs, anchor: "south", color: hi-violet)
        stream-lbl((375, 34), [CO#sub[2] product], is-str, anchor: "south-west", color: hi-violet)
        stream-lbl((220, -37), [Rich-split], is-hx, anchor: "north", color: hi-green)
        stream-lbl((218, -61), [Hot lean MEA], is-str or is-hx, anchor: "north", color: hi-orange)
        stream-lbl((144, 48), [Lean MEA], is-abs or is-hx, anchor: "south", color: hi-blue)
        stream-lbl((331, -12), [Reboiler], is-str, anchor: "west", color: ink)
        stream-lbl((331, 18), [Condenser], is-str, anchor: "west", color: ink)
      })))
      v(2pt)
      align(center, text(size: 10pt, fill: rgb("#5B6770"), style: "italic")[
        Simplified slide PFD (30 wt% MEA benchmark; single-source `process-symbols` component).
      ])
    },
  )
}
