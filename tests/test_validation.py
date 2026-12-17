"""Unit tests for beyondvix.validation on synthetic inputs (no research data)."""
import numpy as np
import pytest
from scipy.stats import norm

from beyondvix.inference import holm
from beyondvix.metrics import fz0
from beyondvix.validation import (
    conditional_calibration,
    directional_score_test,
    exact_coverage,
    fixed_weight_test,
    fz0_gradient,
    fz_family,
)

A = 0.05
Z = norm.ppf(A)
ES = -norm.pdf(Z) / A


def _oracle_sample(n=4000, seed=1):
    y = np.random.default_rng(seed).standard_normal(n)
    return y, np.full(n, Z), np.full(n, ES)


def _oracle_sample_time_varying(n=4000, seed=1):
    """Oracle forecasts under known, deterministic time-varying volatility.

    The DQ/DES regressions include the forecast itself; a constant forecast is collinear with the
    intercept, leaving a numerically singular covariance whose inversion is platform-dependent.
    """
    sigma = np.exp(0.5 * np.sin(2 * np.pi * np.arange(n) / 250))
    y = sigma * np.random.default_rng(seed).standard_normal(n)
    return y, sigma * Z, sigma * ES


def test_calibration_tests_do_not_reject_oracle_and_reject_bad_var():
    y, q, e = _oracle_sample_time_varying()
    dq, des = conditional_calibration(y, q, e)
    assert dq.df == 3 and dq.p_value > 0.01 and des.p_value > 0.01
    dq_bad, _ = conditional_calibration(y, q * 0.6, e)
    assert dq_bad.p_value < 1e-6


def test_exact_coverage_matches_binomial_and_contains_rate():
    y, q, _ = _oracle_sample()
    c = exact_coverage(y, q)
    assert c.ci_lower <= c.rate <= c.ci_upper and 0 <= c.exact_binomial_p <= 1


def test_fz_family_shape_one_is_fz0_and_oracle_minimises_each_shape():
    y, q, e = _oracle_sample(20000)
    assert np.allclose(fz_family(y, q, e, 1.0), fz0(y, q, e))
    for p in (0.5, 1.5):
        base = fz_family(y, q, e, p).mean()
        assert base < fz_family(y, q * 1.2, e * 1.2, p).mean()
        assert base < fz_family(y, q * 0.85, e * 0.9, p).mean()
    with pytest.raises(ValueError):
        fz_family(y, q, e, 0.0)


def test_gradient_matches_finite_difference_of_fz0():
    y = np.array([-3.0, -1.0, 0.5])
    q, e, h = np.full(3, -1.6), np.full(3, -2.1), 1e-6
    g = fz0_gradient(y, q, e)
    fd_q = (fz0(y, q + h, e) - fz0(y, q - h, e)) / (2 * h)
    fd_e = (fz0(y, q, e + h) - fz0(y, q, e - h)) / (2 * h)
    assert np.allclose(g[:, 0], fd_q, atol=1e-6) and np.allclose(g[:, 1], fd_e, atol=1e-6)


def test_directional_and_fixed_weight_tests_favour_moving_towards_the_oracle():
    y, q, e = _oracle_sample(6000)
    qb, eb = q * 1.5, e * 1.5  # mis-scaled endpoint
    d = directional_score_test(y, qb, eb, q, e, lags=5)
    f = fixed_weight_test(y, qb, eb, q, e, 0.5, lags=5)
    assert d.mean < 0 and d.p_one_sided < 0.01
    assert f.mean < 0 and f.p_one_sided < 0.01
    with pytest.raises(ValueError):
        fixed_weight_test(y, qb, eb, q, e, 1.0)


def test_padded_holm():
    p = np.array([0.001, 0.02])
    assert np.allclose(holm(p, 60), [0.06, 1.0])
    with pytest.raises(ValueError):
        holm(p, 1)
