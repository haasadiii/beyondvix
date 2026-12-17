# BeyondVIX · Model Risk Intelligence Lab

**Does information gain outweigh model risk?** BeyondVIX is a web app and Python package for evaluating
one-day 5% Value-at-Risk (VaR) and Expected Shortfall (ES) forecasts. Its central demonstration makes one
result tangible: a forecaster with strictly more information has an *oracle* forecast at least as good, but
its *fitted* forecast can still lose, and observed losses alone cannot tell you why.

```
ΔR  =  −G  +  E₁  −  E₀
```

- ΔR: expected FZ0 loss difference, better-informed model (I₁) minus baseline (I₀); negative favors the
  better-informed model.
- G ≥ 0: information gain, the difference between the two oracle forecasts' expected scores.
- E₀, E₁ ≥ 0: model risk, the excess expected loss of each fitted model over its own oracle.

Observed losses estimate ΔR only. BeyondVIX shows the whole line of (G, E₁ − E₀) values consistent with one
observed loss difference. In a synthetic world with a known data-generating process, it also shows where
the known-process value lies on that line.

> Research and educational software. Not a validated production, trading or regulatory risk engine,
> and not investment advice.

**[Open the online demo](https://haasadiii.github.io/beyondvix/)**. It runs in the browser on synthetic data, with nothing to
install. Default views are precomputed, and every other result is computed live by the same Python code, in WebAssembly.

![Overview: the research question and the risk balance](docs/screenshots/overview.png)

## Features

| Feature | What it does | Status |
|---|---|---|
| **Risk forecasts** | VaR/ES against realized returns, breach markers, date-range filter, aligned-sample score table (FZ0, pinball, hits, Kupiec, Christoffersen), CSV export | Working |
| **Model comparison** | Paired FZ0 differences A − B; Bartlett HAC t-test; circular block bootstrap (CI and centered p); contrast grid across period × market with Holm per period; score robustness across the FZ family G₂(e) = (−e)^−p; one-sided directional and fixed-weight combination diagnostics; archived results side by side in research mode | Working |
| **Decomposition lab** | Exact two-regime example with live sliders, drawn as a "risk balance" of −G, +E₁ and −E₀; identification diagram; historical-vs-holdout contrasts | Working |
| **Backtesting** | Kupiec UC, Christoffersen independence/CC, exact binomial coverage with Clopper–Pearson interval, DQ/DES conditional calibration (Patton–Ziegel–Chen), rolling hit rate, breach severity vs ES, sparse-hit and short-sample warnings | Working |
| **Methods** | Methods, execution labels, model cards, provenance, run metadata download, archive manifest verification (research mode) | Working |
| **Research evidence** (research mode) | Explorer over a local evidence catalog: every research component with its method, original sources, coverage status, scientific flags (exploratory, post-holdout, failed inference, superseded), archived output previews and reproduction verdicts from local re-execution runs | Working |
| Prospective forecast ledger | Append-only, timestamped forecast log | Deferred |

Screenshots in `docs/screenshots/` are headless-Chromium renders of the synthetic demo (desktop, 1440 px).

Every analytical page states its result first (generated from the numbers on screen, with unadjusted and
Holm-adjusted results kept apart), next to the question it answers and the limits that matter. Detailed
diagnostics sit behind expandable sections, and each page ends with a link to the next step.

| Overview | Risk forecasts | Model comparison |
|---|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Risk forecasts](docs/screenshots/dashboard.png) | ![Model comparison](docs/screenshots/comparison.png) |
| **Decomposition lab** | **Backtesting** | **Methods** |
| ![Decomposition lab](docs/screenshots/lab.png) | ![Backtesting](docs/screenshots/backtest.png) | ![Methods](docs/screenshots/docs.png) |

Design and editorial decisions are documented in [`docs/DESIGN_SYSTEM.md`](docs/DESIGN_SYSTEM.md),
[`docs/FINANCIAL_TERMINOLOGY.md`](docs/FINANCIAL_TERMINOLOGY.md), [`docs/EDITORIAL_REVIEW.md`](docs/EDITORIAL_REVIEW.md)
and [`docs/FINAL_QA.md`](docs/FINAL_QA.md).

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
| `research` | A locally held research archive (`BEYONDVIX_RESEARCH_ZIP` or `BEYONDVIX_RESEARCH_DIR`) plus a local layout file (`BEYONDVIX_RESEARCH_LAYOUT`) | Archived forecasts *replayed and rescored*, with no refit | "Local research mode, do not redistribute" banner |

Research mode fails with a clear error if no source or layout is configured. It never falls back to synthetic
data. No research data, forecasts, results, or archive file and member names are included in this repository:
the app addresses its inputs by logical name (`core_forecasts_historical`, `fhs_forecasts`, …), and a local,
git-ignored `research_layout.json` maps each name to the private archive. Copy
[`research_layout.example.json`](research_layout.example.json) and fill in your own paths. By default the
file is looked up next to the research root (its parent folder), or wherever `BEYONDVIX_RESEARCH_LAYOUT` points.

```sh
BEYONDVIX_RESEARCH_ZIP=/path/to/archive.zip beyondvix serve --mode research   # PowerShell: $env:BEYONDVIX_RESEARCH_ZIP="..."
beyondvix parity --out .local/parity       # rescoring parity vs archived tables (output stays local)
```

The **Research evidence** tab additionally reads two local inputs that live outside this repository:
`BEYONDVIX_EVIDENCE_CATALOG` (a JSON catalog of research components and their archived outputs) and
`BEYONDVIX_RESEARCH_RUNS` (a directory of re-execution runs, each with a `run.json` comparing newly executed
original research code against the archive). Reproduction verdicts are derived from `run.json` at request time:
*exact* (relative difference ≤ 1e-9), *numerical drift* (rows, keys and labels match; values differ, e.g. a
different optimiser path on another platform) or *incomplete*. Expensive estimation never runs inside the web
server, and only catalog-declared files can be read.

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
stylized analogue of an information advantage that fails to transfer. It is not calibrated to any market.

## Research integration and reproducibility (local)

The original research (Python and R) was not rewritten into simplified simulations. A separate **local research
engine**, deliberately kept outside this repository, re-executes the original scripts unmodified on copies of
the read-only archive (sequentially, memory-checked, resumable). It pins the original environments: Python 3.13
with the archive's pinned numpy/pandas/scipy/statsmodels, and R with the original packages (esback 0.3.1, esreg
0.6.3, esencmp, esregression at the pinned commits). It compares every output table with the archived original
output. The Research evidence tab reads the resulting catalog and run records. Status at release:

| | Count | Meaning |
|---|---:|---|
| Research components catalogued | **94** | every model, estimator, test, experiment, sensitivity, derivation and data audit in the original research |
| · integrated in BeyondVIX | 15 | re-implemented here and verified against the archived original output |
| · executable (original code) | 69 | original code runs unmodified in the local engine; output compared with the archive |
| · archived only | 3 | archived output shown verbatim; not re-executed (reason recorded) |
| · superseded | 2 | replaced in the original research itself; kept visible, flagged |
| · intentionally excluded | 5 | tooling or invalid inference; reason recorded |
| Engine re-executions | **49 of 49** | every engine task has a completed run (exit code 0), none incomplete or not run |
| · exact | 22 | every value within relative 1e-9 of the archive |
| · numerical drift | 27 | same rows, keys and labels; values differ slightly (below) |

**Numerical differences.** The drift runs come from optimisers and linear algebra taking slightly different
paths on this Windows/AVX2 host than on the Linux hosts that produced the archive. The originals are not
re-estimated differently. Typical sizes: re-estimated core and FHS forecasts agree to about 2e-4 (relative);
primary p-values of the re-estimated core models agree to within 0.002; R ESR and encompassing p-values to within
1e-3 (bootstrap, B = 999) and 1e-4 (analytic); one R diagnostic (covariance condition numbers) differs by up to
11%. Sensitivity analyses that re-estimate regularised or rolling models can move individual p-values further.
The Evidence tab lists the measured maxima for every run. Each drift run carries a reviewed note, plus an automatic check of every p-value column for changed
decisions at the 5% level. Across all runs, exactly **one** raw-p decision changed: a regularisation sensitivity
comparing two near-identical fits. Its Holm-adjusted conclusion is unchanged, and the case is shown openly in
the app rather than hidden. Failed or invalid inference in the original research (for example HAC calls that
fail identically in the archive) is reproduced as failed and labelled, never used as evidence.

**What is shown, and how it is labelled.**

| Kind | Where | Label |
|---|---|---|
| Archived results | verbatim tables from the original research outputs | `archived` |
| Reproduced results | outputs of the original code re-executed by the local engine, with verdict and differences | `reproduced · new execution` |
| Recomputed results | scores and tests recomputed by BeyondVIX from saved forecasts | `rescoring` / `new_execution` |
| Synthetic demonstrations | simulated world with a known data-generating process (default mode) | `synthetic` banner, `exact_computation` |
| Exploratory / post-holdout / failed / superseded | flagged per component in the Evidence tab | scientific flags |

## Execution labels

Every API response and UI panel states what kind of number it shows:
`rescoring` (scores recomputed from saved forecasts), `new_execution` (inference run by BeyondVIX),
`archived` (read verbatim from archived research outputs, research mode only) and `exact_computation`
(closed form under a fully specified hypothetical process, or conditional expected scores under the known
synthetic data-generating process averaged over the realized dates).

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

- Test suite: **112 tests** pass locally with the research archive configured. CI runs without it, so there
  100 pass and the 12 research-parity tests are skipped.
- `pytest -q` runs the synthetic/unit/API tests (CI on Python 3.11–3.13, plus a wheel-install job). Coverage includes FZ0 and
  pinball definitions, the domain, strict hits, scale invariance, oracle optimality, Kupiec/Christoffersen
  edge cases (zero hits, no adjacent hits), Holm, bootstrap determinism, quadrature checks of the expected
  score and regret identity, duplicate dates, alignment, date filters, no-look-ahead of the EWMA baseline,
  input validation (calendar dates, duplicate models, foreign Host headers), research-mode failure without
  a source, per-date non-negativity of the synthetic G and E₁ terms, and the export's data-mode column.
- Research parity (`-m research`, local only) compares independent rescoring with archived tables, and checks the
  re-implemented methods (synchronous multi-market bootstrap, FHS bootstrap, HAC, DQ/DES, exact coverage, FZ family,
  directional and fixed-weight tests, regret identity) against archived research outputs, mostly to ≤ 1e-13.
  Aggregate scores, coverage p-values and primary mean differences must match within 1e-9 (1e-6 for
  p-values). Bootstrap intervals are compared as Monte Carlo quantities, reported but not asserted.
- Lint `ruff check src tests`; types `mypy src`.

## Limitations

- Resampling fixed realized losses does not capture parameter-estimation error. HAC lags and block lengths
  are sensitivity conventions, not validity proofs. Non-rejection is not evidence of equal predictive
  ability, and lower mean FZ0 is not evidence of superiority.
- The app itself provides no misspecification-robust (encompassing) test. The original R encompassing and ESR
  tests run only in the local research engine, and the app shows their archived and reproduced outputs.
- Coverage tests concern VaR hits only. The ES severity ratio is descriptive.
- A retrospective holdout is not a prospective track record.
- No Docker image. R runs only in the local research engine (not part of this repository); the app needs no R.
- Reproductions on another platform can drift numerically (see above); verdicts and differences are reported,
  not hidden.

## Credit, contribution and rights

The underlying study, *Beyond the VIX*, is academic group work by Group 8 (Financial Engineering, University
of Luxembourg). This application is a **subsequent, independent, AI-assisted software project** by
**Hamid Asadi** (MSc Digital Transformation & FinTech, University of Luxembourg): the scoring, inference, theory
and synthetic-world code were written independently from published formulas. The group's data, code, results
and manuscript are not included. The project is not affiliated with or endorsed by the University of Luxembourg.

**Typeface.** Instrument Sans and the Noto Sans / Noto Sans Math symbol subsets are self-hosted under the SIL Open
Font License 1.1; see [`src/beyondvix/static/fonts/README.md`](src/beyondvix/static/fonts/README.md).

**Licence.** The original software code in this repository is released under the [MIT License](LICENSE).
The licence excludes third-party materials, market data and research archives; see [`NOTICE.md`](NOTICE.md).

Suggested CV line (truthful as of this version): *Built BeyondVIX, a Python/FastAPI tail-risk model
validation lab (FZ0/pinball scoring, HAC and block-bootstrap inference, Kupiec/Christoffersen backtests)
with an exact information-vs-model-risk simulator; verified machine-precision rescoring parity against an
academic group study's archived results.*

## Demo

The [online demo](https://haasadiii.github.io/beyondvix/) is the synthetic mode of this app as a static site, built by
[`demo/build.py`](demo/build.py) and deployed by [`.github/workflows/pages.yml`](.github/workflows/pages.yml).
It serves the unmodified interface and answers its API requests in the browser:

- Default views (every period and market at default settings) are precomputed at build time by sending each request
  through the real FastAPI app.
- Every other request (date ranges, other model pairs, block length, bootstrap draws, rolling window, lab sliders,
  CSV export) runs the same FastAPI app on [Pyodide](https://pyodide.org) (CPython compiled to WebAssembly) in a Web
  Worker, with the wheel built from this checkout. The first visit downloads about 38 MB (uncompressed), which the browser usually caches for later visits.
- Browser and native results agree to floating-point rounding (relative differences below 1e-12, bootstrap included).
- Research mode is not available online. The demo has no research data.

See [`docs/PROFESSOR_DEMO.md`](docs/PROFESSOR_DEMO.md) for a five-minute walkthrough and
[`docs/RELEASE_CHECKLIST.md`](docs/RELEASE_CHECKLIST.md) for release gates.

## References

Christoffersen (1998) IER 39(4) · Diebold & Mariano (1995) JBES 13(3) · Engle & Manganelli (2004) JBES 22(4) · Fissler & Ziegel (2016) AoS 44(4) ·
Holm (1979) SJS 6(2) · Holzmann & Eulert (2014) AOAS 8(1) · Künsch (1989) AoS 17(3) · Kupiec (1995) JDerivatives 3(2) ·
Newey & West (1987) Econometrica 55(3) · Patton, Ziegel & Chen (2019) J. Econometrics 211(2) ·
Politis & Romano (1992) · RiskMetrics Technical Document (1996).
