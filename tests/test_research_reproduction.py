"""Private research reproduction: BeyondVIX inference/theory vs. archived original computations.

Runs only when a local research archive is configured (never in CI). Every assertion compares a
BeyondVIX computation with the archived output of the original research code, at machine precision
where the original procedure is deterministic (including fixed RNG seeds).

Archived tables are addressed by logical name through the local research layout
(``BEYONDVIX_RESEARCH_LAYOUT``); archive file and member names are not part of this repository.
"""
import numpy as np
import pandas as pd
import pytest
from scipy.stats import t as student_t

from beyondvix.inference import block_bootstrap_mean, hac_mean_test, holm, synchronous_block_bootstrap
from beyondvix.metrics import fz0
from beyondvix.theory import QuadratureLaw, ScaleMixture, TwoStateExample, decompose_two_state, regret_identity_terms

pytestmark = pytest.mark.research

MARKETS = ["SPX", "NDX", "RUT"]
TIGHT = 1e-12


@pytest.fixture(scope="module")
def research():
    from beyondvix.providers.research import LocalResearchProvider

    return LocalResearchProvider()


def archived(research, name):
    """Archived original output by logical layout name (skips when the local layout lacks it)."""
    if name not in research.layout:
        pytest.skip(f"local research layout has no entry '{name}'")
    return research.src.read_entry(research.layout[name])


@pytest.fixture(scope="module")
def scored(research):
    p = research.panel.copy()
    p["fz0"] = fz0(p.return_pct.to_numpy(), p.q_pct.to_numpy(), p.es_pct.to_numpy())
    return p


def _wide(scored, period, market):
    g = scored[(scored.period == period) & (scored.market == market)]
    return g.pivot(index="date", columns="model", values="fz0").sort_index()


def test_synchronous_bootstrap_reproduces_holdout_primary_table(research, scored):
    """v6/holdout_2026.py::primary_bootstrap — seed 20261213, blocks 5,10,20, joint 3-market draws."""
    arch = archived(research, "archived_holdout_primary_bootstrap")
    D = np.column_stack([
        (lambda w: (w["Term structure"] - w["VIX-only"]).to_numpy())(_wide(scored, "2026", m)) for m in MARKETS
    ])
    new = pd.DataFrame([r.to_dict() for r in synchronous_block_bootstrap(D, MARKETS)])
    m = arch.merge(new, left_on=["market", "block"], right_on=["column", "block"], validate="one_to_one")
    assert len(m) == 9
    for a, b in [("delta", "mean"), ("lo", "ci_lower"), ("hi", "ci_upper"), ("p", "p_centered"), ("holm", "p_holm")]:
        assert np.abs(m[a] - m[b]).max() < TIGHT, a


def test_fhs_bootstrap_reproduces_v26_comparisons(research, scored):
    """V26 eval_fhs.py::cbb_test — seed 20261214 per comparison, block 10, B 3999, Holm over markets."""
    arch = archived(research, "parity_fhs_comparisons")
    arch["period"] = arch.period.astype(str)
    rows = []
    for (period, market), _ in scored.groupby(["period", "market"]):
        w = _wide(scored, period, market)
        for other in ["VIX-only", "Term structure", "GJR-GARCH-t"]:
            r = block_bootstrap_mean((w["GJR-FHS"] - w[other]).to_numpy(), block=10, draws=3999, seed=20261214)
            rows.append(dict(period=period, market=market, comparison=f"GJR-FHS minus {other}",
                             m=r.mean, lo=r.ci_lower, hi=r.ci_upper, pp=r.p_centered))
    new = pd.DataFrame(rows)
    new["h"] = new.groupby(["period", "comparison"]).pp.transform(holm)
    m = arch.merge(new, on=["period", "market", "comparison"], validate="one_to_one")
    assert len(m) == 18
    for a, b in [("mean_diff", "m"), ("ci_lo", "lo"), ("ci_hi", "hi"), ("p", "pp"), ("holm3", "h")]:
        assert np.abs(m[a] - m[b]).max() < TIGHT, a


def test_hac_reproduces_v1_paired_loss_tests(research, scored):
    """v1/run_models.py — Bartlett HAC(10) paired FZ0 test, Term structure minus benchmark, 2019-2025."""
    arch = archived(research, "parity_paired_loss_tests")
    arch = arch[arch.loss == "fz0"]
    assert len(arch) == 6
    for r in arch.itertuples():
        w = _wide(scored, "2019-2025", r.market)
        res = hac_mean_test((w["Term structure"] - w[r.benchmark]).to_numpy(), lags=10)
        assert abs(res.mean - r.curve_minus_benchmark) < TIGHT
        assert abs(res.se - r.hac_se) < TIGHT
        assert abs(res.p_two_sided - r.p_two_sided) < 1e-12


def test_regret_identity_reproduces_theory_checks_normal_and_t5(research):
    """Theory verification script — exact FZ0 regret identity for normal and standardised t5."""
    arch = archived(research, "parity_regret_checks")
    assert set(arch.distribution) == {"normal", "student_t_5"}
    t5 = QuadratureLaw(student_t(5, scale=np.sqrt(3 / 5)))
    for r in arch.itertuples():
        law = ScaleMixture.normal(1.0) if r.distribution == "normal" else t5
        q0, e0 = law.oracle()
        out = regret_identity_terms(law, q0 + r.delta_q, e0 - r.delta_s)
        assert abs(out["direct_difference"] - r.direct_regret) < 1e-9
        assert abs(out["total"] - r.exact_formula) < 1e-9


def test_two_state_decomposition_reproduces_oracle_example(research):
    """Theory oracle example — equal-probability scales (1, 2), fine forecast scaled by k."""
    arch = archived(research, "parity_oracle_example")
    for r in arch.itertuples():
        k = r.fine_forecast_scale_multiplier
        d = decompose_two_state(TwoStateExample(k_q1=k, k_s1=k))
        assert abs(d.G - r.oracle_information_gain) < 1e-10
        assert abs(d.E1 - r.fine_excess_risk) < 1e-10
        assert abs(d.delta_R - r.fine_minus_coarse) < 1e-10
        assert abs(d.coarse_oracle[0] - r.coarse_q) < 1e-10
        assert abs(-d.coarse_oracle[1] - r.coarse_ES_magnitude) < 1e-10


# ----------------------------------------------------------------------------- advanced validation parity
def _official_input(research):
    return archived(research, "parity_official_input")


@pytest.mark.parametrize("period,name", [
    ("2019-2025", "archived_historical_comparison"),
    ("2026", "archived_holdout_comparison"),
])
def test_dq_des_reproduce_v6_comparison(research, period, name):
    """v6/advanced.py::score — DQ/DES OLS, statsmodels HAC(10) (no correction), Wald chi2(3)."""
    from beyondvix.validation import conditional_calibration

    arch = archived(research, name)
    p = research.panel
    for r in arch.itertuples():
        g = p[(p.period == period) & (p.market == r.market) & (p.model == r.model)].sort_values("date")
        dq, des = conditional_calibration(g.return_pct, g.q_pct, g.es_pct, lags=10)
        assert abs(dq.p_value - r.dq_p) < 1e-12 and abs(des.p_value - r.des_p) < 1e-12


def test_exact_coverage_and_alternative_fz_reproduce_v8(research):
    """v8/final_diagnostics.py — exact binomial + Clopper-Pearson; FZ family G2=(-e)^-p, p in {.5,1,1.5}."""
    from beyondvix.validation import exact_coverage, fz_family

    p = research.panel
    ec = archived(research, "parity_exact_coverage")
    for r in ec.itertuples():
        g = p[(p.period == str(r.period)) & (p.market == r.market) & (p.model == r.model)]
        c = exact_coverage(g.return_pct, g.q_pct)
        assert c.breaches == r.breaches and c.n == r.n
        err = max(abs(c.exact_binomial_p - r.exact_binomial_p), abs(c.ci_lower - r.ci_lo), abs(c.ci_upper - r.ci_hi))
        assert err < 1e-10
    af = archived(research, "parity_alternative_fz")
    assert len(af) == 126
    for r in af.itertuples():
        g = p[(p.period == str(r.period)) & (p.market == r.market) & (p.model == r.model)]
        assert abs(fz_family(g.return_pct, g.q_pct, g.es_pct, r.shape).mean() - r.mean_loss) < 1e-12


def test_directional_and_fixed_grid_tests_reproduce_v21(research):
    """V21A run_v21.py::directional (Holm 12 and padded 60) and V21B run_extensions.py::grid_test (Holm 36)."""
    from beyondvix.validation import directional_score_test, fixed_weight_test

    oi = _official_input(research)
    ds = archived(research, "parity_directional_tests")
    fg = archived(research, "parity_fixed_grid_tests")
    rows, rows2 = [], []
    for (per, m), g in oi.groupby(["period", "market"]):
        a = g[g.model == "VIX-only"].sort_values("date")
        b = g[g.model == "Term structure"].sort_values("date")
        y = a.return_pct.to_numpy()
        ends = [("base", a.q_pct.to_numpy(), a.es_pct.to_numpy(), b.q_pct.to_numpy(), b.es_pct.to_numpy()),
                ("curve", b.q_pct.to_numpy(), b.es_pct.to_numpy(), a.q_pct.to_numpy(), a.es_pct.to_numpy())]
        for name, q, e, Q, E in ends:
            for L in (0, 5, 10, 20):
                r = directional_score_test(y, q, e, Q, E, L)
                rows.append(dict(period=str(per), market=m, endpoint=name, lags=L, mu=r.mean, s=r.se, pp=r.p_one_sided))
            for w in (0.25, 0.5, 0.75):
                for L in (5, 10, 20):
                    r = fixed_weight_test(y, q, e, Q, E, w, L)
                    rows2.append(dict(period=str(per), market=m, endpoint=name, weight_towards_rival=w, lags=L,
                                      mu=r.mean, s=r.se, pp=r.p_one_sided))
    n = pd.DataFrame(rows)
    n["h12"] = n.groupby("lags").pp.transform(holm)
    n["h60"] = n.groupby("lags").pp.transform(lambda x: holm(x, 60))
    ds["period"] = ds.period.astype(str)
    mm = ds.merge(n, on=["period", "market", "endpoint", "lags"], validate="one_to_one")
    assert len(mm) == 48
    for a, b in [("mean_derivative", "mu"), ("se", "s"), ("p", "pp"), ("holm12", "h12"), ("holm60_padded", "h60")]:
        assert np.abs(mm[a] - mm[b]).max() < 1e-12, a
    n2 = pd.DataFrame(rows2)
    n2["h36"] = n2.groupby("lags").pp.transform(holm)
    fg["period"] = fg.period.astype(str)
    m2 = fg.merge(n2, on=["period", "market", "endpoint", "weight_towards_rival", "lags"], validate="one_to_one")
    assert len(m2) == 108
    for a, b in [("delta", "mu"), ("se", "s"), ("p_one_sided", "pp"), ("holm36", "h36")]:
        assert np.abs(m2[a] - m2[b]).max() < 1e-12, a
