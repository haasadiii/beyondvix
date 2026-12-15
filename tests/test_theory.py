import numpy as np
import pytest
from scipy import integrate
from scipy.stats import norm

from beyondvix import theory as th


def test_normal_oracle_closed_form():
    q, e = th.ScaleMixture.normal(2.0).oracle(0.05)
    za = norm.ppf(0.05)
    assert q == pytest.approx(2 * za, abs=1e-10)
    assert e == pytest.approx(-2 * norm.pdf(za) / 0.05, abs=1e-10)


def test_expected_fz0_matches_quadrature():
    law = th.ScaleMixture((0.3, 0.7), (0.8, 2.2))
    q, e, a = -2.1, -3.0, 0.05

    def integrand(y):
        dens = 0.3 * norm.pdf(y, 0, 0.8) + 0.7 * norm.pdf(y, 0, 2.2)
        return (max(q - y, 0) / (-a * e) + q / e + np.log(-e) - 1) * dens

    val = integrate.quad(integrand, -40, q, limit=200)[0] + integrate.quad(integrand, q, 40, limit=200)[0]
    assert law.expected_fz0(q, e, a) == pytest.approx(val, abs=1e-8)


@pytest.mark.parametrize("q,e", [(-1.0, -1.5), (-2.5, -2.6), (-1.645, -3.5), (-0.3, -4.0)])
def test_regret_identity_exact(q, e):
    law = th.ScaleMixture((0.5, 0.5), (1.0, 2.0))
    t = th.regret_identity_terms(law, q, e)
    assert t["quantile_term"] >= -1e-14 and t["scale_term"] >= -1e-14
    assert t["total"] == pytest.approx(t["direct_difference"], abs=1e-12)


def test_manuscript_illustration_reproduced_independently():
    # Two equally likely N(0,1)/N(0,2^2) states; fine-oracle magnitudes scaled by 1.5.
    r = th.decompose_two_state(th.TwoStateExample(k_q1=1.5, k_s1=1.5))
    assert r.G == pytest.approx(0.18931, abs=5e-6)
    assert r.E1 == pytest.approx(0.21722, abs=5e-6)
    assert r.E0 == pytest.approx(0.0, abs=1e-12)
    assert r.delta_R > 0 and not r.rich_wins  # excess risk reverses the ideal advantage


def test_identity_holds_and_terms_nonnegative_random():
    rng = np.random.default_rng(2)
    for _ in range(25):
        ex = th.TwoStateExample(sigma_low=rng.uniform(0.5, 2), sigma_high=rng.uniform(2, 5), p_high=rng.uniform(0.1, 0.9),
                                k_q1=rng.uniform(0.7, 1.3), k_s1=rng.uniform(1.3, 1.6), k_q0=rng.uniform(0.7, 1.3),
                                k_s0=rng.uniform(1.3, 1.6))
        r = th.decompose_two_state(ex)
        assert abs(r.identity_residual) < 1e-12
        assert r.G >= 0 and r.E1 >= -1e-14 and r.E0 >= -1e-14


def test_equal_states_give_zero_information_gain():
    r = th.decompose_two_state(th.TwoStateExample(sigma_low=1.5, sigma_high=1.5))
    assert r.G == pytest.approx(0.0, abs=1e-10)


def test_invalid_distortion_crossing_raises():
    with pytest.raises(ValueError):
        th.decompose_two_state(th.TwoStateExample(k_q1=2.0, k_s1=0.5))


def test_consistent_set_is_a_line():
    s = th.consistent_set(-0.05, 0.2, 5)
    np.testing.assert_allclose(np.array(s["excess_gap"]) - np.array(s["G"]), -0.05)
