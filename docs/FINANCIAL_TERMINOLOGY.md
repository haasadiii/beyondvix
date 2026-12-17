# Financial and statistical terminology

These are the terms used in the interface, with the convention each follows. Definitions follow the code
(`metrics.py`, `inference.py`, `validation.py`, `theory.py`) and the references in the README.

## Forecasts and scores

| Term | Usage in BeyondVIX |
|---|---|
| Value-at-Risk (VaR), q | One-day 5% lower-tail quantile forecast of the daily log return in percent, stored as a signed return (q < 0). |
| Expected Shortfall (ES), e | Expected return below VaR, signed (e ≤ q < 0). "ES magnitude" means s = −e. |
| Breach (hit) | y < q, strictly below VaR. The exact binomial test counts y ≤ q, following the archived computation; the two differ only if a return equals VaR exactly. |
| FZ0 loss | The Patton–Ziegel–Chen (2019) member of the Fissler–Ziegel family, strictly consistent for (VaR, ES). Lower is better. Its level shifts by log c under rescaling, so only signed paired differences are reported, never percentage improvements. |
| Pinball loss | Quantile loss for VaR alone. |
| Strictly consistent | In expectation, the true (VaR, ES) attains the unique lowest score. |

## Information and model risk

| Term | Usage |
|---|---|
| Information set I₀, I₁ | Nested: I₀ ⊆ I₁. I₀ is past returns; I₁ adds the signal (or, in the lab, the volatility regime). |
| Better-informed model | The fitted model that uses I₁. In synthetic mode it is **Signal-augmented**. "Rich method" and "rich forecaster" were replaced because they are informal and ambiguous. |
| Forecaster (lab only) | A forecasting rule in the hypothetical two-regime example, defined as its oracle VaR and ES scaled by k_q and k_s. Used instead of "model" because nothing is fitted to data. |
| Baseline | The fitted model that uses I₀. In synthetic mode it is **Baseline EWMA**. |
| Oracle forecast | The best attainable forecast given an information set. It is available only when the data-generating process is known. |
| Information gain, G | Expected score of the I₀ oracle minus that of the I₁ oracle. G ≥ 0. More information can only improve the oracle, never necessarily the fitted model. |
| Model risk, E₁ and E₀ | Excess expected loss of each fitted model over its own oracle (also called excess forecast risk). |
| ΔR | Expected loss of the better-informed model minus the baseline's: ΔR = −G + E₁ − E₀ exactly. Negative favors the better-informed model. |
| Identification | Observed losses estimate ΔR only. G, E₁ and E₀ cannot be separated with real data. The synthetic data show a known-process value, which is a sample estimate, so E₀ can be slightly negative. |

## Inference

| Term | Usage |
|---|---|
| Paired difference | d_t = FZ0(A) − FZ0(B); a negative mean favors A. |
| HAC t-test | Heteroskedasticity- and autocorrelation-consistent test of a zero mean, Bartlett (Newey–West) kernel, 10 lags. |
| Block bootstrap | Circular moving-block bootstrap: block 10, 3,999 draws by default (999 on the Overview and in the lab), fixed seed. Percentile intervals and centered p-values. Resampling realized losses does not capture parameter-estimation error. |
| Holm adjustment | Family-wise error control across the three markets within each period; bootstrap and HAC p-values are adjusted separately. It is valid only for a pre-specified pair. |
| Statistical significance | Always stated with its level and whether it is adjusted. A lower mean score is never called superior without a test. Failing to reject is never described as equality. |

## Backtests

| Test | Null hypothesis (as stated in Table 3) |
|---|---|
| Kupiec | The breach probability is 5%. |
| Exact binomial | The breach probability is 5% (independent breaches), with a Clopper–Pearson interval. |
| Christoffersen independence | A breach today does not change tomorrow's breach probability. |
| Christoffersen conditional coverage | The breach rate is 5% and breaches are independent. |
| Dynamic quantile (DQ) | E[1{y < q} − 0.05 given the lagged residual and VaR] = 0: correct rate and no predictability (Engle and Manganelli, 2004, in the Patton–Ziegel–Chen form). |
| Dynamic ES (DES) | E[1{y < q}·y/(0.05·e) − 1 given the lagged residual and ES] = 0: the tail mean beyond VaR matches ES and is not predictable. |

"Not rejected" means that the data do not contradict the null hypothesis, not that it is true.

## Periods and provenance

| Term | Usage |
|---|---|
| Out-of-sample | Forecasts are scored only on dates after the information used to make them. |
| Retrospective holdout | Rules were frozen before scoring, but prices had already been realized. It is never called prospective validation. |
| Post-holdout benchmark | A model added after the holdout (GJR-FHS); it is not part of the frozen core model set. |
| Execution labels | `rescoring`, `new execution`, `archived`, `exact computation`, `reproduced · new execution`. Every number carries one. |
| Release record | The 94 components (15 integrated, 69 executable, 3 archived only, 2 superseded, 5 excluded) and 49 of 49 re-executions (22 exact, 27 with numerical differences), as reported by the local engine at release. They are not recomputed by the app. |
