"""Scoring functions and coverage tests for one-period VaR/ES forecasts.

Conventions (used everywhere in BeyondVIX):
  * ``y`` is the realised return in log-return percentage points (100 * log(P_t / P_{t-1})).
  * ``q`` is the lower-tail VaR forecast and ``e`` the ES forecast, both *signed returns*,
    so a valid forecast satisfies ``e <= q < 0`` (ES at or below VaR, both losses).
  * ``alpha`` is the tail probability (default 0.05).
  * A VaR *hit* (breach) is ``y < q`` (strict inequality).
  * Lower scores are better.

Formulas are implemented from the published definitions:
  * FZ0 score: Patton, Ziegel & Chen (2019), J. Econometrics 211(2).
  * Quantile (pinball) loss: Koenker & Bassett (1978).
  * Unconditional coverage LR test: Kupiec (1995).
  * Independence / conditional coverage LR tests: Christoffersen (1998).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.special import xlogy
from scipy.stats import chi2

DEFAULT_ALPHA = 0.05

FloatArray = NDArray[np.float64]


class ForecastDomainError(ValueError):
    """Raised when a forecast violates the VaR/ES domain ``e <= q < 0``."""


def _as_float(x: ArrayLike) -> FloatArray:
    return np.asarray(x, dtype=np.float64)


def validate_domain(q: ArrayLike, e: ArrayLike) -> None:
    """Check finiteness and the FZ0 domain ``e <= q < 0``.

    FZ0 requires a strictly negative ES (log(-e)). A non-negative VaR is outside the lower-tail
    loss domain used by the study. We raise instead of silently clipping.
    """
    q_, e_ = _as_float(q), _as_float(e)
    if q_.shape != e_.shape:
        raise ForecastDomainError("q and e must have the same shape")
    if not (np.isfinite(q_).all() and np.isfinite(e_).all()):
        raise ForecastDomainError("forecasts contain non-finite values")
    if (q_ >= 0).any():
        raise ForecastDomainError("VaR forecast must be strictly negative (q < 0)")
    if (e_ > q_).any():
        raise ForecastDomainError("ES forecast must not exceed VaR (e <= q)")


def hits(y: ArrayLike, q: ArrayLike) -> NDArray[np.int_]:
    """VaR hit indicator 1{y < q} (strict)."""
    return (_as_float(y) < _as_float(q)).astype(int)


def fz0(y: ArrayLike, q: ArrayLike, e: ArrayLike, alpha: float = DEFAULT_ALPHA) -> FloatArray:
    """FZ0 joint VaR/ES score: (q - y)_+ / (-alpha e) + q / e + log(-e) - 1.

    Score units are not monetary. Rescaling all of y, q, e by c > 0 shifts the score by log(c);
    paired differences between two forecasts are scale invariant.
    """
    y_, q_, e_ = _as_float(y), _as_float(q), _as_float(e)
    validate_domain(q_, e_)
    return np.maximum(q_ - y_, 0.0) / (-alpha * e_) + q_ / e_ + np.log(-e_) - 1.0


def pinball(y: ArrayLike, q: ArrayLike, alpha: float = DEFAULT_ALPHA) -> FloatArray:
    """Quantile (pinball) loss (alpha - 1{y < q}) (y - q). Always >= 0."""
    y_, q_ = _as_float(y), _as_float(q)
    return (alpha - (y_ < q_).astype(float)) * (y_ - q_)


# ---------------------------------------------------------------------------
# Coverage tests
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CoverageResult:
    n: int
    hits: int
    hit_rate: float
    expected_hits: float
    lr_uc: float
    p_uc: float
    lr_ind: float | None
    p_ind: float | None
    lr_cc: float | None
    p_cc: float | None
    n00: int
    n01: int
    n10: int
    n11: int
    warnings: tuple[str, ...]

    def to_dict(self) -> dict[str, object]:
        d = asdict(self)
        d["warnings"] = list(self.warnings)
        return d


def _bernoulli_loglik(k: float, n: float, p: float) -> float:
    """log L = k log p + (n-k) log(1-p), with the convention 0 log 0 = 0."""
    return float(xlogy(k, p) + xlogy(n - k, 1.0 - p))


def kupiec_lr(hit_seq: ArrayLike, alpha: float = DEFAULT_ALPHA) -> tuple[float, float]:
    """Kupiec (1995) unconditional coverage LR statistic and chi2(1) p-value."""
    h = np.asarray(hit_seq, dtype=int)
    n, k = len(h), int(h.sum())
    if n == 0:
        raise ValueError("empty hit sequence")
    pi_hat = k / n
    lr = -2.0 * (_bernoulli_loglik(k, n, alpha) - _bernoulli_loglik(k, n, pi_hat))
    lr = max(lr, 0.0)
    return lr, float(chi2.sf(lr, 1))


def transition_counts(hit_seq: ArrayLike) -> tuple[int, int, int, int]:
    h = np.asarray(hit_seq, dtype=int)
    prev, nxt = h[:-1], h[1:]
    n00 = int(np.sum((prev == 0) & (nxt == 0)))
    n01 = int(np.sum((prev == 0) & (nxt == 1)))
    n10 = int(np.sum((prev == 1) & (nxt == 0)))
    n11 = int(np.sum((prev == 1) & (nxt == 1)))
    return n00, n01, n10, n11


def christoffersen_lr(hit_seq: ArrayLike, alpha: float = DEFAULT_ALPHA) -> CoverageResult:
    """Kupiec unconditional coverage plus Christoffersen (1998) independence and conditional coverage.

    LR_ind compares a first-order Markov chain with an i.i.d. Bernoulli on the n-1 transitions;
    LR_cc = LR_uc + LR_ind with 2 degrees of freedom. This is the common approximation: LR_uc uses all n
    observations while LR_ind uses n-1 transitions (Christoffersen's exact version uses n-1 for both).
    Sparse hits make these asymptotic tests fragile; warnings are returned, not hidden.
    """
    h = np.asarray(hit_seq, dtype=int)
    n, k = len(h), int(h.sum())
    lr_uc, p_uc = kupiec_lr(h, alpha)
    n00, n01, n10, n11 = transition_counts(h)
    warnings: list[str] = []
    if k == 0:
        warnings.append("No VaR breaches: the independence test is undefined.")
    if k < 5:
        warnings.append(f"Only {k} breaches: the asymptotic chi-square approximations are unreliable.")
    if k > 0 and (n10 + n11) == 0:
        warnings.append("The only breach(es) fall on the last observation: there is no transition out of a breach, so "
                        "the independence test is undefined.")
    if n11 == 0 and k > 0:
        warnings.append("No adjacent breaches (n₁₁ = 0): the independence statistic rests on sparse transitions.")
    lr_ind: float | None = None
    p_ind: float | None = None
    lr_cc: float | None = None
    p_cc: float | None = None
    if k > 0 and (n00 + n01) > 0 and (n10 + n11) > 0:
        pi01 = n01 / (n00 + n01)
        pi11 = n11 / (n10 + n11)
        pi = (n01 + n11) / (n00 + n01 + n10 + n11)
        ll_markov = _bernoulli_loglik(n01, n00 + n01, pi01) + _bernoulli_loglik(n11, n10 + n11, pi11)
        ll_iid = _bernoulli_loglik(n01 + n11, n00 + n01 + n10 + n11, pi)
        lr_ind = max(-2.0 * (ll_iid - ll_markov), 0.0)
        p_ind = float(chi2.sf(lr_ind, 1))
        lr_cc = lr_uc + lr_ind
        p_cc = float(chi2.sf(lr_cc, 2))
    return CoverageResult(
        n=n,
        hits=k,
        hit_rate=k / n,
        expected_hits=alpha * n,
        lr_uc=lr_uc,
        p_uc=p_uc,
        lr_ind=lr_ind,
        p_ind=p_ind,
        lr_cc=lr_cc,
        p_cc=p_cc,
        n00=n00,
        n01=n01,
        n10=n10,
        n11=n11,
        warnings=tuple(warnings),
    )


def prob_no_adjacent_hits(n: int, k: int) -> float:
    """P(no two hits adjacent | k hits in n slots), uniformly random placement (IID exchangeability).

    Equals C(n-k+1, k) / C(n, k). Illustrative only: not a test of serial dependence.
    """
    from math import comb

    if k < 0 or k > n:
        raise ValueError("need 0 <= k <= n")
    return comb(n - k + 1, k) / comb(n, k)


def score_summary(y: ArrayLike, q: ArrayLike, e: ArrayLike, alpha: float = DEFAULT_ALPHA) -> dict[str, float]:
    """Mean FZ0, mean pinball and hit statistics on one aligned sample."""
    s = fz0(y, q, e, alpha)
    p = pinball(y, q, alpha)
    h = hits(y, q)
    return {
        "n": int(len(s)),
        "mean_fz0": float(s.mean()),
        "mean_pinball": float(p.mean()),
        "hits": int(h.sum()),
        "hit_rate": float(h.mean()),
    }
