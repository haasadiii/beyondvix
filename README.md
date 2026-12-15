# BeyondVIX · Model Risk Intelligence Lab

**Is richer information worth its model risk?** BeyondVIX is a local web app and Python package for
evaluating one-day 5% Value-at-Risk (VaR) and Expected Shortfall (ES) forecasts. Its central demonstration
makes one result tangible: a forecaster with strictly more information has a better *ideal* forecast, but
its *fitted* forecast can still lose, and observed losses alone cannot tell you why.

```
ΔR  =  −G  +  E₁  −  E₀
```

- ΔR: expected FZ0 loss difference, rich method minus baseline (negative favours the rich method).
- G ≥ 0: ideal information gain between the two oracle forecasts.
- E₀, E₁ ≥ 0: excess forecast risk of each fitted method relative to its own oracle.

The data identify ΔR only. BeyondVIX shows the whole line of (G, E₁ − E₀) values consistent with one
observed loss difference. In a synthetic world with a known data-generating process, it also shows where
the truth lies on that line.

> Research and educational software. Not a validated production, trading or regulatory risk engine,
> and not investment advice.

![Information–Model Risk Lab](docs/screenshots/lab.png)

## Features

| Feature | What it does | Status |
|---|---|---|
| **Risk Dashboard** | VaR/ES against realised returns, breach markers, date-range filter, aligned-sample score table (FZ0, pinball, hits, Kupiec, Christoffersen), CSV export | Working |
| **Model Comparison** | Paired FZ0 differences A − B; Bartlett HAC t-test; circular block bootstrap (CI and centred p); contrast grid across period × market with Holm per period; archived results side by side in research mode | Working |
| **Information–Model Risk Lab** | Exact two-state world with live sliders (G, E₁, E₀, ΔR waterfall); identification diagram; historical-vs-holdout contrasts | Working |
| **Backtesting** | Kupiec UC, Christoffersen independence/CC, rolling hit rate, breach severity vs ES, sparse-hit and short-sample warnings | Working |
| **Research Documentation** | Methods, execution labels, model cards, provenance, run metadata download, archive manifest verification (research mode) | Working |
| Prospective forecast ledger | Append-only, timestamped forecast log | Deferred |

Screenshots in `docs/screenshots/` are real headless-Chrome renders of the synthetic demo.

## Quickstart (synthetic demo, no private data, no API key)

```sh
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
python -m pip install -e ".[dev]"
beyondvix serve            # http://127.0.0.1:8000
```

Other commands:

```sh
beyondvix scores --period SYN-historical --market SYN-A   # score table in the terminal
beyondvix lab --k-q1 1.5 --k-s1 1.5                        # exact two-state decomposition
pytest -q                                                  # tests (research tests auto-skip)
```

There is no build step and no Node dependency. The frontend is plain HTML/CSS/JavaScript, and Plotly.js is
served locally from the installed `plotly` Python package. The app makes no outbound requests.

## Data modes

| Mode | Source | What is shown | Labels |
|---|---|---|---|
| `synthetic` (default) | Simulated in memory, fixed seed, fictional calendar (years 2101+) | Six models, including two oracles that exist only because the DGP is known | "Synthetic demo mode" banner on every page |
| `research` | A locally held research archive (`BEYONDVIX_RESEARCH_ZIP` or `BEYONDVIX_RESEARCH_DIR`) | Archived forecasts *replayed and rescored*, with no refit | "Local research mode, do not redistribute" banner |

Research mode fails with a clear error if no source is configured. It never falls back to synthetic data.
No research data, forecasts or results are included in this repository.

```sh
BEYONDVIX_RESEARCH_ZIP=/path/to/archive.zip beyondvix serve --mode research   # PowerShell: $env:BEYONDVIX_RESEARCH_ZIP="..."
beyondvix parity --out .local/parity       # rescoring parity vs archived tables (output stays local)
```

## Scientific method

**Conventions.** Returns are daily log returns in percentage points. VaR q and ES e are signed lower-tail
forecasts with e ≤ q < 0, and α = 0.05. A breach is y < q (strict). Lower scores are better.

- FZ0 (Patton, Ziegel & Chen 2019): `(q − y)₊/(−αe) + q/e + log(−e) − 1`. Levels shift by log c under
  rescaling, so only signed paired differences are reported.
- Pinball loss: `(α − 1{y < q})(y − q)`.
- Inference on d_t = S(A) − S(B): Bartlett/Newey–West HAC t-test; circular moving-block bootstrap
  (Künsch 1989; Politis & Romano 1992) with 3,999 draws, block 10 and a fixed seed; Holm (1979) across
  markets within each period.
- Coverage: Kupiec (1995) unconditional coverage; Christoffersen (1998) independence and conditional coverage.

**Theory.** With nested information sets I₀ ⊆ I₁, the oracle a₁* weakly dominates a₀* under a strictly
consistent score (Holzmann & Eulert 2014). Adding and subtracting oracle scores gives ΔR = −G + E₁ − E₀.
For FZ0 there is an exact regret identity: R(q,−s) − R(q*,−s*) = D(q)/s + [s*/s − 1 + log(s/s*)], where
D(q) = ∫_{q*}^{q}[F(u)/α − 1]du ≥ 0. `beyondvix.theory` evaluates these terms in closed form for normal
scale mixtures. Tests check them against numerical quadrature.

**Synthetic world.** r_t = √h_t · exp(s_t/2) · z_t with GARCH(1,1) h_t, a latent i.i.d. volatility shock
s_t, and an observable noisy signal x_t = s_t + ν_t. I₀ (past returns) and I₁ (plus the signal) have
closed-form conditional laws, so oracle forecasts and exact conditional expected scores exist. In the
holdout the signal degrades while the fitted signal model keeps its frozen coefficients. This is a
stylised analogue of an information advantage that fails to transfer. It is not calibrated to any market.

## Execution labels

Every API response and UI panel states what kind of number it shows:
`rescoring` (scores recomputed from saved forecasts), `new_execution` (inference run by BeyondVIX),
`archived` (read verbatim from archived research outputs, research mode only) and `exact_computation`
(closed form under a fully specified hypothetical process, or conditional expected scores under the known
synthetic DGP averaged over the realised dates).

## Architecture

```
            ┌───────────────────────── beyondvix (Python package) ─────────────────────────┐
 browser ──▶│ static/ (HTML+JS+Plotly) ──▶ api.py (FastAPI, validated queries)            │
            │                                  │                                           │
            │                             analysis.py ──▶ metrics.py  inference.py  theory.py│
            │                                  │                                           │
            │                    providers/synthetic.py      providers/research.py         │
            │                    (seeded ground-truth world)  (read-only local archive)    │
            └──────────────────────────────────────────────────────────────────────────────┘
```

There is one process, no database, no authentication and no live data. The server binds to 127.0.0.1 and
rejects requests with a foreign Host header (protection against DNS rebinding of local research data). The data contract
(`data.py`) validates every panel: no duplicate keys, finite values, e ≤ q < 0, ISO dates, and aligned
returns that agree across models.

## Testing and reproducibility

- `pytest -q` runs 78 synthetic/unit/API tests (CI on Python 3.11–3.13, plus a wheel-install job). Coverage includes FZ0 and
  pinball definitions, the domain, strict hits, scale invariance, oracle optimality, Kupiec/Christoffersen
  edge cases (zero hits, no adjacent hits), Holm, bootstrap determinism, quadrature checks of the expected
  score and regret identity, duplicate dates, alignment, date filters, no-look-ahead of the EWMA baseline,
  input validation (calendar dates, duplicate models, foreign Host headers), research-mode failure without
  a source, per-date non-negativity of the synthetic G and E₁ terms, and the export's data-mode column.
- Research parity (`-m research`, local only) compares independent rescoring with archived tables.
  Aggregate scores, coverage p-values and primary mean differences must match within 1e-9 (1e-6 for
  p-values). Bootstrap intervals are compared as Monte Carlo quantities, reported but not asserted.
- Lint `ruff check src tests`; types `mypy src`.

## Limitations

- Bootstrapping fixed realised losses does not recreate parameter estimation. HAC lags and block lengths
  are sensitivity conventions, not validity proofs. Non-rejection is not evidence of equal predictive
  ability, and lower mean FZ0 is not evidence of superiority.
- No misspecification-robust HAC boundary (encompassing) test is provided.
- Coverage tests concern VaR hits only. The ES severity ratio is descriptive.
- A retrospective holdout is not a prospective track record.
- Docker image and R integration are not provided.

## Credit, contribution and rights

The underlying study, *Beyond the VIX*, is academic group work by Group 8 (Financial Engineering, University
of Luxembourg). This application is a **subsequent independent software development** by the repository
owner: the scoring, inference, theory and synthetic-world code were written independently from published
formulas. The group's data, code, results and manuscript are not included.

**Licence.** The original software code in this repository is released under the [MIT License](LICENSE).
The licence excludes third-party materials, market data and research archives; see [`NOTICE.md`](NOTICE.md).

Suggested CV line (truthful as of this version): *Built BeyondVIX, a Python/FastAPI tail-risk model
validation lab (FZ0/pinball scoring, HAC and block-bootstrap inference, Kupiec/Christoffersen backtests)
with an exact information-vs-model-risk simulator; verified machine-precision rescoring parity against an
academic group study's archived results.*

## Demo

See [`docs/PROFESSOR_DEMO.md`](docs/PROFESSOR_DEMO.md) for a five-minute walkthrough and
[`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) for release gates.

## References

Christoffersen (1998) IER 39(4) · Diebold & Mariano (1995) JBES 13(3) · Fissler & Ziegel (2016) AoS 44(4) ·
Holm (1979) SJS 6(2) · Holzmann & Eulert (2014) AOAS 8(1) · Künsch (1989) AoS 17(3) · Kupiec (1995) JDerivatives 3(2) ·
Newey & West (1987) Econometrica 55(3) · Patton, Ziegel & Chen (2019) J. Econometrics 211(2) ·
Politis & Romano (1992) · RiskMetrics Technical Document (1996).
