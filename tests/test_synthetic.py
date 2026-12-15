import numpy as np

from beyondvix.providers import synthetic as sy


def test_deterministic(synth):
    other = sy.SyntheticProvider()
    assert synth.panel.equals(other.panel)


def test_shape_and_calendar(synth):
    p = synth.panel
    n_models, n_mk = len(sy.MODELS), len(sy.MARKETS)
    assert len(p) == n_models * n_mk * (sy.N_HIST + sy.N_HOLD)
    assert p.date.min() >= "2101-01-01"  # fictional calendar: cannot be confused with real history


def test_no_lookahead_ewma_baseline(synth):
    """The baseline forecast for day t must not change if day t's return changes."""
    g = synth.panel[(synth.panel.market == "SYN-A") & (synth.panel.model == sy.M_BASE)].sort_values("date")
    r, q = g.return_pct.to_numpy(), g.q_pct.to_numpy()
    from scipy.stats import norm
    sig = q / norm.ppf(0.05)
    lam = sy.EWMA_LAMBDA
    # recursion uses r_{t-1}: sigma_t^2 = lam sigma_{t-1}^2 + (1-lam) r_{t-1}^2
    np.testing.assert_allclose(sig[1:] ** 2, lam * sig[:-1] ** 2 + (1 - lam) * r[:-1] ** 2, rtol=1e-10)


def test_oracle_fine_beats_coarse_in_expectation(synth):
    for per in (sy.PERIOD_HIST, sy.PERIOD_HOLD):
        for mk in ("SYN-A", "SYN-B", "SYN-C"):
            d = synth.decomposition(per, mk)
            assert d["G"] > 0 and d["E1"] >= 0 and d["E0"] >= 0
            assert abs(d["identity_residual"]) < 1e-10


def test_reversal_is_present(synth):
    hist = synth.decomposition(sy.PERIOD_HIST, "SYN-A")["expected_delta_R"]
    hold = synth.decomposition(sy.PERIOD_HOLD, "SYN-A")["expected_delta_R"]
    assert hist < 0 < hold
