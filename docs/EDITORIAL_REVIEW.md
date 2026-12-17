# Editorial review

What changed in the interface language and presentation during the final product redesign, and why.
Statistical content, model definitions and conclusions were not changed; only how they are named and explained.

## Process

1. **Scientific accuracy.** Every claim was checked against the code that produces it (`analysis.py`, `metrics.py`,
   `theory.py`) and against the rules in `CLAUDE.md`. An independent quantitative reviewer read the full interface
   copy and raised 12 points; 11 were applied.
2. **English fluency.** A separate editorial reviewer read every headline, label, caption, tooltip, table header,
   warning and dynamically generated sentence and raised 35 points; most were applied, the rest are listed below.
3. **Rendered review.** Changed copy was read in the running application at 390, 768 and 1440 px, because truncation
   and line breaks change how a label reads.

## Principles

- Each page states the question it answers, the result, and the limits of that result, in that order.
- One name per concept, used everywhere: *baseline model (I₀)*, *better-informed model (I₁)*, *information gain G*,
  *excess risk E₁, E₀*, *net effect ΔR*.
- Hypothesis-test results say what was rejected or not rejected, never that something was "proven" or "equal".
- A lower observed score is a point estimate, not superiority; superiority is claimed only through a test.
- Every number carries its provenance: exact, recomputed, archived or reproduced; synthetic data is always labeled.
- American English spelling and punctuation throughout.

## Terminology

| Before | After | Reason |
|---|---|---|
| rich method, rich forecaster | better-informed model (I₁) | "Rich" is a research-group shorthand, not standard usage; the model is defined by its information set. |
| baseline forecaster | baseline model (I₀) | Consistent noun for both sides of the comparison. |
| Information–model risk lab | Decomposition lab | Names what the page does: it decomposes ΔR into G, E₁ and E₀. |
| An exact two-state world | A two-regime example, computed exactly | "Regime" is the standard term for a volatility state; "world" was informal. |
| Truth (known only in the synthetic world) | Known-process value for this sample (synthetic only) | It is a sample estimate under the known process, not a population truth. |
| hits, hit rate | breaches, breach rate | One term for a return below VaR, matching the backtesting tables. |
| realised, favours, catalogued | realized, favors, cataloged | American spelling. |
| Risk dashboard | Risk forecasts | The page shows forecasts against returns; "dashboard" described the old layout. |

## Headlines

| Page | Before | After |
|---|---|---|
| Overview | Is richer information worth its model risk? | Does information gain outweigh model risk? |
| Risk forecasts | Risk dashboard | Forecasts against realized returns |
| Model comparison | Model comparison | Is one model’s loss reliably lower? |
| Decomposition lab | Information–model risk lab | The risk balance |
| Backtesting | Backtesting | Are the forecasts calibrated? |
| Research evidence | Research evidence | Does the original code reproduce its results? |
| Methods | Methods | Methods and definitions |

The page name stays in the navigation and in a small label above the headline; the headline states the question.
"Does information gain outweigh model risk?" was chosen over "When more information isn't enough" because it is the
question the study tests, and its answer can be either yes or no.

## Section structure

| Before | After |
|---|---|
| What is tested · What the evidence shows · What it does not establish | Question · Result · Limits |
| This session | Data in use |

The three-part structure is kept on every analytical page; the shorter labels let the result come first.

## Statistical wording

| Before | After |
|---|---|
| DQ, VaR calibration: "VaR breaches unpredictable from lagged residual and forecast" | DQ, VaR: "E[1{y < q} − 0.05 \| lagged residual, VaR] = 0: correct breach rate, not predictable" |
| DES, ES calibration: "ES shortfalls unpredictable from lagged residual and forecast" | DES, ES: the null states that the tail mean beyond VaR matches ES and is not predictable |
| The Kupiec test rejects … for none of the models | The Kupiec test does not reject correct coverage at 5% for any of the models |
| Bootstrap of fixed realised losses does not re-create parameter estimation. | Resampling fixed realized losses does not capture parameter-estimation error. |
| Negative values favour the rich method. | Below zero, the better-informed model wins. |

The DQ and DES rows now state the null hypothesis exactly, so a reader can see what a rejection means. The Kupiec
sentence no longer reads as a finding when nothing was rejected. The bootstrap caveat now names what is missing.

## Additions made for accuracy

- **Exact versus recomputed.** The provenance table separates exact theoretical values from recomputed statistics.
- **Breach convention.** Methods notes that breaches are y < VaR, while the exact binomial test counts y ≤ VaR, the
  convention of the archived study.
- **Unadjusted intervals.** Figure 2 states that its intervals are not adjusted for multiple comparisons; Table 2 is.
- **Bootstrap draws.** Methods states the defaults: 3,999 draws, 999 on the Overview and in the lab.
- **References.** The DQ test is attributed to Engle and Manganelli (2004).

## Points not applied

- **"49 of 49 re-executions" rephrased as tasks.** Not applied: it is a documented release figure and is kept verbatim.
- **Renaming "Model Risk Intelligence Lab".** Not applied: it is the product descriptor, a branding choice for the owner.

## Typography, layout and usability

| Area | Before | After |
|---|---|---|
| Typeface | Charter-family serif headings and Inter text, rendered with whatever the visitor had installed (often Georgia and Segoe UI) | Instrument Sans throughout, self-hosted, with Greek and math fallbacks; tabular lining figures kept |
| Overview | Long introduction and full table of contents | Question, an annotated loss balance, definitions, two next actions |
| Lab | Sliders above the results | Sticky controls beside the balance chart and readout |
| Backtesting | One flat table | Tests grouped by coverage, independence and conditional calibration |
| Comparison | Uniform markers | Filled markers when Holm-adjusted p < 0.05, hollow otherwise |
| Authorship | Not shown | A restrained About section and footer |

Before-and-after screenshots: [`screenshots/before-after-overview.png`](screenshots/before-after-overview.png),
[`screenshots/before-after-lab.png`](screenshots/before-after-lab.png).
