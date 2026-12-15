"""Inference on paired loss differences.

These are *new executions* by BeyondVIX, implemented from published procedures. They are not the
archived group computations, and in research mode they are labelled ``new_execution``:

  * Bartlett / Newey-West (1987) HAC t-test of a mean loss difference (Diebold-Mariano style).
  * Circular moving-block bootstrap (Kunsch 1989; Politis & Romano 1992) of the mean.
  * Holm (1979) step-down adjustment within an explicitly declared family.

Bootstrapping fixed realised losses does not re-create parameter estimation, and fixed block
lengths / lag choices are sensitivity conventions, not asymptotic validity proofs.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass

import numpy as np
from numpy.typing import ArrayLike, NDArray
from scipy.stats import norm


def bartlett_lrv(x: ArrayLike, lags: int) -> float:
    """Bartlett-kernel long-run variance of a series (centred at its mean)."""
    v = np.asarray(x, dtype=float)
    v = v - v.mean()
    n = len(v)
    if n < 2:
        raise ValueError("need at least two observations")
    lrv = float(v @ v) / n
    for j in range(1, min(lags, n - 1) + 1):
        w = 1.0 - j / (lags + 1.0)
        lrv += 2.0 * w * float(v[j:] @ v[:-j]) / n
    return lrv


@dataclass(frozen=True)
class HacResult:
    mean: float
    se: float
    t_stat: float
    p_two_sided: float
    lags: int
    n: int


def hac_mean_test(d: ArrayLike, lags: int = 10) -> HacResult:
    """Two-sided normal-reference HAC test of H0: E[d] = 0."""
    v = np.asarray(d, dtype=float)
    n = len(v)
    lrv = bartlett_lrv(v, lags)
    se = float(np.sqrt(max(lrv, 0.0) / n))
    m = float(v.mean())
    t = m / se if se > 0 else float("nan")
    p = float(2 * norm.sf(abs(t))) if se > 0 else float("nan")
    return HacResult(mean=m, se=se, t_stat=t, p_two_sided=p, lags=lags, n=n)


def circular_block_indices(n: int, block: int, draws: int, rng: np.random.Generator) -> NDArray[np.int_]:
    """Index matrix (draws x n) for the circular moving-block bootstrap."""
    if block < 1 or block > n:
        raise ValueError("block length must be in [1, n]")
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n, size=(draws, n_blocks))
    offsets = np.arange(block)
    idx = (starts[:, :, None] + offsets[None, None, :]) % n
    return idx.reshape(draws, n_blocks * block)[:, :n]


@dataclass(frozen=True)
class BootstrapResult:
    mean: float
    ci_lower: float
    ci_upper: float
    p_centered: float
    block: int
    draws: int
    seed: int
    n: int

    def to_dict(self) -> dict[str, float | int]:
        return asdict(self)


def block_bootstrap_mean(
    d: ArrayLike,
    block: int = 10,
    draws: int = 3999,
    seed: int = 20261215,
    level: float = 0.95,
) -> BootstrapResult:
    """Percentile CI and centred two-sided p-value for the mean of ``d``.

    p = (1 + #{|m*_b - m| >= |m|}) / (B + 1): resampled means are re-centred at the sample mean to
    impose the null. Percentile CIs and centred p-values need not imply identical decisions.
    """
    v = np.asarray(d, dtype=float)
    n = len(v)
    rng = np.random.default_rng(seed)
    idx = circular_block_indices(n, block, draws, rng)
    means = v[idx].mean(axis=1)
    m = float(v.mean())
    a = (1 - level) / 2
    lo, hi = np.quantile(means, [a, 1 - a])
    exceed = int(np.sum(np.abs(means - m) >= abs(m)))
    p = (1 + exceed) / (draws + 1)
    return BootstrapResult(
        mean=m, ci_lower=float(lo), ci_upper=float(hi), p_centered=float(p),
        block=block, draws=draws, seed=seed, n=n,
    )


def holm(pvalues: ArrayLike) -> NDArray[np.float64]:
    """Holm (1979) adjusted p-values. Missing (NaN) p-values enter as 1 (conservative)."""
    p = np.asarray(pvalues, dtype=float).copy()
    p[~np.isfinite(p)] = 1.0
    k = len(p)
    if k == 0:
        return p
    order = np.argsort(p, kind="stable")
    adj_sorted = np.minimum(1.0, (k - np.arange(k)) * p[order])
    adj_sorted = np.maximum.accumulate(adj_sorted)
    out = np.empty(k)
    out[order] = adj_sorted
    return out
