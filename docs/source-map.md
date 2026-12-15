# Source map (sanitized)

This public file describes *what the research adapter reads and how*. It contains no data or results.
A detailed private provenance manifest (member hashes, sizes and the execution log) is kept outside the
repository.

| Purpose | Archive member (read-only) | Schema used | Transformation in BeyondVIX |
|---|---|---|---|
| Core forecasts, historical | `Archives/Original.zip!Group8_empirical_v6/forecasts.csv` | date, market, model, return_pct, q_pct, es_pct | Validated; FZ0, pinball and hits recomputed (archived score columns ignored) |
| Core forecasts, locked 2026 | `Archives/Original.zip!Group8_empirical_v6/holdout_results/forecasts.csv` | same | same |
| Post-holdout GJR-FHS | `Archives/V28.zip!…/inputs/gjr_fhs_forecasts_corrected.csv` | date, market, return_pct, q_pct, es_pct (+ coefficients, unused) | Period assigned from the date year; model id `GJR-FHS` |
| Archived bootstrap (historical) | `Archives/Original.zip!Group8_empirical_v2/block_bootstrap.csv` | variant, loss, benchmark, block_length, market, mean_delta, ci_*, p_centered, holm_3_markets | Shown verbatim and labelled *archived* |
| Archived bootstrap (2026) | `…/holdout_results/primary_bootstrap.csv` | market, block, delta, lo, hi, p, holm | Shown verbatim and labelled *archived* |
| Coverage parity | `…/comparison.csv` (historical and 2026) | kupiec_p, conditional_coverage_p | Parity only |
| Aggregate parity | `Results/Regenerated/all_model_scores.csv` | period, market, model, n, mean_fz0, mean_pinball, hits, hit_rate | Parity only |
| Package integrity | `MANIFEST.csv` | path, bytes, sha256 | Re-hashed on request |

Units: log-return percentage points. Score direction: lower is better. Model identifiers are preserved
(`VIX-only` denotes own-market 30-day implied volatility for each index).
