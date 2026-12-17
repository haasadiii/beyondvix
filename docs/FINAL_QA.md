# Final QA

Quality checks for the final product redesign (branch `redesign/final-product-identity`), run on 17 December 2026.
Everything listed as passed was run. Anything not run is listed under [Not checked](#not-checked).

## Research computations unchanged

| Check | Result |
|---|---|
| Python syntax trees of `analysis.py`, `metrics.py`, `data.py`, `providers/synthetic.py`, `providers/research.py` compared with `main`, all string literals masked | Identical: only text changed |
| API responses on `main` and on this branch: `meta`, `series`, `scores`, `compare` (999 draws), `contrasts` (999 draws), `backtest`, `lab/identification`, `lab/example`; every key and every number compared, strings masked | Identical for all 8 endpoints |
| CSV export, three models, SYN-A, SYN-historical | Byte-identical (348,602 bytes) |

`theory.py`, `validation.py`, `api.py`, the R code, the tests and the synthetic data generator were not modified.
No research estimation was re-run.

## Automated checks

| Command | Result |
|---|---|
| `ruff check src tests demo` | All checks passed |
| `mypy src` | No issues in 15 source files |
| `pytest -q` | 100 passed, 12 skipped. The skipped tests need the local research archive. |
| `node --check` on `app.js` and `demo/shim.js` | No syntax errors |

## Functional checks in the browser (local server, Chromium)

All 27 passed:

- **Fonts:**
  - Instrument Sans (400–700), the Greek and subscript fallback, and the math fallback are all loaded.
  - The body font stack starts with Instrument Sans.
  - Plotly chart text uses Instrument Sans after the font loads.
- **Navigation:**
  - All seven tabs open and set the address.
  - Typing an address such as `#backtest` switches tabs.
  - The Overview links open the lab.
- **Interaction:**
  - Lab sliders and presets update the result.
  - The comparison reacts to model B and to the period, and the contrast table has 6 rows.
  - The dashboard model toggle adds a series.
  - CSV export downloads.
  - The backtest window updates the figure, and all three test groups are present.
  - The dark theme toggles.
- **Network and errors:** no console errors, and no requests to any third party.

## Online demo (static build, Chromium)

The site was built with `demo/build.py`: 42.7 MB, Pyodide 314.0.8 (Python 3.14.2), 19 packages, 37 precomputed responses.
All 15 checks passed:

- **Loading:**
  - The overview renders from precomputed data in 452 ms.
  - The engine is ready after 12.4 s.
  - The engine download is 38.1 MB, and the demo bar states this.
- **Live calculations in the browser:** dashboard date range, comparison block length, lab slider and backtest window. The CSV export has 1,469 lines.
- **Engine and evidence:** Methods shows run metadata from the in-browser engine. The evidence tab shows the research-mode notice.
- **Network and errors:** no third-party requests, no console errors, no failed requests.
- **Mobile:** no horizontal overflow at 390 px.

The demo bar wording was checked against the architecture:
- default views are precomputed;
- other settings are computed in the browser by the BeyondVIX Python code running on Pyodide;
- nothing entered is sent to a server.

## Visual review

Screenshots were taken of all 7 pages at 390, 768 and 1440 px in the light theme, and at 1440 px in the dark theme.
Every round reported no console errors and no horizontal page overflow.

| Cycle | Problems found | Fixes |
|---|---|---|
| 1 | Balance chart labels overlapped below 640 px. The comparison interval statistic overflowed. Text columns in the grid table were right-aligned. Long y-axis titles were cut off. Large counts lacked thousands separators. The hero introduction was too long. | Added a label halo and compact labels on narrow screens. Gave the interval statistic its own size. Left-aligned text columns. Shortened axis titles. Added en-US number formatting. Cut the introduction and moved reading paths to the left column. |
| 2 | No new layout defects at 390 or 768 px. The independent quantitative and editorial reviews arrived in this cycle. | Applied the reviewer corrections: the DQ and DES nulls, the provenance labels, the Known-process value, the breach convention and the bootstrap defaults. See `EDITORIAL_REVIEW.md`. |
| 3 | At 768 px the Overview definitions collapsed to one column too early and left an awkward gap. | The definitions now collapse only below 640 px. |
| Final | The lab's opening paragraph mixed "model" and "forecaster". | Uses "forecaster" consistently for the hypothetical example. The term is defined in `FINANCIAL_TERMINOLOGY.md`. |

The mobile navigation scrolls sideways within its own row; the page itself does not overflow.

## Research evidence page

The research archive is not available in this environment, so the evidence page was checked with an invented placeholder
catalog, injected in the browser. That check covered layout, filtering and the component panel at 1440 and 390 px. It
found no page errors and no overflow. The placeholder screenshots are watermarked and are not committed. **The page has not
been checked against the real archive.**

## Not checked

- **Research mode with the real local archive.** Unavailable here. Owner action: run `beyondvix serve --mode research`
  and open Research evidence.
- **The GitHub Pages deployment of this branch.** It publishes only after merge. It will be verified after the owner merges.
- **Physical phones and tablets, Safari and Firefox.** Checks used Chromium with emulated viewports.
- **Screen readers.** Not tested. Landmarks, tab roles, chart `aria-label`s and table markup were kept.
