# Five-minute demo script

Start: `beyondvix serve` (synthetic) or `beyondvix serve --mode research` (local archive), then open
http://127.0.0.1:8000. The [online demo](https://haasadiii.github.io/beyondvix/) works the same way on synthetic data.
Every step shows real, recomputed numbers.

**0:00 – Overview (30 s).** Read the question and the risk balance next to it: the default two-regime example,
where the better-informed forecaster loses. Then read the identity ΔR = −G + E₁ − E₀. Point at the banner:
synthetic means simulated, and research means locally held archived forecasts, rescored without refitting.

**0:30 – Decomposition lab, part 1 (75 s).** The sliders start at the study example: σ = 1 / 2, I₁ forecasts
scaled by 1.5. G ≈ 0.189 but E₁ ≈ 0.217, so ΔR > 0 and the better-informed forecaster loses despite having
better information. Click *No model risk: both at their oracles*: ΔR = −G and the better-informed forecaster wins.
Drag k_s1 slowly up from 1.0 and watch the net bar cross the fulcrum. That crossing is the break-even condition
G = E₁ − E₀.

**1:45 – Part 2, identification (60 s).** One observed loss difference is one line, not one point.
Everything on the line fits the data equally well. In synthetic mode the star marks the known-process value for
the sample, which can be computed only because the data-generating process is known. In research mode there is
no star, and the app says so.

**2:45 – Part 3 and Model comparison (60 s).** Show the change of sign of the primary pair between the historical
period and the holdout, and say that it is descriptive, not a tested break. In Model comparison, show Figure 2 and
Table 2: filled markers are Holm-significant within a period, hollow ones are not. In research mode, scroll to the
archived table to show the same means from a different bootstrap draw.

**3:45 – Risk forecasts and Backtesting (60 s).** Pick a market and a short date range, toggle models and hover a
breach. In Backtesting, switch to the holdout period: the sparse-breach warnings appear, and P(no adjacent breaches)
shows why the independence tests are fragile at n = 229.

**4:45 – Methods (15 s).** Show the execution labels, the model definitions and the run-metadata download. In
research mode, run *Verify the archive manifest*.

Key messages: identification honesty, scores versus significance, retrospective ≠ prospective.
