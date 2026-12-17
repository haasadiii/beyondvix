import numpy as np
import pytest

from beyondvix import inference as inf


def test_holm_known_values():
    p = [0.01, 0.04, 0.03]
    np.testing.assert_allclose(inf.holm(p), [0.03, 0.06, 0.06])


def test_holm_monotone_capped_and_nan_conservative():
    adj = inf.holm([0.5, np.nan, 0.001, 0.9])
    assert (adj <= 1).all() and adj[1] == 1.0
    order = np.argsort([0.5, 1.0, 0.001, 0.9])
    assert (np.diff(adj[order]) >= -1e-15).all()


def test_bartlett_lrv_zero_lags_is_variance():
    x = np.random.default_rng(0).normal(size=300)
    assert inf.bartlett_lrv(x, 0) == pytest.approx(np.var(x))


def test_hac_detects_shift_and_not_noise():
    rng = np.random.default_rng(3)
    assert inf.hac_mean_test(rng.normal(0.5, 1, 1000)).p_two_sided < 1e-6
    assert inf.hac_mean_test(rng.normal(0.0, 1, 1000)).p_two_sided > 0.001


def test_block_indices_circular_and_contiguous():
    rng = np.random.default_rng(0)
    idx = inf.circular_block_indices(20, 5, 3, rng)
    assert idx.shape == (3, 20) and idx.max() < 20 and idx.min() >= 0
    blocks = idx[:, :5]
    assert (np.diff(blocks, axis=1) % 20 == 1).all()


def test_bootstrap_deterministic_and_bounds():
    d = np.random.default_rng(5).normal(-0.1, 1, 400)
    a = inf.block_bootstrap_mean(d, block=10, draws=499, seed=11)
    b = inf.block_bootstrap_mean(d, block=10, draws=499, seed=11)
    assert a == b
    assert a.ci_lower < a.mean < a.ci_upper
    assert 1 / 500 <= a.p_centered <= 1


def test_bootstrap_invalid_block():
    with pytest.raises(ValueError):
        inf.block_bootstrap_mean(np.zeros(10), block=11, draws=99)


def test_synchronous_bootstrap_single_series_matches_marginal_bootstrap():
    from beyondvix.inference import block_bootstrap_mean, synchronous_block_bootstrap

    d = np.random.default_rng(3).normal(0.01, 1.0, 300)
    (row,) = synchronous_block_bootstrap(d[:, None], ["x"], blocks=(10,), draws=999, seed=42)
    ref = block_bootstrap_mean(d, block=10, draws=999, seed=42)
    assert row.mean == ref.mean and row.ci_lower == ref.ci_lower and row.p_centered == ref.p_centered
    assert row.p_holm == row.p_centered  # family of one


def test_synchronous_bootstrap_uses_common_indices_and_validates_input():
    from beyondvix.inference import synchronous_block_bootstrap

    d = np.random.default_rng(4).normal(0.0, 1.0, 200)
    rows = synchronous_block_bootstrap(np.column_stack([d, d]), ["a", "b"], blocks=(5, 10), draws=499, seed=7)
    assert len(rows) == 4
    for L in (5, 10):
        a, b = [r for r in rows if r.block == L]
        assert (a.ci_lower, a.ci_upper, a.p_centered) == (b.ci_lower, b.ci_upper, b.p_centered)
    with pytest.raises(ValueError):
        synchronous_block_bootstrap(d, ["a"])
    with pytest.raises(ValueError):
        synchronous_block_bootstrap(np.column_stack([d, np.r_[d[:-1], np.nan]]), ["a", "b"])
