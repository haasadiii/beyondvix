# Design system: The Risk Balance

BeyondVIX asks one question: does information gain outweigh model risk? The identity
ΔR = −G + E₁ − E₀ answers it as a balance. Information gain pulls the expected loss difference
one way, model risk pushes it the other, and zero is the pivot. The visual identity is built from that
balance and from nothing decorative.

![Before and after: Overview](screenshots/before-after-overview.png)

## Identity

- **Mark.** A beam tilted on a bronze fulcrum, with a bordeaux weight on the lower end (inline SVG in
  `index.html`, 30 × 22). It is the same figure as the lab's chart, reduced to three shapes.
- **Wordmark.** "Beyond**VIX**" in Instrument Sans: "Beyond" at weight 650, "VIX" at weight 450, with
  −0.022 em tracking. The descriptor "Model Risk Intelligence Lab" sits after a hairline rule and is hidden
  below 900 px.
- **The risk balance chart** (`drawBalance` in `app.js`). A horizontal waterfall on a symmetric scale around a
  zero line, with a bronze fulcrum under zero. It shows −G (teal), +E₁ (copper), −E₀ (blue) and the net ΔR
  (ink), with signed values at the bar ends. It is used twice: on the Overview, from the default example, and
  in the lab, where it updates live. The scale steps through 1, 2, 2.5 and 5 × 10ᵏ so that it does not jump
  as a slider moves. It is drawn in SVG at the element's real pixel width, so text never scales down on
  phones.

## Typography

One family, **Instrument Sans** (variable, weights 400–700), is self-hosted as WOFF2 from
`@fontsource-variable/instrument-sans` 5.3.1 and used for everything: the wordmark, headings, navigation,
controls, tables, chart labels, tooltips and body text. No external font service is contacted.

Instrument Sans has no Greek letters, sub- or superscript digits or mathematical operators. Two subset
faces cover them, scoped with `unicode-range` so they never replace Latin text:

| Face | Source | Covers |
|---|---|---|
| BeyondVIX Symbols (400, 600) | Noto Sans | Greek, ¹ ² ³, ⁰–⁹, ₀–₉, combining accents (ΔR̂) |
| BeyondVIX Math (400) | Noto Sans Math | ← → ⇒ ∂ ∆ ∈ ∑ √ ∞ ∫ ≈ ≠ ≤ ≥ ⊆ |

Licenses are in `src/beyondvix/static/fonts/` (SIL OFL 1.1). The stack is
`"Instrument Sans", "BeyondVIX Symbols", "BeyondVIX Math", system-ui, sans-serif`.

| Role | Size / weight / tracking |
|---|---|
| Overview headline | clamp(38–66 px) / 600 / −0.038 em, max 12.5 ch |
| Page headline | clamp(30–42 px) / 600 / −0.028 em |
| Section and part titles | 21–23 px / 600 / −0.02 em |
| Dek (standfirst) | 17.5 px / 400, max 68 ch |
| Body | 15.5 px / 400 / line height 1.6 |
| Eyebrows and kickers | 12 px / 600 / +0.07 em, uppercase |
| Tables | 13.5 px, tabular numerals |
| Key figures | 24 px / 550 / −0.02 em, tabular numerals |

Numbers use tabular figures (`font-variant-numeric: tabular-nums`) everywhere they align, and a true minus
sign (U+2212). Instrument Sans has no `lnum` feature, but its figures are lining by default. Plotly waits up
to 2.5 s for the faces before its first draw, and every chart is redrawn when `document.fonts` reports a
later load. QA confirms that Plotly's SVG text uses Instrument Sans (see `FINAL_QA.md`).

## Color

The neutral editorial ground replaces the earlier cream-and-navy palette. The brand accent is used only for
identity and interaction: the selected tab, links, focus rings, the primary button and slider tracks.

| Token | Light | Dark | Use | Contrast on ground |
|---|---|---|---|---|
| `--bg` | #F5F4F2 | #18171A | ground | |
| `--surface` | #FFFFFF | #201F23 | inputs, hover | |
| `--ink` | #242326 | #ECEAE6 | text, main chart lines | 14.2 : 1 |
| `--ink-2` | #47444B | #C8C5C0 | secondary text | 8.7 : 1 |
| `--muted` | #68646D | #9D99A2 | captions, axis labels | 5.3 : 1 / 6.4 : 1 |
| `--brand` | #772B40 | #D98CA0 | bordeaux accent | 8.7 : 1 |
| `--bronze` | #B78B55 | #C89C66 | mark, fulcrum, figure numbers (as `--bronze-text` #80592A) | 5.7 : 1 (text) |
| `--g` | #1A6F68 | #4DB3A6 | information gain G | 5.4 : 1 |
| `--e1` | #B0541F | #E08A55 | model risk E₁ | 4.6 : 1 |
| `--e0` | #2F5E9E | #7EA3DC | model risk E₀ | 5.9 : 1 |
| `--warn` / `--bad` | #8A5A00 / #A3343A | #D9A441 / #EA7A80 | cautions / errors only | ≥ 5.4 : 1 |

Every text token meets WCAG 2.2 AA (4.5 : 1) on its ground in both themes. The proposed starting colors
(#F5F4F2, #FFFFFF, #242326, #772B40, #B78B55) were kept. Bronze is too light for text, so a darker
`--bronze-text` step carries figure numbers and group labels.

**Visualization palette.** Models keep one color in every chart, assigned by their position in the model
list, never by selection order. The eight light steps (#2F5E9E, #C0612B, #0A8A68, #8657A8, #A6791E, #C2456E,
#2B8FC2, #6E8A1A) and their dark steps were checked with the dataviz palette validator for lightness band,
chroma floor, color-vision-deficiency separation of adjacent pairs and contrast; all checks pass. The
baseline model is blue and the better-informed model copper, matching E₀ and E₁. The two periods use ink and
bronze (`--p1`, `--p2`), and Holm significance is shown by filled versus hollow markers, so identity never
rests on color alone.

## Composition

- **No cards.** Content is organized by rules: 2 px ink rules open a reading block, a figure or a key-figure
  row, and 1 px hairlines separate rows. There are no shadows except on the transient toast, no gradients and
  no rounded containers. Execution labels are small square hairline tags, not pills.
- **Reading block.** On analytical pages the result comes first, in a wide column at 17 px. The question and
  the limits sit beside it at 14 px, and the block stacks below 900 px. The limits stay visible: they are
  material qualifications, not footnotes.
- **Figures** are numbered (Figure 1–8, Table 1–4), titled with the analysis, market and period, and carry
  a note on units and how to read them.
- **Progressive disclosure.** Robustness scores and combination diagnostics are in `details` sections. Each
  page ends with one "Next" link that follows the research path: question, forecasts, comparison,
  decomposition, validation, evidence, methods.

Each page has a layout for its purpose:

| Page | Composition |
|---|---|
| Overview | Asymmetric hero: question and actions on the left, the live risk balance on the right. Then the equation band with three definitions, result and explore columns, provenance, and the author section. |
| Risk forecasts | Workspace: controls, a full-width chart, then the reading block and the score table. |
| Model comparison | Controls, reading, a key-figure row, the significance chart, the full table, then the cumulative path. |
| Decomposition lab | Instrument: sticky controls on the left, key figures, the balance and the verdict on the right. |
| Backtesting | The test table grouped by what each test checks (coverage, independence, conditional calibration), with a result column. |
| Research evidence | The release record with a reading guide, then the component explorer (local research mode). |
| Methods | A publication: sticky contents, a 720 px text column, definition tables for formulas. |

## Responsive behavior

Breakpoints are at 1080 px (hero, lab and Methods stack), 900 px (reading blocks and two-column sections
stack) and 640 px (phone sizes, two-column key figures, a single-column lab, compact charts). The tab bar
scrolls horizontally on narrow screens. QA covers 390, 768 and 1440 px in light mode and 1440 px in dark mode,
with no horizontal overflow on any page.
