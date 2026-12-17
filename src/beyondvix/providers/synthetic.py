"""SyntheticProvider: a deterministic, redistribution-safe "ground-truth world".

Data-generating process (per synthetic market, seeded):

    r_t = sqrt(h_t) * exp(s_t / 2) * z_t,        z_t ~ N(0, 1) i.i.d.
    h_t = omega + a * r_{t-1}^2 + b * h_{t-1}    (GARCH(1,1) on observed returns)
    s_t ~ N(-tau^2 / 2, tau^2) i.i.d.            (latent volatility shock, E[exp(s_t)] = 1)
    x_t = s_t + nu_t,  nu_t ~ N(0, psi^2)         (observable signal, published before the target close)

Information sets: I0 = past returns (so h_t is known); I1 = I0 plus the signal x_t.
Because the law of r_t given I0, I1 and the full state is known in closed form (normal scale
mixtures), oracle forecasts and *exact* conditional expected scores are available. This is what makes
the information gain G and the excess risks E0, E1 computable here and NOT in empirical data.

In the holdout segment the signal becomes noisier (psi increases) while the fitted signal model keeps
its frozen training coefficients: a stylised analogue of an information advantage that fails to
transfer. Nothing here is calibrated to, or evidence about, any real market.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import norm

from ..data import (
    DataMode,
    MarketInfo,
    ModelInfo,
    ModelRole,
    PeriodInfo,
    PeriodStatus,
    Provenance,
    validate_panel,
)
from ..metrics import DEFAULT_ALPHA
from ..theory import ScaleMixture

SEED = 20261215
N_TRAIN, N_HIST, N_HOLD = 750, 1760, 229
EWMA_LAMBDA = 0.94
HS_WINDOW = 250
GH_NODES = 48
# Deliberately fictional calendar so simulated dates can never be mistaken for real market history.
SYNTHETIC_CALENDAR_START = "2101-01-03"

PERIOD_HIST = "SYN-historical"
PERIOD_HOLD = "SYN-holdout"

M_BASE = "Baseline EWMA"
M_SIGNAL = "Signal-augmented"
M_BLEND = "50/50 blend"
M_HS = "Historical simulation"
M_OR0 = "Oracle (coarse info)"
M_OR1 = "Oracle (fine info)"


@dataclass(frozen=True)
class MarketSpec:
    id: str
    label: str
    omega: float
    a: float
    b: float
    tau: float
    psi_hist: float
    psi_hold: float


MARKETS: tuple[MarketSpec, ...] = (
    MarketSpec("SYN-A", "Synthetic A: moderate vol, informative signal", 0.02, 0.08, 0.90, 0.55, 0.25, 0.80),
    MarketSpec("SYN-B", "Synthetic B: high vol, strong signal decay", 0.04, 0.10, 0.88, 0.65, 0.20, 0.80),
    MarketSpec("SYN-C", "Synthetic C: low vol, weak signal", 0.01, 0.06, 0.92, 0.35, 0.45, 0.60),
)

MODELS: tuple[ModelInfo, ...] = (
    ModelInfo(M_BASE, M_BASE, ModelRole.FITTED, "I0",
              "Normal VaR and ES from a RiskMetrics EWMA variance (λ = 0.94). Uses past returns only."),
    ModelInfo(M_SIGNAL, M_SIGNAL, ModelRole.FITTED, "I1",
              "EWMA variance scaled by exp(a + b × signal), with a and b estimated by OLS of log(r² / EWMA) on the "
              "signal over the training window and then frozen. The log-chi-square mean is corrected but the "
              "Jensen term is not, so the model is deliberately misspecified."),
    ModelInfo(M_BLEND, M_BLEND, ModelRole.FITTED, "I1",
              "Equal-weight average of the Baseline EWMA and Signal-augmented VaR and ES (keeps ES ≤ VaR)."),
    ModelInfo(M_HS, M_HS, ModelRole.FITTED, "I0",
              f"Empirical {HS_WINDOW}-day quantile and tail mean of past returns."),
    ModelInfo(M_OR0, M_OR0, ModelRole.ORACLE, "I0",
              "True conditional VaR and ES given past returns only. "
              "Available only because the data-generating process is known."),
    ModelInfo(M_OR1, M_OR1, ModelRole.ORACLE, "I1",
              "True conditional VaR and ES given past returns and the signal. "
              "Available only because the data-generating process is known."),
)

PERIODS: tuple[PeriodInfo, ...] = (
    PeriodInfo(PERIOD_HIST, "Synthetic evaluation (historical-style)", PeriodStatus.SYNTHETIC,
               f"{N_HIST} simulated sessions after a {N_TRAIN}-session training window."),
    PeriodInfo(PERIOD_HOLD, "Synthetic holdout (signal degraded)", PeriodStatus.SYNTHETIC,
               f"{N_HOLD} simulated sessions; the signal becomes noisier, fitted coefficients stay frozen."),
)


def _lognormal_scale_mixture(var_log: float, mean_log: float = 0.0) -> ScaleMixture:
    """Law of exp(u/2) * Z with u ~ N(mean_log, var_log), Z ~ N(0,1), via Gauss-Hermite nodes."""
    if var_log <= 0:
        return ScaleMixture.normal(float(np.exp(mean_log / 2)))
    nodes, weights = np.polynomial.hermite_e.hermegauss(GH_NODES)
    w = weights / weights.sum()
    u = mean_log + np.sqrt(var_log) * nodes
    return ScaleMixture(tuple(w.tolist()), tuple(np.exp(u / 2).tolist()))


def _normal_var_es(sigma: np.ndarray, alpha: float) -> tuple[np.ndarray, np.ndarray]:
    za = norm.ppf(alpha)
    return sigma * za, -sigma * norm.pdf(za) / alpha


def normal_expected_fz0(sigma: np.ndarray, q: np.ndarray, e: np.ndarray, alpha: float) -> np.ndarray:
    """Exact E[FZ0] of forecast (q, e) when Y ~ N(0, sigma^2), vectorised."""
    A = q * norm.cdf(q / sigma) + sigma * norm.pdf(q / sigma)
    return A / (-alpha * e) + q / e + np.log(-e) - 1.0


def mixture_expected_fz0(scale: np.ndarray, unit: ScaleMixture, q: np.ndarray, e: np.ndarray,
                         alpha: float) -> np.ndarray:
    """Exact E[FZ0] when Y = scale_t * W with W a zero-mean normal scale mixture (vectorised over t)."""
    w = np.asarray(unit.weights)[None, :]
    sig = scale[:, None] * np.asarray(unit.sigmas)[None, :]
    qq = q[:, None]
    A = np.sum(w * (qq * norm.cdf(qq / sig) + sig * norm.pdf(qq / sig)), axis=1)
    return A / (-alpha * e) + q / e + np.log(-e) - 1.0


@dataclass
class SyntheticWorld:
    panel: pd.DataFrame
    truth: pd.DataFrame  # period, market, date, sigma_true (std of r_t given full state)
    signal_coef: dict[str, tuple[float, float]]


def _simulate_market(
    spec: MarketSpec, rng: np.random.Generator, alpha: float
) -> tuple[pd.DataFrame, pd.DataFrame, tuple[float, float]]:
    n = N_TRAIN + N_HIST + N_HOLD
    tau2 = spec.tau ** 2
    psi = np.where(np.arange(n) < N_TRAIN + N_HIST, spec.psi_hist, spec.psi_hold)
    z = rng.standard_normal(n)
    s = rng.normal(-tau2 / 2, spec.tau, n)
    nu = rng.standard_normal(n) * psi
    x = s + nu
    h = np.empty(n)
    r = np.empty(n)
    h[0] = spec.omega / (1 - spec.a - spec.b)
    for t in range(n):
        if t > 0:
            h[t] = spec.omega + spec.a * r[t - 1] ** 2 + spec.b * h[t - 1]
        r[t] = np.sqrt(h[t]) * np.exp(s[t] / 2) * z[t]
    sigma_true = np.sqrt(h * np.exp(s))

    # --- Oracles -----------------------------------------------------------------------------
    unit0 = _lognormal_scale_mixture(tau2, -tau2 / 2)
    q0u, e0u = unit0.oracle(alpha)
    q_or0, e_or0 = np.sqrt(h) * q0u, np.sqrt(h) * e0u
    q_or1 = np.empty(n)
    e_or1 = np.empty(n)
    scale1 = np.empty(n)  # Y | I1 = scale1 * W1, W1 ~ unit1 mixture for that segment's psi
    for psi_val in np.unique(psi):
        mask = psi == psi_val
        v_post = 1.0 / (1.0 / tau2 + 1.0 / psi_val ** 2)
        unit1 = _lognormal_scale_mixture(v_post)
        q1u, e1u = unit1.oracle(alpha)
        mu_post = v_post * ((-tau2 / 2) / tau2 + x[mask] / psi_val ** 2)
        scale = np.sqrt(h[mask]) * np.exp(mu_post / 2)
        q_or1[mask], e_or1[mask] = scale * q1u, scale * e1u
        scale1[mask] = scale

    # --- Fitted models (measurable w.r.t. their information sets) ---------------------------
    ewma = np.empty(n)
    ewma[0] = np.var(r[:50])
    for t in range(1, n):
        ewma[t] = EWMA_LAMBDA * ewma[t - 1] + (1 - EWMA_LAMBDA) * r[t - 1] ** 2
    q_base, e_base = _normal_var_es(np.sqrt(ewma), alpha)

    train = slice(50, N_TRAIN)
    yreg = np.log(r[train] ** 2 / ewma[train])
    X = np.column_stack([np.ones(len(yreg)), x[train]])
    coef, *_ = np.linalg.lstsq(X, yreg, rcond=None)
    a_hat, b_hat = float(coef[0]), float(coef[1])
    # E[log chi2_1] = -(gamma + log 2): re-centre the log-variance regression to a variance scale.
    log_chi2_mean = -(np.euler_gamma + np.log(2.0))
    var_sig = ewma * np.exp(a_hat - log_chi2_mean + b_hat * x)
    q_sig, e_sig = _normal_var_es(np.sqrt(var_sig), alpha)

    q_bl, e_bl = 0.5 * (q_base + q_sig), 0.5 * (e_base + e_sig)

    q_hs = np.full(n, np.nan)
    e_hs = np.full(n, np.nan)
    for t in range(HS_WINDOW, n):
        w = r[t - HS_WINDOW:t]
        qq = np.quantile(w, alpha)
        tail = w[w <= qq]
        q_hs[t], e_hs[t] = qq, tail.mean()
    q_hs = np.minimum(q_hs, -1e-6)
    e_hs = np.minimum(e_hs, q_hs)

    dates = pd.bdate_range(SYNTHETIC_CALENDAR_START, periods=n).strftime("%Y-%m-%d")
    eval_idx = np.arange(N_TRAIN, n)
    period = np.where(eval_idx < N_TRAIN + N_HIST, PERIOD_HIST, PERIOD_HOLD)
    rows = []
    for model, q, e in (
        (M_BASE, q_base, e_base), (M_SIGNAL, q_sig, e_sig), (M_BLEND, q_bl, e_bl),
        (M_HS, q_hs, e_hs), (M_OR0, q_or0, e_or0), (M_OR1, q_or1, e_or1),
    ):
        rows.append(pd.DataFrame({
            "period": period, "market": spec.id, "model": model, "date": dates[eval_idx],
            "return_pct": r[eval_idx], "q_pct": q[eval_idx], "es_pct": e[eval_idx],
        }))
    truth = pd.DataFrame({"period": period, "market": spec.id, "date": dates[eval_idx],
                          "sigma_true": sigma_true[eval_idx], "scale_i1": scale1[eval_idx],
                          "psi": psi[eval_idx], "tau": spec.tau})
    return pd.concat(rows, ignore_index=True), truth, (a_hat, b_hat)


def build_world(seed: int = SEED, alpha: float = DEFAULT_ALPHA) -> SyntheticWorld:
    rng = np.random.default_rng(seed)
    panels, truths, coefs = [], [], {}
    for spec in MARKETS:
        p, t, c = _simulate_market(spec, rng, alpha)
        panels.append(p)
        truths.append(t)
        coefs[spec.id] = c
    panel = validate_panel(pd.concat(panels, ignore_index=True))
    truth = pd.concat(truths, ignore_index=True)
    return SyntheticWorld(panel=panel, truth=truth, signal_coef=coefs)


class SyntheticProvider:
    mode = DataMode.SYNTHETIC
    primary_pair = (M_SIGNAL, M_BASE)  # (rich, baseline)
    oracle_pair = (M_OR1, M_OR0)

    def __init__(self, seed: int = SEED) -> None:
        self.seed = seed
        self.world = build_world(seed)
        self.panel = self.world.panel
        self.models = MODELS
        self.periods = PERIODS
        self.markets = tuple(MarketInfo(m.id, m.label, "Simulated; not a real index.") for m in MARKETS)
        self.provenance = Provenance(
            mode=DataMode.SYNTHETIC,
            source="beyondvix.providers.synthetic (generated in memory)",
            description="Deterministic simulated returns and forecasts. Not empirical evidence about any market.",
            last_observed_date=str(self.panel.date.max()),
            record_count=len(self.panel),
            details={"seed": seed, "train": N_TRAIN, "historical": N_HIST, "holdout": N_HOLD},
        )

    def archived_tables(self) -> dict[str, pd.DataFrame]:
        return {}

    def decomposition(self, period: str, market: str, rich: str = M_SIGNAL, base: str = M_BASE,
                      alpha: float = DEFAULT_ALPHA) -> dict[str, float]:
        """G, E1, E0 for a rich/baseline pair on one synthetic sample, under the known DGP.

        Every expected score is evaluated under the exact conditional law given I1 (the posterior
        scale mixture given past returns and the signal). All forecasts involved are I1-measurable, so
        by the tower property these per-date terms average to the population quantities G, E1, E0 and
        Delta R, and the identity holds exactly date by date. G_t and E1_t are non-negative for every
        date (optimality of the I1 oracle); E0_t is non-negative only in expectation, because E0 is
        defined under I0. The result is a sample estimate (it averages over the realised predictor
        states), not a population constant.
        """
        p = self.panel
        sel = (p.period == period) & (p.market == market)
        t = self.world.truth
        tr = t[(t.period == period) & (t.market == market)].sort_values("date")
        scale = tr["scale_i1"].to_numpy()
        psi_vals = tr["psi"].unique()
        if len(psi_vals) != 1:
            raise ValueError("a synthetic period must have one signal-noise regime")
        tau2 = float(tr["tau"].iloc[0]) ** 2
        v_post = 1.0 / (1.0 / tau2 + 1.0 / float(psi_vals[0]) ** 2)
        unit1 = _lognormal_scale_mixture(v_post)

        def get(model: str) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
            g = p[sel & (p.model == model)].sort_values("date")
            return g.q_pct.to_numpy(), g.es_pct.to_numpy(), g.return_pct.to_numpy()

        q1, e1, y = get(rich)
        q0, e0, _ = get(base)
        qo1, eo1, _ = get(M_OR1)
        qo0, eo0, _ = get(M_OR0)
        R = lambda q, e: mixture_expected_fz0(scale, unit1, q, e, alpha)  # noqa: E731
        r_hat1, r_hat0, r_or1, r_or0 = R(q1, e1), R(q0, e0), R(qo1, eo1), R(qo0, eo0)
        G_t, E1_t, E0_t = r_or0 - r_or1, r_hat1 - r_or1, r_hat0 - r_or0
        expected_dR = float(np.mean(r_hat1 - r_hat0))
        from ..metrics import fz0
        observed_dR = float(np.mean(fz0(y, q1, e1, alpha) - fz0(y, q0, e0, alpha)))
        G, E1, E0 = float(G_t.mean()), float(E1_t.mean()), float(E0_t.mean())
        return {
            "G": G, "E1": E1, "E0": E0,
            "expected_delta_R": expected_dR,
            "observed_delta_R": observed_dR,
            "identity_residual": expected_dR - (-G + E1 - E0),
            "min_G_t": float(G_t.min()), "min_E1_t": float(E1_t.min()),
            "n": int(len(y)),
        }
