"""Information value vs. model risk under the FZ0 score: exact, fully specified computations.

Framework (Holzmann & Eulert 2014 value-of-information principle; FZ0 of Patton, Ziegel & Chen 2019):

  Let I0 subset I1 be nested information sets, a_j* the conditional oracle VaR/ES pair under I_j,
  and a_j-hat a fitted forecast measurable w.r.t. I_j. Define

      G   = E[S(Y, a0*) - S(Y, a1*)] >= 0            (ideal information gain)
      E_j = E[S(Y, a_j-hat) - S(Y, a_j*)] >= 0       (excess forecast risk of the fitted method)

  Adding and subtracting oracle scores gives the accounting identity

      Delta R = E[S(Y, a1-hat) - S(Y, a0-hat)] = -G + E1 - E0,

  so the richer fitted method wins in expectation iff G > E1 - E0.

  An observed mean loss difference estimates Delta R only. Every (G, E1 - E0) on the line
  E1 - E0 = G + Delta R is equally consistent with it: G and E_j are NOT identified from paired
  losses. They can be computed here only because the data-generating process is fully specified.

All functions use zero-mean normal scale mixtures, for which the conditional expected FZ0 score has a
closed form: R(q, e) = A(q) / (-alpha e) + q / e + log(-e) - 1 with A(q) = E[(q - Y)_+].
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass
from typing import Any

import numpy as np
from scipy.integrate import quad
from scipy.optimize import brentq
from scipy.stats import norm

from .metrics import DEFAULT_ALPHA


@dataclass(frozen=True)
class ScaleMixture:
    """Zero-mean normal scale mixture: Y ~ sum_k w_k N(0, sigma_k^2)."""

    weights: tuple[float, ...]
    sigmas: tuple[float, ...]

    def __post_init__(self) -> None:
        w = np.asarray(self.weights, dtype=float)
        s = np.asarray(self.sigmas, dtype=float)
        if w.shape != s.shape or w.ndim != 1 or len(w) == 0:
            raise ValueError("weights and sigmas must be non-empty 1-D sequences of equal length")
        if (w < 0).any() or not np.isclose(w.sum(), 1.0):
            raise ValueError("weights must be non-negative and sum to 1")
        if (s <= 0).any():
            raise ValueError("sigmas must be strictly positive")

    @classmethod
    def normal(cls, sigma: float) -> ScaleMixture:
        return cls((1.0,), (float(sigma),))

    def cdf(self, u: float) -> float:
        return float(sum(w * norm.cdf(u / s) for w, s in zip(self.weights, self.sigmas, strict=True)))

    def partial_expectation(self, q: float) -> float:
        """A(q) = E[(q - Y)_+] = sum_k w_k [q Phi(q/s_k) + s_k phi(q/s_k)]."""
        return float(
            sum(
                w * (q * norm.cdf(q / s) + s * norm.pdf(q / s))
                for w, s in zip(self.weights, self.sigmas, strict=True)
            )
        )

    def oracle(self, alpha: float = DEFAULT_ALPHA) -> tuple[float, float]:
        """Oracle (VaR, ES): F(q*) = alpha and e* = q* - A(q*)/alpha = E[Y | Y <= q*]."""
        smax = max(self.sigmas)
        lo, hi = -40.0 * smax, 0.0
        q = float(brentq(lambda u: self.cdf(u) - alpha, lo, hi, xtol=1e-14, rtol=1e-14))
        e = q - self.partial_expectation(q) / alpha
        return q, e

    def expected_fz0(self, q: float, e: float, alpha: float = DEFAULT_ALPHA) -> float:
        """Conditional expected FZ0 score of the forecast (q, e) under this law."""
        if not (e <= q < 0):
            raise ValueError("forecast must satisfy e <= q < 0")
        return self.partial_expectation(q) / (-alpha * e) + q / e + float(np.log(-e)) - 1.0


class QuadratureLaw:
    """Any continuous law given as a frozen ``scipy.stats`` distribution; A(q) by numerical quadrature.

    Used to check the regret identity beyond normal mixtures (e.g. a standardised Student-t5, as in
    the original theory verification). Slower than :class:`ScaleMixture`; intended for checks.
    """

    def __init__(self, dist: Any) -> None:
        self.dist = dist

    def cdf(self, u: float) -> float:
        return float(self.dist.cdf(u))

    def partial_expectation(self, q: float) -> float:
        val, _ = quad(lambda y: (q - y) * self.dist.pdf(y), -np.inf, q, epsabs=1e-12, epsrel=1e-12, limit=200)
        return float(val)

    def oracle(self, alpha: float = DEFAULT_ALPHA) -> tuple[float, float]:
        q = float(self.dist.ppf(alpha))
        return q, q - self.partial_expectation(q) / alpha

    def expected_fz0(self, q: float, e: float, alpha: float = DEFAULT_ALPHA) -> float:
        if not (e <= q < 0):
            raise ValueError("forecast must satisfy e <= q < 0")
        return self.partial_expectation(q) / (-alpha * e) + q / e + float(np.log(-e)) - 1.0


def regret_identity_terms(
    law: ScaleMixture | QuadratureLaw, q: float, e: float, alpha: float = DEFAULT_ALPHA
) -> dict[str, float]:
    """Exact regret decomposition R(q, -s) - R(q*, -s*) = D(q)/s + [s*/s - 1 + log(s/s*)].

    D(q) = integral_{q*}^{q} [F(u)/alpha - 1] du = (A(q) - A(q*))/alpha - (q - q*) >= 0.
    Both terms are non-negative; they are algebraic, not separately estimable from realised losses.
    """
    qs, es = law.oracle(alpha)
    s, ss = -e, -es
    d = (law.partial_expectation(q) - law.partial_expectation(qs)) / alpha - (q - qs)
    quantile_term = d / s
    scale_term = ss / s - 1.0 + float(np.log(s / ss))
    direct = law.expected_fz0(q, e, alpha) - law.expected_fz0(qs, es, alpha)
    return {
        "quantile_term": quantile_term,
        "scale_term": scale_term,
        "total": quantile_term + scale_term,
        "direct_difference": direct,
    }


@dataclass(frozen=True)
class TwoStateExample:
    """Hypothetical two-state world used by the Information-vs-Model-Risk Lab.

    Y | state k ~ N(0, sigma_k^2), P(state = high) = p_high.
    I0 (coarse): the state is unknown, so the law is the scale mixture.
    I1 (fine):   the state is known, so the law is the state-specific normal.

    Fitted forecasts distort the respective oracle:
      fine fitted   q = k_q1 * q1*(state),  s = k_s1 * s1*(state)
      coarse fitted q = k_q0 * q0*,         s = k_s0 * s0*
    where s = -e is the ES magnitude. k = 1 reproduces the oracle exactly.
    """

    sigma_low: float = 1.0
    sigma_high: float = 2.0
    p_high: float = 0.5
    k_q1: float = 1.0
    k_s1: float = 1.0
    k_q0: float = 1.0
    k_s0: float = 1.0
    alpha: float = DEFAULT_ALPHA

    def validate(self) -> None:
        if not (0 < self.p_high < 1):
            raise ValueError("p_high must lie strictly between 0 and 1")
        if self.sigma_low <= 0 or self.sigma_high <= 0:
            raise ValueError("volatilities must be positive")
        for name in ("k_q1", "k_s1", "k_q0", "k_s0"):
            if getattr(self, name) <= 0:
                raise ValueError(f"{name} must be positive")
        if not (0 < self.alpha < 0.5):
            raise ValueError("alpha must lie in (0, 0.5)")


@dataclass(frozen=True)
class DecompositionResult:
    G: float
    E1: float
    E0: float
    delta_R: float
    rich_wins: bool
    break_even_excess_gap: float
    coarse_oracle: tuple[float, float]
    fine_oracles: tuple[tuple[float, float], tuple[float, float]]
    fine_forecasts: tuple[tuple[float, float], tuple[float, float]]
    coarse_forecast: tuple[float, float]
    identity_residual: float

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


def _distort(q: float, e: float, kq: float, ks: float) -> tuple[float, float]:
    qn, sn = kq * q, ks * (-e)
    en = -sn
    if en > qn:
        raise ValueError(
            "distortion makes ES less severe than VaR (e > q); increase the ES-magnitude factor "
            "or decrease the VaR factor"
        )
    return qn, en


def decompose_two_state(ex: TwoStateExample) -> DecompositionResult:
    """Exact G, E1, E0 and Delta R for the two-state world (no simulation, no estimation)."""
    ex.validate()
    a = ex.alpha
    w = (1.0 - ex.p_high, ex.p_high)
    states = (ScaleMixture.normal(ex.sigma_low), ScaleMixture.normal(ex.sigma_high))
    coarse = ScaleMixture(w, (ex.sigma_low, ex.sigma_high))

    q0s, e0s = coarse.oracle(a)
    fine_or = tuple(st.oracle(a) for st in states)

    # Oracle expected scores; G = E[S(a0*) - S(a1*)], evaluated state by state (tower property).
    s_a0_by_state = [st.expected_fz0(q0s, e0s, a) for st in states]
    s_a1_by_state = [st.expected_fz0(qs, es, a) for st, (qs, es) in zip(states, fine_or, strict=True)]
    G = float(sum(wk * (x - y) for wk, x, y in zip(w, s_a0_by_state, s_a1_by_state, strict=True)))

    fine_fc = tuple(_distort(qs, es, ex.k_q1, ex.k_s1) for qs, es in fine_or)
    coarse_fc = _distort(q0s, e0s, ex.k_q0, ex.k_s0)

    s_hat1 = [st.expected_fz0(qf, ef, a) for st, (qf, ef) in zip(states, fine_fc, strict=True)]
    s_hat0 = [st.expected_fz0(coarse_fc[0], coarse_fc[1], a) for st in states]
    E1 = float(sum(wk * (x - y) for wk, x, y in zip(w, s_hat1, s_a1_by_state, strict=True)))
    E0 = float(sum(wk * (x - y) for wk, x, y in zip(w, s_hat0, s_a0_by_state, strict=True)))
    delta_R = float(sum(wk * (x - y) for wk, x, y in zip(w, s_hat1, s_hat0, strict=True)))
    residual = delta_R - (-G + E1 - E0)
    return DecompositionResult(
        G=G,
        E1=E1,
        E0=E0,
        delta_R=delta_R,
        rich_wins=delta_R < 0,
        break_even_excess_gap=G,
        coarse_oracle=(q0s, e0s),
        fine_oracles=(fine_or[0], fine_or[1]),
        fine_forecasts=(fine_fc[0], fine_fc[1]),
        coarse_forecast=coarse_fc,
        identity_residual=float(residual),
    )


def consistent_set(delta_r_observed: float, g_max: float, points: int = 50) -> dict[str, list[float]]:
    """All (G, E1 - E0) pairs consistent with one observed Delta R: a line, not a point.

    E1 - E0 = G + Delta R for every G >= 0. This is the non-identifiability made visible.
    """
    g = np.linspace(0.0, max(g_max, 1e-9), points)
    return {"G": g.tolist(), "excess_gap": (g + delta_r_observed).tolist()}


def excess_risk_grid(
    sigma: float = 1.0,
    k_values: Sequence[float] = tuple(np.linspace(0.6, 1.8, 61)),
    alpha: float = DEFAULT_ALPHA,
) -> dict[str, list[float]]:
    """Excess risk of scaling both oracle magnitudes by k under N(0, sigma^2) (scale-free in sigma)."""
    law = ScaleMixture.normal(sigma)
    qs, es = law.oracle(alpha)
    base = law.expected_fz0(qs, es, alpha)
    out = [law.expected_fz0(k * qs, k * es, alpha) - base for k in k_values]
    return {"k": [float(k) for k in k_values], "excess_risk": out}
