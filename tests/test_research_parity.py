"""Private research parity: runs only when a local archive is configured (never in CI)."""
import pytest

pytestmark = pytest.mark.research


@pytest.fixture(scope="module")
def research():
    from beyondvix.providers.research import LocalResearchProvider

    return LocalResearchProvider()


def test_panel_counts_from_source(research):
    counts = research.panel.groupby(["period", "model"]).size()
    # every period/model has the same number of rows per market (balanced design)
    per_market = research.panel.groupby(["period", "model", "market"]).size().unstack()
    assert (per_market.nunique(axis=1) == 1).all()
    assert counts.index.get_level_values("model").nunique() == 8


def test_parity_within_tolerance(research, tmp_path):
    from beyondvix.parity import run_parity

    rep = run_parity(research, tmp_path)
    assert rep["summary"]["all_within_tolerance"], rep["checks"]


def test_decomposition_not_identifiable(research):
    with pytest.raises(NotImplementedError, match="Not identifiable"):
        research.decomposition()
