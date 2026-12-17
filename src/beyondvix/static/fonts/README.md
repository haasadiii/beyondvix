# Fonts

All fonts are self-hosted and licensed under the SIL Open Font License 1.1. The application loads nothing from
external font services, and it does not depend on fonts installed on the reader's computer.

| File | Family in CSS | Source | License |
|---|---|---|---|
| `instrument-sans-latin-wght-normal.woff2`, `instrument-sans-latin-ext-wght-normal.woff2`, `…-italic.woff2` | Instrument Sans (variable weight 400–700) | Instrument Sans Project, via the `@fontsource-variable/instrument-sans` 5.3.1 package, unmodified | `OFL-InstrumentSans.txt` |
| `symbols-text-400.woff2`, `symbols-text-600.woff2` | BeyondVIX Symbols | Subset of Noto Sans Regular and SemiBold (notofonts.github.io): Greek letters, superscript and subscript digits, combining accents | `OFL-Noto.txt` |
| `symbols-math-400.woff2` | BeyondVIX Math | Subset of Noto Sans Math Regular: arrows and the mathematical operators used in the interface | `OFL-Noto.txt` |

Instrument Sans has no Greek, subscript or mathematical glyphs. The two symbol subsets supply only those characters,
through `unicode-range`, so that Δ, σ, α, ≥, ⊆ and the subscripts in E₁ and E₀ never fall back to a system font.
The subsets were made with `pyftsubset` (fontTools); neither family declares a Reserved Font Name.
