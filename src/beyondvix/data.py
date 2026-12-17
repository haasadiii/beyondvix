"""Typed data contract for forecast panels and provider metadata.

A *forecast panel* is a long table with one row per (period, market, model, date):

    period, market, model, date, return_pct, q_pct, es_pct

``return_pct`` is the realised target return in log-return percentage points; ``q_pct``/``es_pct``
are signed VaR/ES forecasts in the same units (negative numbers are losses).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum

import numpy as np
import pandas as pd

KEY = ["period", "market", "model", "date"]
VALUE_COLUMNS = ["return_pct", "q_pct", "es_pct"]
REQUIRED_COLUMNS = KEY + VALUE_COLUMNS


class DataMode(StrEnum):
    SYNTHETIC = "synthetic"
    RESEARCH = "research"


class PeriodStatus(StrEnum):
    HISTORICAL = "historical"
    RETROSPECTIVE_HOLDOUT = "retrospective_holdout"
    SYNTHETIC = "synthetic"


class ModelRole(StrEnum):
    CORE = "core"  # frozen candidate set
    POST_HOLDOUT = "post_holdout_benchmark"  # added after holdout outcomes were known
    ORACLE = "oracle"  # only possible with a known data-generating process
    FITTED = "fitted"  # synthetic fitted model


@dataclass(frozen=True)
class ModelInfo:
    id: str
    label: str
    role: ModelRole
    info_set: str
    description: str


@dataclass(frozen=True)
class PeriodInfo:
    id: str
    label: str
    status: PeriodStatus
    note: str


@dataclass(frozen=True)
class MarketInfo:
    id: str
    label: str
    note: str = ""


@dataclass
class Provenance:
    mode: DataMode
    source: str
    description: str
    last_observed_date: str
    record_count: int
    details: dict[str, object] = field(default_factory=dict)


class PanelValidationError(ValueError):
    pass


def validate_panel(df: pd.DataFrame) -> pd.DataFrame:
    """Validate and normalise a forecast panel. Raises on any contract violation."""
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise PanelValidationError(f"missing columns: {missing}")
    out = df[REQUIRED_COLUMNS].copy()
    for c in ("period", "market", "model"):
        out[c] = out[c].astype(str)
    dates = pd.to_datetime(out["date"], errors="coerce", format="%Y-%m-%d")
    if dates.isna().any():
        raise PanelValidationError("unparseable dates (expected YYYY-MM-DD)")
    out["date"] = dates.dt.strftime("%Y-%m-%d")
    for c in VALUE_COLUMNS:
        out[c] = pd.to_numeric(out[c], errors="coerce").astype(float)
    if not np.isfinite(out[VALUE_COLUMNS].to_numpy()).all():
        raise PanelValidationError("non-finite return/VaR/ES values")
    dup = out.duplicated(KEY)
    if dup.any():
        raise PanelValidationError(f"{int(dup.sum())} duplicate (period, market, model, date) keys")
    if (out["q_pct"] >= 0).any():
        raise PanelValidationError("VaR forecasts must be strictly negative")
    if (out["es_pct"] > out["q_pct"]).any():
        raise PanelValidationError("ES forecasts must not exceed VaR (es <= q)")
    return out.sort_values(KEY).reset_index(drop=True)


@dataclass
class AlignedSample:
    """Wide view of several models on the dates common to all of them."""

    dates: list[str]
    returns: np.ndarray
    q: dict[str, np.ndarray]
    e: dict[str, np.ndarray]
    dropped: dict[str, int]  # model -> number of its dates outside the common sample


def align(panel: pd.DataFrame, period: str, market: str, models: list[str],
          start: str | None = None, end: str | None = None) -> AlignedSample:
    """Inner-join models on common dates; returns must agree across models on each date."""
    sub = panel[(panel.period == period) & (panel.market == market) & (panel.model.isin(models))]
    if start:
        sub = sub[sub.date >= start]
    if end:
        sub = sub[sub.date <= end]
    present = set(sub.model.unique())
    absent = [m for m in models if m not in present]
    if absent:
        raise PanelValidationError(f"no data for model(s) {absent} in {period}/{market} and date range")
    per_model = {m: g.set_index("date") for m, g in sub.groupby("model")}
    common = sorted(set.intersection(*(set(g.index) for g in per_model.values())))
    if not common:
        raise PanelValidationError("models share no common dates")
    dropped = {m: int(len(g) - len(common)) for m, g in per_model.items()}
    ret = None
    q: dict[str, np.ndarray] = {}
    e: dict[str, np.ndarray] = {}
    for m in models:
        g = per_model[m].loc[common]
        r = g["return_pct"].to_numpy()
        if ret is None:
            ret = r
        elif not np.allclose(ret, r, rtol=0, atol=1e-8):
            raise PanelValidationError(f"realized returns disagree across models on common dates ({m})")
        q[m] = g["q_pct"].to_numpy()
        e[m] = g["es_pct"].to_numpy()
    assert ret is not None
    return AlignedSample(dates=common, returns=ret, q=q, e=e, dropped=dropped)
