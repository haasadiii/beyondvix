# Five-minute demo script

Start: `beyondvix serve` (synthetic) or `beyondvix serve --mode research` (local archive). Open
http://127.0.0.1:8000. Each step shows real, recomputed numbers.

**0:00 – Overview (30 s).** Read the question and the identity ΔR = −G + E₁ − E₀. Point at the mode banner:
synthetic means simulated, and research means locally held archived forecasts, rescored without refitting.

**0:30 – Information–Model Risk Lab, panel 1 (75 s).** The sliders start at the manuscript-style
illustration: σ = 1 / 2, rich forecasts scaled by 1.5. G ≈ 0.189 but E₁ ≈ 0.217, so ΔR > 0 and the
rich method loses despite having better information. Click *Oracles (no model risk)*: ΔR = −G and the rich
method wins. Drag k_s1 slowly from 1.0 upwards and watch the waterfall cross zero. That crossing is the
break-even condition G = E₁ − E₀.

**1:45 – Panel 2, identification (60 s).** One observed loss difference is one line, not one point.
Everything on the line fits the data equally well. In synthetic mode the star shows the truth, which can
be computed only because the data-generating process is known. In research mode there is no star, and the
app says so.

**2:45 – Panel 3 and Model Comparison (60 s).** Show the historical-vs-holdout sign reversal of the
primary pair. In Model Comparison, show the contrast grid: CIs, unadjusted p, and Holm-adjusted p within
each period. In research mode, scroll to the archived table to show the same means, from a different
bootstrap draw.

**3:45 – Risk Dashboard and Backtesting (60 s).** Pick a market and a short date range, toggle models and
hover a breach. In Backtesting, switch to the holdout period: the sparse-hit warnings appear, and
P(0 adjacent hits) shows why conditional coverage tests are fragile at n = 229.

**4:45 – Research Documentation (15 s).** Show the execution labels, model cards and the run-metadata
download. In research mode, run *Verify archive manifest*.

Key messages: identification honesty, scores vs significance, retrospective ≠ prospective.
