# Typst + Touying 0.8.0 Engineering Slide Engine Prototype

Track D pilot prototype (`Refs #111`) evaluating **Typst `0.15.1` + `@preview/touying:0.8.0`** as a modern engineering presentation engine alongside LaTeX/Beamer (Moloch).

## Quickstart

Run from the repository root:

```sh
python3 pse-plugin/prototypes/typst-touying-pilot/build_pilot.py
```

All generated files (`pilot-deck.pdf`, `slide-telemetry.json`, 180 DPI slide PNGs, and a 4×2 `contact-sheet.png`) are written outside Git to `/tmp/typst-touying-pilot-preview/` by default (`--out-dir` overrides; `--no-contact-sheet` skips ImageMagick `montage`). Slide PNGs and `contact-sheet.png` are rendered in a temporary directory and moved atomically only after rendering succeeds, replacing only numeric `slide-<N>.png` files.

## Pinned Toolchain & Packages

- **Compiler:** Typst `0.15.1` (auto-discovered via `~/.local/bin/typst-0.15.1`, `PATH`, or Quarto's bundled Typst, mirroring `process-symbols/scripts/build.py`)
- **Fonts:** Latin Modern (`Latin Modern Sans`, `Latin Modern Roman`, `Latin Modern Mono`, `Latin Modern Math`) discovered via `kpsewhich` with `--ignore-system-fonts --ignore-embedded-fonts`
- **Typst Universe packages:**
  - `@preview/touying:0.8.0` (16:9 slide engine, counters, and progress bar)
  - `@preview/cetz:0.5.3` (transitively imported via `plugin/assets/visualize/process-symbols/`)
  - `@preview/fletcher:0.6.0` (native workflow / architecture diagram on Slide 2)
  - `@preview/lilaq:0.6.0` (native CSV-driven parametric plot on Slide 6)

## Owned Files

| File | Purpose |
| --- | --- |
| `pse-deck.typ` | Reusable Moloch-inspired 16:9 house template (`#pse-deck`, `#pse-title-slide`, `#pse-section`, `#pse-slide`, `#pse-two-col`, `#pse-callout`, `#pse-step-list`), compile-time overflow guard, and `<pse-slide-meta>` telemetry emitter. |
| `pfd-pilot.typ` | Single-source G21 recurring highlighted PFD built directly on `plugin/assets/visualize/process-symbols/lib.typ`, parameterized by `active: none \| "absorber" \| "heat-integration" \| "stripper"`. |
| `data/pilot_curves.csv` | Generic textbook-scale synthetic 30 wt% MEA CO2 capture sweep read natively by `lilaq`. |
| `pilot-deck.typ` | 8-slide engineering showcase covering title, `fletcher` workflow, 3 G21 highlighted PFD steps, `lilaq` CSV plot, `booktabs` comparison table, and Beamer vs. Typst assessment. |
| `overflow-demo.typ` | 1-slide negative test that intentionally overflows vertically to verify the compile-time `assert` aborts with slide title and excess height in `pt`. |
| `build_pilot.py` | Standard-library build, timing, `typst query` telemetry verification, overflow negative test, `pdffonts` Type 3 check, and PNG/contact-sheet renderer. |

## Compile-Time Overflow Guards

Every `#pse-slide` wraps both its header title (`<= 2` lines inside the fixed 52pt header banner) and its takeaway + body inside `layout()` / `measure()` `assert` guards, and `#pse-section` asserts that divider slides fit on a single page:

```typst
layout(avail => context {
  let sz = measure(width: avail.width, inner)
  let overflow = sz.height - avail.height
  assert(
    sz.height <= avail.height,
    message: "Slide overflow on \"" + title-str + "\": content height "
      + str(calc.round(sz.height.pt(), digits: 1)) + "pt exceeds available "
      + str(calc.round(avail.height.pt(), digits: 1)) + "pt by "
      + str(calc.round(overflow.pt(), digits: 1)) + "pt. Cut text, shorten labels, or split the slide (G7).",
  )
  inner
})
```

Verified by `build_pilot.py` negative probes:

- **Body overflow (`overflow-demo.typ`):** `error: assertion failed: Slide overflow on "Intentional vertical overflow verification": content height 421.6pt exceeds available 375.6pt by 46pt.`
- **Header title overflow (3-line title probe):** `error: assertion failed: Slide header overflow on "...": header height 49.1pt exceeds available 44pt by 5.1pt. Shorten the slide title to <= 2 lines.`
- **Section divider overflow (`#pse-section` probe):** `error: assertion failed: Section divider overflow on "Intentionally oversized section divider": content height 428.4pt exceeds available 377.6pt by 50.8pt.`

## Structured Slide Telemetry

Each slide emits `<pse-slide-meta>` metadata readable as JSON:

```sh
typst query --root . --field value pse-plugin/prototypes/typst-touying-pilot/pilot-deck.typ "<pse-slide-meta>"
```

On Typst `0.15.1`, `typst query` works and emits a deprecation hint pointing to `typst eval 'query(<pse-slide-meta>).map(it => it.value)' --in <file>`.

## Verified Build Results

- **Compile time (`pilot-deck.typ`, 8 slides with 3 native PFDs, `fletcher` diagram, and `lilaq` CSV plot):** `1582.6 ms` (run 1), `1465.1 ms` (run 2; `1242.7 ms` lowest measured warm run) — single pass, no auxiliary files or multi-pass reruns.
- **Fonts (`pdffonts`):** 7 embedded CID Type 0C Latin Modern subsets (`LMSans10-Bold`, `LMSans10-Regular`, `LMSans10-Oblique`, `LatinModernMath-Regular`, `LMMono10-Regular`, `LMMono10-Italic`, `LMMonoLt10-Bold`), **0 Type 3 fonts**.
- **Word budget telemetry:** `<pse-slide-meta>` counts authored slide prose and table text extracted from the Typst content tree (excluding labels drawn inside opaque `cetz`/`fletcher`/`lilaq` canvases, whose total rendered token count is checked on the compiled PDF by `latex_visual_qa.py`). All 8 slides pass `<= 80` authored prose/table words (`18, 58, 69, 69, 74, 70, 75, 80`), and `#pse-slide` defaults to `has-visual: false`.
- **Visual QA:** Every rendered 180 DPI slide PNG and the 4×2 contact sheet was inspected directly for zero clipping, zero text/arrow overlap, locked PFD geometry across Slides 3–5, grayscale-distinct plot dash patterns, and crisp Latin Modern typography.

## Editable `.pptx` Export Findings

Tested both `typ2pptx 0.2.3` (via `uvx typ2pptx`) and Typst `0.15.1`'s native `--format svg` output against `pilot-deck.typ`:

1. **`typ2pptx 0.2.3` direct `.typ` mode — blocked by Typst version lag:** `typ2pptx 0.2.3` bundles `typst-ts-cli` compiled against **Typst `0.14.2`**, which fails immediately on `@preview/touying:0.8.0`, `@preview/cetz:0.5.3`, and `@preview/fletcher:0.6.0` (`error: package requires Typst 0.15.0 or newer (current version is 0.14.2)`).
2. **`typ2pptx 0.2.3` `.svg` mode on Typst `0.15.1` SVG — incompatible SVG dialect:** Running `typst compile --format svg` succeeds cleanly (`82–264 KB` per slide), but Typst's standard SVG outlines glyphs as `<path>`/`<use>` rather than `typst-ts-cli`'s text-annotated SVG schema. Feeding that SVG into `typ2pptx` mis-parsed a single `841.89 × 473.56` slide as 3 truncated `841.89 × 105.41` slides with `Font variants: 0`.
3. **Working `.pptx` path today (locked-slide bridge):** Follow PSE G19 — iterate in Typst and export `.pptx` only from a locked final deck. Because `python-pptx` rejects SVG in its standard picture API (`add_picture`), the working locked-final `.pptx` bridge today is 300 DPI PNG (`typst compile --format png --ppi 300`) placed full-bleed into a 16:9 PowerPoint deck via `python-pptx` (`typst compile --format svg` remains available for web/vector tools). Re-test `typ2pptx` once it ships a Typst `0.15.x` `typst-ts-cli` binary.

## Typst + Touying vs. Beamer Summary

| Criterion | LaTeX Beamer (Moloch) | Typst 0.15.1 + Touying 0.8.0 |
| --- | --- | --- |
| Build speed | Multi-pass `lualatex` rebuild | Single pass (~1.3–1.7 s full deck, measured) |
| Overflow detection | Silent clipping; visual QA only | Hard compile-time `assert` (body, header, divider) |
| Recurring G21 PFDs | N external PDFs + scaling drift | 1 parameterized `process-symbols` function |
| Plots & diagrams | External Matplotlib / TikZ rebuilds | Native `lilaq` CSV + `fletcher`, exact LM fonts |
| Telemetry | `pdftotext` scraping | Structured JSON via `typst query` / `typst eval` |
| Editable `.pptx` | Same limitation (locked PDF/PNG bridge) | Locked 300 DPI PNG bridge via `python-pptx`; `typ2pptx` awaiting `0.15.x` |
| Venue `.tex` requirement | Required when a conference mandates `.tex` | Not applicable when `.tex` source is required |
