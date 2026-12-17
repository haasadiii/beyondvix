"""Advanced forecast validation: conditional calibration, exact coverage and alternative FZ scores.

Each function reproduces a procedure used in the original research and is verified against the
archived outputs of that research (``tests/test_research_reproduction.py``, local only):

  * DQ / DES conditional calibration tests (Patton, Ziegel & Chen 2019, eqs. 39-40): OLS of the
    calibration residual on [1, its own lag, the forecast], Bartlett HAC covariance (no
    finite-sample factor), Wald chi^2(3) test that all coefficients are zero.
  * Exact binomial coverage test with Clopper-Pearson interval (hit defined as y <= q, as archived).
  * The FZ family with G1 = 0 and G2(e) = (-e)^(-p): p = 1 is FZ0; levels are not comparable across p,
    so only rankings / paired differences within one shape are meaningful.

All results are *new executions* on saved forecasts (no re-estimation of the forecasting models).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.stats import binomtest, chi2

from .metrics import DEFAULT_ALPHA, fz0


def _hac_ols(yv: NDArray[np.float64], X: NDArray[np.float64], lags: int) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    """OLS coefficients and Bartlett-HAC sandwich covariance (no small-sample factor, as statsmodels HAC)."""
    _, _k = X.shape
    xtx_inv = np.linalg.inv(X.T @ X)
    beta = xtx_inv @ X.T @ yv
    u = X * (yv - X @ beta)[:, None]
    S = u.T @ u
    for j in range(1, lags + 1):
        g = u[j:].T @ u[:-j]
        S += (1.0 - j / (lags + 1.0)) * (g + g.T)
    cov = xtx_inv @ S @ xtx_inv
    return beta, cov


@dataclass(frozen=True)
class WaldResult:
    test: str
    statistic: float
    df: int
    p_value: float
    n: int
    lags: int

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def conditional_calibration(
    y: ArrayLike, q: ArrayLike, e: ArrayLike, alpha: float = DEFAULT_ALPHA, lags: int = 10
) -> list[WaldResult]:
    """DQ (VaR) and DES (ES) conditional calibration Wald tests on date-ordered forecasts.

    DQ residual:  1{y < q} - alpha,                   regressors [1, lagged residual, q_t]
    DES residual: 1{y < q} * y / (alpha * e) - 1,       regressors [1, lagged residual, e_t]
    Under correct conditional calibration all three coefficients are zero (chi^2 with 3 df).
    With few breaches (e.g. a 229-day holdout) these asymptotic tests are unreliable.
    """
    yv, qv, ev = (np.asarray(a, dtype=float) for a in (y, q, e))
    hit = (yv < qv).astype(float)
    out = []
    for name, res, x in (("DQ", hit - alpha, qv), ("DES", hit * yv / (alpha * ev) - 1.0, ev)):
        X = np.column_stack([np.ones(len(res) - 1), res[:-1], x[1:]])
        beta, cov = _hac_ols(res[1:], X, lags)
        w = float(beta @ np.linalg.solve(cov, beta))
        out.append(WaldResult(name, w, 3, float(chi2.sf(w, 3)), len(res) - 1, lags))
    return out


@dataclass(frozen=True)
class ExactCoverage:
    n: int
    breaches: int
    rate: float
    exact_binomial_p: float
    ci_lower: float
    ci_upper: float

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def exact_coverage(y: ArrayLike, q: ArrayLike, alpha: float = DEFAULT_ALPHA) -> ExactCoverage:
    """Two-sided exact binomial test of the breach rate and Clopper-Pearson 95% interval.

    Assumes independent breaches (a sensitivity check, not a dependence-robust test). Breach = y <= q,
    the convention of the archived computation (equivalent to y < q for continuous returns).
    """
    yv, qv = np.asarray(y, dtype=float), np.asarray(q, dtype=float)
    k, n = int((yv <= qv).sum()), len(yv)
    bt = binomtest(k, n, alpha)
    ci = bt.proportion_ci()
    return ExactCoverage(n, k, k / n, float(bt.pvalue), float(ci.low), float(ci.high))


def fz_family(y: ArrayLike, q: ArrayLike, e: ArrayLike, shape: float, alpha: float = DEFAULT_ALPHA) -> NDArray[np.float64]:
    """Strictly consistent VaR/ES loss with G1 = 0 and G2(e) = (-e)^(-p); p = 1 gives FZ0."""
    yv, qv, ev = (np.asarray(a, dtype=float) for a in (y, q, e))
    if shape == 1.0:
        return np.asarray(fz0(yv, qv, ev, alpha), dtype=float)
    if shape <= 0:
        raise ValueError("shape must be positive")
    return np.asarray(
        (-ev) ** (-shape) * (ev - qv + np.maximum(qv - yv, 0.0) / alpha) + (-ev) ** (1.0 - shape) / (1.0 - shape),
        dtype=float,
    )


# ----------------------------------------------------------------------------- encompassing-type diagnostics
def fz0_gradient(y: ArrayLike, q: ArrayLike, e: ArrayLike, alpha: float = DEFAULT_ALPHA) -> NDArray[np.float64]:
    """Pathwise gradient of FZ0 with respect to (q, e): columns dS/dq and dS/de (hit: y <= q)."""
    yv, qv, ev = (np.asarray(a, dtype=float) for a in (y, q, e))
    h = (yv <= qv).astype(float)
    b = np.maximum(qv - yv, 0.0) / alpha - qv + ev
    return np.column_stack([(h - alpha) / (-alpha * ev), b / ev**2])


@dataclass(frozen=True)
class OneSidedResult:
    mean: float
    se: float
    z: float
    p_one_sided: float
    lags: int
    n: int

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _one_sided(x: NDArray[np.float64], lags: int) -> OneSidedResult:
    from scipy.stats import norm

    from .inference import bartlett_lrv

    v = bartlett_lrv(x, lags)
    se = float(np.sqrt(v / len(x))) if v > 0 else float("nan")
    m = float(x.mean())
    z = m / se if se > 0 else float("nan")
    return OneSidedResult(m, se, z, float(norm.cdf(z)) if se > 0 else float("nan"), lags, len(x))


def directional_score_test(
    y: ArrayLike, q: ArrayLike, e: ArrayLike, q_rival: ArrayLike, e_rival: ArrayLike,
    lags: int = 10, alpha: float = DEFAULT_ALPHA,
) -> OneSidedResult:
    """One-sided test that moving an endpoint forecast towards a rival does not lower expected FZ0.

    psi_t = grad S(y_t; q_t, e_t) . (rival_t - endpoint_t);  H0: E[psi] >= 0 (the endpoint is locally
    not improved by the rival direction); small p rejects in favour of a beneficial move. Bartlett HAC
    standard error, normal reference, p = Phi(z). A local (derivative) test at the convex boundary,
    not the full encompassing test.
    """
    g = fz0_gradient(y, q, e, alpha)
    dq = np.asarray(q_rival, float) - np.asarray(q, float)
    de = np.asarray(e_rival, float) - np.asarray(e, float)
    d = np.column_stack([dq, de])
    return _one_sided(np.sum(g * d, axis=1), lags)


def fixed_weight_test(
    y: ArrayLike, q: ArrayLike, e: ArrayLike, q_rival: ArrayLike, e_rival: ArrayLike, weight: float,
    lags: int = 10, alpha: float = DEFAULT_ALPHA,
) -> OneSidedResult:
    """One-sided HAC test that a fixed convex blend (weight towards the rival) does not beat the endpoint.

    d_t = FZ0(blend_t) - FZ0(endpoint_t); small p = Phi(mean/se) favours the blend. Weights are fixed in
    advance (e.g. 0.25 / 0.5 / 0.75), never tuned on outcomes.
    """
    if not (0 < weight < 1):
        raise ValueError("weight must lie in (0, 1)")
    yv, qv, ev = (np.asarray(a, dtype=float) for a in (y, q, e))
    qw = qv + weight * (np.asarray(q_rival, float) - qv)
    ew = ev + weight * (np.asarray(e_rival, float) - ev)
    x = np.asarray(fz0(yv, qw, ew, alpha), float) - np.asarray(fz0(yv, qv, ev, alpha), float)
    return _one_sided(x, lags)
