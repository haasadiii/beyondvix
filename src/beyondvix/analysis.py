"""Analysis services shared by the API and CLI.

Every result carries an ``execution`` label so the UI can distinguish:
  * ``rescoring``          — BeyondVIX recomputes scores from saved forecasts (no refit);
  * ``new_execution``      — new inference run by BeyondVIX (bootstrap, HAC, coverage tests);
  * ``archived``           — values read verbatim from archived group outputs;
  * ``exact_computation``  — closed-form result under a fully specified hypothetical/synthetic DGP;
  * ``illustrative``       — hypothetical inputs chosen by the user.
"""

from __future__ import annotations

import math
from dataclasses import asdict
from functools import lru_cache
from typing import Any, Protocol

import numpy as np
import pandas as pd

from . import inference, metrics, theory, validation
from .data import (
    AlignedSample,
    DataMode,
    MarketInfo,
    ModelInfo,
    PanelValidationError,
    PeriodInfo,
    Provenance,
    align,
)


class AnalysisInputError(ValueError):
    """Invalid analysis request (reported to API clients as 422)."""


class Provider(Protocol):
    mode: DataMode
    panel: pd.DataFrame
    models: tuple[ModelInfo, ...]
    periods: tuple[PeriodInfo, ...]
    markets: tuple[MarketInfo, ...]
    primary_pair: tuple[str, str]
    provenance: Provenance

    def archived_tables(self) -> dict[str, pd.DataFrame]: ...

    def decomposition(self, period: str, market: str, rich: str, base: str) -> dict[str, float]: ...


def _clean(x: Any) -> Any:
    """Make values JSON safe (NaN/inf -> None)."""
    if isinstance(x, float) and not math.isfinite(x):
        return None
    if isinstance(x, np.floating):
        return _clean(float(x))
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, dict):
        return {k: _clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_clean(v) for v in x]
    return x


def meta(p: Provider) -> dict[str, Any]:
    pan = p.panel
    periods = []
    for per in p.periods:
        sub = pan[pan.period == per.id]
        periods.append({**asdict(per), "start": sub.date.min(), "end": sub.date.max(),
                        "n_dates": int(sub.date.nunique())})
    return _clean({
        "mode": p.mode.value,
        "provenance": asdict(p.provenance),
        "markets": [asdict(m) for m in p.markets],
        "models": [asdict(m) for m in p.models],
        "periods": periods,
        "primary_pair": {"rich": p.primary_pair[0], "baseline": p.primary_pair[1]},
        "alpha": metrics.DEFAULT_ALPHA,
        "units": "log-return percentage points (100 x log price ratio); VaR/ES are signed returns",
        "decomposition_identifiable": p.mode == DataMode.SYNTHETIC,
    })


def _aligned(p: Provider, period: str, market: str, models: list[str],
             start: str | None, end: str | None) -> AlignedSample:
    return align(p.panel, period, market, models, start, end)


def series(p: Provider, period: str, market: str, models: list[str],
           start: str | None = None, end: str | None = None) -> dict[str, Any]:
    s = _aligned(p, period, market, models, start, end)
    out = {
        "execution": "rescoring",
        "dates": s.dates,
        "returns": s.returns.tolist(),
        "models": {},
        "dropped_dates": s.dropped,
    }
    for m in models:
        h = metrics.hits(s.returns, s.q[m])
        out["models"][m] = {
            "q": s.q[m].tolist(),
            "e": s.e[m].tolist(),
            "hits": h.tolist(),
        }
    return _clean(out)


def scores(p: Provider, period: str, market: str, models: list[str] | None = None,
           start: str | None = None, end: str | None = None) -> dict[str, Any]:
    models = models or [m.id for m in p.models]
    s = _aligned(p, period, market, models, start, end)
    rows: list[dict[str, Any]] = []
    for m in models:
        summ = metrics.score_summary(s.returns, s.q[m], s.e[m])
        cov = metrics.christoffersen_lr(metrics.hits(s.returns, s.q[m]))
        rows.append({
            "model": m, **summ,
            "kupiec_p": cov.p_uc, "christoffersen_cc_p": cov.p_cc,
            "min_es": float(s.e[m].min()), "mean_var": float(s.q[m].mean()),
            "coverage_warnings": list(cov.warnings),
        })
    rows.sort(key=lambda r: r["mean_fz0"])
    for i, r in enumerate(rows, 1):
        r["rank_fz0"] = i
    return _clean({
        "execution": "rescoring",
        "period": period, "market": market, "n_common_dates": len(s.dates),
        "start": s.dates[0], "end": s.dates[-1],
        "dropped_dates": s.dropped,
        "rows": rows,
        "note": "Ranking by mean FZ0 on the common sample is descriptive; lower is better. "
                "A lower mean score is not evidence of statistical superiority.",
    })


@lru_cache(maxsize=256)
def _bootstrap_cached(key: tuple, d_bytes: bytes, block: int, draws: int, seed: int) -> inference.BootstrapResult:
    d = np.frombuffer(d_bytes, dtype=np.float64)
    return inference.block_bootstrap_mean(d, block=block, draws=draws, seed=seed)


def _bootstrap(d: np.ndarray, block: int, draws: int, seed: int) -> inference.BootstrapResult:
    arr = np.ascontiguousarray(d, dtype=np.float64)
    return _bootstrap_cached((len(arr),), arr.tobytes(), block, draws, seed)


def compare(p: Provider, period: str, market: str, model_a: str, model_b: str,
            start: str | None = None, end: str | None = None, block: int = 10,
            draws: int = 3999, hac_lags: int = 10, seed: int = 20261215) -> dict[str, Any]:
    """Paired comparison d_t = S(a) - S(b); negative mean favours model A."""
    if model_a == model_b:
        raise AnalysisInputError("Choose two different models.")
    s = _aligned(p, period, market, [model_a, model_b], start, end)
    sa = metrics.fz0(s.returns, s.q[model_a], s.e[model_a])
    sb = metrics.fz0(s.returns, s.q[model_b], s.e[model_b])
    d = sa - sb
    if len(d) < 3:
        raise AnalysisInputError("At least 3 common dates are needed for a paired comparison.")
    if block > len(d):
        raise AnalysisInputError(f"Block length {block} exceeds the sample size ({len(d)}).")
    pa = metrics.pinball(s.returns, s.q[model_a])
    pb = metrics.pinball(s.returns, s.q[model_b])
    hac = inference.hac_mean_test(d, hac_lags)
    bs = _bootstrap(d, block, draws, seed)
    y, qa, ea, qb, eb = s.returns, s.q[model_a], s.e[model_a], s.q[model_b], s.e[model_b]
    alt = []
    for shape in (0.5, 1.0, 1.5):
        da = validation.fz_family(y, qa, ea, shape) - validation.fz_family(y, qb, eb, shape)
        t = inference.hac_mean_test(da, hac_lags)
        alt.append({"shape": shape, "mean_diff": t.mean, "hac_se": t.se, "p_two_sided": t.p_two_sided})
    local = []
    for name, (q0, e0, q1, e1) in ((model_a, (qa, ea, qb, eb)), (model_b, (qb, eb, qa, ea))):
        dr = validation.directional_score_test(y, q0, e0, q1, e1, hac_lags).to_dict()
        fx = [dict(weight=w, **validation.fixed_weight_test(y, q0, e0, q1, e1, w, hac_lags).to_dict())
              for w in (0.25, 0.5, 0.75)]
        local.append({"endpoint": name, "towards": model_b if name == model_a else model_a,
                      "directional": dr, "fixed_weights": fx})
    return _clean({
        "execution": "new_execution",
        "period": period, "market": market, "model_a": model_a, "model_b": model_b,
        "n": len(d), "start": s.dates[0], "end": s.dates[-1],
        "mean_diff_fz0": float(d.mean()),
        "mean_diff_pinball": float((pa - pb).mean()),
        "hac": asdict(hac),
        "bootstrap": bs.to_dict(),
        "alternative_scores": alt,
        "combination_tests": local,
        "dates": s.dates,
        "cumulative_diff": np.cumsum(d).tolist(),
        "daily_diff": d.tolist(),
        "sign_convention": f"d = FZ0({model_a}) − FZ0({model_b}); a negative mean favors {model_a}.",
        "caveats": [
            "Resampling fixed realized losses does not capture parameter-estimation error.",
            "A single pairwise p-value is unadjusted; Table 2 gives Holm-adjusted results across markets.",
            "Holm control is meaningful for a pre-specified pair; pairs or date windows chosen interactively are "
            "exploratory and not covered by any family-wise correction.",
            "Failing to reject is not evidence of equal predictive ability.",
            "Alternative FZ scores (G₂(e) = (−e)^(−p)) are all strictly consistent; rankings can differ between them, "
            "and score levels are not comparable across them.",
            "Directional and fixed-weight tests are one-sided local diagnostics of whether moving one forecast "
            "toward the other lowers FZ0; they are not the formal encompassing test.",
        ],
    })


def contrast_grid(p: Provider, model_a: str, model_b: str, block: int = 10, draws: int = 3999,
                  hac_lags: int = 10, seed: int = 20261215) -> dict[str, Any]:
    """All period x market paired contrasts; Holm within each period across markets (3-test family)."""
    rows: list[dict[str, Any]] = []
    markets = [m.id for m in p.markets]
    for per in p.periods:
        fam: list[dict[str, Any]] = []
        for mk in markets:
            try:
                c = compare(p, per.id, mk, model_a, model_b, block=block, draws=draws,
                            hac_lags=hac_lags, seed=seed)
            except (AnalysisInputError, PanelValidationError) as exc:
                fam.append({"period": per.id, "market": mk, "error": str(exc)})
                continue
            fam.append({
                "period": per.id, "period_status": per.status.value, "market": mk, "n": c["n"],
                "mean_diff": c["mean_diff_fz0"], "ci_lower": c["bootstrap"]["ci_lower"],
                "ci_upper": c["bootstrap"]["ci_upper"], "p_boot": c["bootstrap"]["p_centered"],
                "p_hac": c["hac"]["p_two_sided"],
            })
        valid = [r for r in fam if "error" not in r]
        if valid:
            hb = inference.holm([r["p_boot"] for r in valid])
            hh = inference.holm([r["p_hac"] if r["p_hac"] is not None else np.nan for r in valid])
            for r, a, b in zip(valid, hb, hh, strict=True):
                r["holm_boot"] = float(a)
                r["holm_hac"] = float(b)
        rows.extend(fam)
    out: dict[str, Any] = {
        "execution": "new_execution",
        "model_a": model_a, "model_b": model_b, "block": block, "draws": draws, "hac_lags": hac_lags,
        "family": ("Holm adjustment across the markets within each period (one family per period; the bootstrap "
                   "and HAC p-values are adjusted separately). It controls the family-wise error rate only for a "
                   "pre-specified pair."),
        "rows": rows,
    }
    archived = archived_primary_contrasts(p) if (model_a, model_b) == tuple(p.primary_pair) else None
    if archived is not None:
        out["archived"] = archived
    return _clean(out)


def archived_primary_contrasts(p: Provider) -> list[dict[str, Any]] | None:
    """Archived group bootstrap results for the primary pair (research mode only), shown verbatim."""
    tables = p.archived_tables()
    if not tables:
        return None
    out: list[dict[str, Any]] = []
    h = tables.get("historical_block_bootstrap")
    if h is not None:
        sel = h[(h.variant == "raw_spreads") & (h.loss == "fz0") & (h.benchmark == "VIX-only") & (h.block_length == 10)]
        for r in sel.itertuples():
            out.append({"period": "2019-2025", "market": r.market, "mean_diff": r.mean_delta,
                        "ci_lower": r.ci_lower, "ci_upper": r.ci_upper, "p": r.p_centered,
                        "holm": r.holm_3_markets, "source": "archived historical block bootstrap (block 10)"})
    ho = tables.get("holdout_primary_bootstrap")
    if ho is not None:
        for r in ho[ho.block == 10].itertuples():
            out.append({"period": "2026", "market": r.market, "mean_diff": r.delta, "ci_lower": r.lo,
                        "ci_upper": r.hi, "p": r.p, "holm": r.holm,
                        "source": "archived locked-holdout primary bootstrap (block 10)"})
    return out


def backtest(p: Provider, period: str, market: str, model: str, start: str | None = None,
             end: str | None = None, window: int = 60) -> dict[str, Any]:
    s = _aligned(p, period, market, [model], start, end)
    y, q, e = s.returns, s.q[model], s.e[model]
    h = metrics.hits(y, q)
    cov = metrics.christoffersen_lr(h)
    roll = pd.Series(h).rolling(window, min_periods=window).mean()
    hit_idx = np.flatnonzero(h)
    severity = (y[hit_idx] / e[hit_idx]) if len(hit_idx) else np.array([])
    p_adj = metrics.prob_no_adjacent_hits(len(h), int(h.sum())) if 0 < h.sum() <= len(h) else None
    warnings = list(cov.warnings)
    calib = [w.to_dict() for w in validation.conditional_calibration(y, q, e, lags=10)] if len(h) >= 30 else []
    exact = validation.exact_coverage(y, q).to_dict()
    if calib and h.sum() < 10:
        warnings.append(f"Only {int(h.sum())} breaches: too few for the asymptotic DQ and DES Wald tests "
                        "to be reliable.")
    if len(h) < 250:
        warnings.append(f"Short sample (n = {len(h)}): {0.05 * len(h):.1f} breaches expected, so the tests "
                        "have little power.")
    return _clean({
        "execution": "new_execution",
        "period": period, "market": market, "model": model,
        "coverage": cov.to_dict(),
        "conditional_calibration": calib,
        "exact_coverage": exact,
        "dates": s.dates,
        "returns": y.tolist(), "q": q.tolist(), "e": e.tolist(), "hits": h.tolist(),
        "rolling_hit_rate": roll.tolist(), "window": window,
        "hit_dates": [s.dates[i] for i in hit_idx],
        "es_severity_ratio_mean": float(severity.mean()) if len(severity) else None,
        "es_shortfall_mean": float((y[hit_idx] - e[hit_idx]).mean()) if len(hit_idx) else None,
        "prob_no_adjacent_iid": p_adj,
        "warnings": warnings,
        "notes": [
            "The Kupiec and Christoffersen tests use VaR breaches only; they do not test ES.",
            "ES severity ratio = mean(return / ES) on breach days: about 1 if ES is unbiased for the tail mean "
            "(descriptive, not a test).",
            "P(no adjacent breaches) assumes the observed breaches are placed at random (IID): illustrative only.",
            "DQ and DES: Patton–Ziegel–Chen (2019) conditional calibration regressions on [1, lagged residual, "
            "forecast], Bartlett HAC with 10 lags, Wald χ²(3). DES is the only test here that involves ES.",
            "The exact binomial test and Clopper–Pearson interval assume independent breaches (breach: y ≤ q).",
        ],
    })


def lab_example(ex: theory.TwoStateExample) -> dict[str, Any]:
    r = theory.decompose_two_state(ex)
    grid = theory.excess_risk_grid(alpha=ex.alpha)
    return _clean({
        "execution": "exact_computation",
        "inputs": asdict(ex),
        "result": r.to_dict(),
        "excess_risk_curve": grid,
        "interpretation": (
            "The better-informed model wins in expectation if and only if G > E₁ − E₀. Every term here is "
            "computed from a fully specified hypothetical two-regime example; none is an empirical estimate."
        ),
    })


def lab_identification(p: Provider, period: str, market: str, block: int = 10,
                       draws: int = 3999) -> dict[str, Any]:
    rich, base = p.primary_pair
    c = compare(p, period, market, rich, base, block=block, draws=draws)
    dR = c["mean_diff_fz0"]
    bs = c["bootstrap"]
    g_max = 0.3
    out: dict[str, Any] = {
        "execution": "new_execution",
        "period": period, "market": market, "rich": rich, "baseline": base,
        "observed_delta_R": dR,
        "ci": [bs["ci_lower"], bs["ci_upper"]],
        "line": theory.consistent_set(dR, g_max),
        "line_lo": theory.consistent_set(bs["ci_lower"], g_max),
        "line_hi": theory.consistent_set(bs["ci_upper"], g_max),
        "identifiable": p.mode == DataMode.SYNTHETIC,
    }
    if p.mode == DataMode.SYNTHETIC:
        out["truth"] = p.decomposition(period, market, rich, base)
        out["truth_execution"] = "exact_computation"
        out["truth_note"] = ("The star is a sample estimate under the known synthetic data-generating process: "
                             "conditional expected scores given I₁, averaged over the realized dates (so E₀ can be "
                             "slightly negative in a sample). This cannot be computed from real data.")
    else:
        out["truth"] = None
        out["truth_note"] = ("Not identifiable: an observed mean loss difference pins down only ΔR. Any "
                             "(G, E₁ − E₀) on the line is equally consistent with the data.")
    return _clean(out)


def export_frame(p: Provider, period: str, market: str, models: list[str],
                 start: str | None = None, end: str | None = None) -> pd.DataFrame:
    s = _aligned(p, period, market, models, start, end)
    df = pd.DataFrame({"date": s.dates, "return_pct": s.returns})
    for m in models:
        df[f"{m}|q_pct"] = s.q[m]
        df[f"{m}|es_pct"] = s.e[m]
        df[f"{m}|hit"] = metrics.hits(s.returns, s.q[m])
        df[f"{m}|fz0"] = metrics.fz0(s.returns, s.q[m], s.e[m])
        df[f"{m}|pinball"] = metrics.pinball(s.returns, s.q[m])
    return df
