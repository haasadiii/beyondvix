import pandas as pd
import pytest

from beyondvix.data import PanelValidationError, align, validate_panel


def _panel():
    rows = []
    for model, q in (("A", -1.0), ("B", -1.2)):
        for d, r in (("2101-01-03", 0.1), ("2101-01-04", -2.0), ("2101-01-05", 0.3)):
            rows.append({"period": "P", "market": "M", "model": model, "date": d, "return_pct": r,
                         "q_pct": q, "es_pct": q - 0.5})
    return pd.DataFrame(rows)


def test_valid_panel_sorted():
    out = validate_panel(_panel().sample(frac=1, random_state=0))
    assert out.iloc[0].date == "2101-01-03" and out.iloc[0].model == "A"


def test_duplicate_keys_rejected():
    p = pd.concat([_panel(), _panel().iloc[[0]]])
    with pytest.raises(PanelValidationError, match="duplicate"):
        validate_panel(p)


@pytest.mark.parametrize("col,val", [("q_pct", 0.1), ("es_pct", -0.5), ("return_pct", float("nan")), ("date", "03/01/2101")])
def test_invalid_values_rejected(col, val):
    p = _panel()
    p.loc[0, col] = val
    with pytest.raises(PanelValidationError):
        validate_panel(p)


def test_missing_column_rejected():
    with pytest.raises(PanelValidationError, match="missing"):
        validate_panel(_panel().drop(columns="es_pct"))


def test_alignment_drops_noncommon_dates():
    p = validate_panel(_panel())
    p = p[~((p.model == "B") & (p.date == "2101-01-05"))]
    s = align(p, "P", "M", ["A", "B"])
    assert s.dates == ["2101-01-03", "2101-01-04"] and s.dropped == {"A": 1, "B": 0}


def test_alignment_rejects_inconsistent_returns():
    p = validate_panel(_panel())
    p.loc[(p.model == "B") & (p.date == "2101-01-04"), "return_pct"] = -1.9
    with pytest.raises(PanelValidationError, match="disagree"):
        align(p, "P", "M", ["A", "B"])


def test_date_range_filter_and_unknown_model():
    p = validate_panel(_panel())
    assert align(p, "P", "M", ["A"], start="2101-01-04").dates == ["2101-01-04", "2101-01-05"]
    with pytest.raises(PanelValidationError):
        align(p, "P", "M", ["Z"])
