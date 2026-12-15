import numpy as np
import pytest
from scipy.stats import chi2

from beyondvix import metrics as m


def test_fz0_matches_definition_by_hand():
    y, q, e, a = -3.0, -2.0, -2.5, 0.05
    expected = (q - y) / (-a * e) + q / e + np.log(-e) - 1
    assert m.fz0([y], [q], [e], a)[0] == pytest.approx(expected, abs=1e-14)


def test_fz0_no_breach_term_vanishes():
    y, q, e = 1.0, -2.0, -2.5
    assert m.fz0([y], [q], [e])[0] == pytest.approx(q / e + np.log(-e) - 1)


@pytest.mark.parametrize("q,e", [(0.0, -1.0), (0.5, -1.0), (-1.0, -0.5), (-1.0, np.nan), (np.inf, -1.0)])
def test_domain_violations_raise(q, e):
    with pytest.raises(m.ForecastDomainError):
        m.fz0([0.0], [q], [e])


def test_es_equal_var_is_allowed():
    assert np.isfinite(m.fz0([-1.0], [-2.0], [-2.0])).all()


def test_hit_is_strict_inequality():
    assert m.hits([-2.0, -2.0000001, 0.0], [-2.0, -2.0, -2.0]).tolist() == [0, 1, 0]


def test_pinball_nonnegative_and_values():
    y = np.array([-3.0, 1.0])
    q = np.array([-2.0, -2.0])
    p = m.pinball(y, q)
    assert (p >= 0).all()
    assert p[0] == pytest.approx((0.05 - 1) * (-1.0))
    assert p[1] == pytest.approx(0.05 * 3.0)


def test_paired_fz0_difference_scale_invariant():
    rng = np.random.default_rng(1)
    y = rng.normal(0, 1, 500)
    q1, e1 = np.full(500, -1.6), np.full(500, -2.1)
    q2, e2 = np.full(500, -1.4), np.full(500, -2.3)
    d = m.fz0(y, q1, e1) - m.fz0(y, q2, e2)
    c = 3.7
    dc = m.fz0(c * y, c * q1, c * e1) - m.fz0(c * y, c * q2, c * e2)
    np.testing.assert_allclose(d, dc, atol=1e-12)
    # levels shift by log(c)
    np.testing.assert_allclose(m.fz0(c * y, c * q1, c * e1) - m.fz0(y, q1, e1), np.log(c), atol=1e-12)


def test_oracle_minimises_expected_fz0_monte_carlo():
    from scipy.stats import norm

    rng = np.random.default_rng(7)
    y = rng.normal(0, 1, 400_000)
    za = norm.ppf(0.05)
    q, e = za, -norm.pdf(za) / 0.05
    base = m.fz0(y, np.full_like(y, q), np.full_like(y, e)).mean()
    for kq, ke in [(0.9, 1.0), (1.1, 1.0), (1.0, 0.9), (1.0, 1.15)]:
        alt = m.fz0(y, np.full_like(y, kq * q), np.full_like(y, ke * e)).mean()
        assert alt > base


def test_kupiec_known_value_and_edges():
    h = np.zeros(100, dtype=int)
    h[:5] = 1  # exactly expected
    lr, p = m.kupiec_lr(h)
    assert lr == pytest.approx(0.0, abs=1e-12) and p == pytest.approx(1.0)
    lr0, p0 = m.kupiec_lr(np.zeros(100, dtype=int))  # zero hits: finite
    assert np.isfinite(lr0) and lr0 == pytest.approx(-2 * 100 * np.log(0.95))
    lr1, _ = m.kupiec_lr(np.ones(10, dtype=int))  # all hits: finite
    assert np.isfinite(lr1)


def test_christoffersen_sparse_and_decomposition():
    h = np.zeros(229, dtype=int)
    h[[10, 50, 90, 130, 170, 210]] = 1  # no adjacent hits
    r = m.christoffersen_lr(h)
    assert r.n11 == 0 and any("adjacent" in w for w in r.warnings)
    assert r.lr_cc == pytest.approx(r.lr_uc + r.lr_ind)
    assert r.p_cc == pytest.approx(chi2.sf(r.lr_cc, 2))
    z = m.christoffersen_lr(np.zeros(50, dtype=int))
    assert z.p_ind is None and z.p_cc is None and z.hits == 0


def test_transition_counts_sum():
    h = np.array([0, 1, 1, 0, 0, 1, 0])
    assert sum(m.transition_counts(h)) == len(h) - 1
    assert m.transition_counts(h) == (1, 2, 2, 1)


def test_prob_no_adjacent_formula_bruteforce():
    from itertools import combinations

    n, k = 8, 3
    combos = list(combinations(range(n), k))
    ok = sum(all(b - a > 1 for a, b in zip(c, c[1:], strict=False)) for c in combos)
    assert m.prob_no_adjacent_hits(n, k) == pytest.approx(ok / len(combos))


def test_only_last_observation_hit_warns():
    h = np.zeros(100, dtype=int)
    h[-1] = 1
    r = m.christoffersen_lr(h)
    assert r.p_ind is None and any("last observation" in w for w in r.warnings)
