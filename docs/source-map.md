# Source map (sanitized)

This public file describes *what the research adapter reads and how*. It contains no data or results, and
no archive file or member names: inputs are addressed by logical name, and a local, git-ignored layout file
(`BEYONDVIX_RESEARCH_LAYOUT`, template `research_layout.example.json`) maps each name to the private archive.
A detailed private provenance manifest (member hashes, sizes and the execution log) is kept outside the
repository.

| Purpose | Logical input (local layout name) | Schema used | Transformation in BeyondVIX |
|---|---|---|---|
| Core forecasts, historical | `core_forecasts_historical` | date, market, model, return_pct, q_pct, es_pct | Validated; FZ0, pinball and hits recomputed (archived score columns ignored) |
| Core forecasts, locked 2026 | `core_forecasts_holdout` | same | same |
| Post-holdout GJR-FHS | `fhs_forecasts` | date, market, return_pct, q_pct, es_pct (+ coefficients, unused) | Period assigned from the date year; model id `GJR-FHS` |
| Archived bootstrap (historical) | `archived_historical_block_bootstrap` | variant, loss, benchmark, block_length, market, mean_delta, ci_*, p_centered, holm_3_markets | Shown verbatim and labelled *archived* |
| Archived bootstrap (2026) | `archived_holdout_primary_bootstrap` | market, block, delta, lo, hi, p, holm | Shown verbatim and labelled *archived* |
| Coverage parity | `archived_historical_comparison`, `archived_holdout_comparison` | kupiec_p, conditional_coverage_p | Parity only |
| Aggregate parity (optional) | `regenerated_scores` | period, market, model, n, mean_fz0, mean_pinball, hits, hit_rate | Parity only |
| Package integrity | `manifest` | path, bytes, sha256 | Re-hashed on request |
| Reproduction tests | `parity_*` (see `research_layout.example.json`) | archived original outputs | Compared with BeyondVIX computations at machine precision |

Units: log-return percentage points. Score direction: lower is better. Model identifiers are preserved
(`VIX-only` denotes own-market 30-day implied volatility for each index).
