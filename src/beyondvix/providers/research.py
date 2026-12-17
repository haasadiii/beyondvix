"""LocalResearchProvider: read-only adapter for a locally held research archive.

The archive itself is NOT part of this repository and is never uploaded. Point the adapter at it with

    BEYONDVIX_RESEARCH_ZIP=/path/to/archive.zip     (the submission ZIP), or
    BEYONDVIX_RESEARCH_DIR=/path/to/extracted/root  (a folder holding the archive's ZIP containers)

and describe where the inputs sit inside it with a local layout file (``BEYONDVIX_RESEARCH_LAYOUT``; see
``layout.py``). Archive file and member names are deliberately not part of this repository.

If neither is set or the expected members are missing, construction raises ``ResearchSourceError``.
The application never falls back to synthetic data while claiming research mode.

The adapter only *reads* saved forecasts (forecast replay + rescoring). It does not refit any model.
Inputs are addressed by logical name; schemas are validated on load.
"""

from __future__ import annotations

import hashlib
import io
import os
import zipfile
from pathlib import Path

import pandas as pd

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
from .layout import Entry, Layout, LayoutError, load_layout

# Archived original outputs shown next to new executions (never mixed): table name -> layout logical name.
ARCHIVED_TABLES = {
    "historical_block_bootstrap": "archived_historical_block_bootstrap",
    "holdout_primary_bootstrap": "archived_holdout_primary_bootstrap",
    "historical_comparison": "archived_historical_comparison",
    "holdout_comparison": "archived_holdout_comparison",
}

PERIOD_HIST = "2019-2025"
PERIOD_HOLD = "2026"

MODELS: tuple[ModelInfo, ...] = (
    ModelInfo("VIX-only", "Own IV (source id: VIX-only)", ModelRole.CORE, "I0",
              "Baseline nested FZ0 regression: trailing volatility plus own-market 30-day implied volatility "
              "(the source identifier 'VIX-only' denotes own-market IV for each index)."),
    ModelInfo("Term structure", "Raw curve (source id: Term structure)", ModelRole.CORE, "I1",
              "Baseline regressors plus S&P 500 implied-volatility maturity spreads (raw curve)."),
    ModelInfo("Bounded curve", "Bounded curve", ModelRole.CORE, "I1",
              "Curve specification with stability safeguards (bounding)."),
    ModelInfo("50/50 bounded blend", "50/50 bounded blend", ModelRole.CORE, "I1",
              "Equal-weight combination of own-IV and bounded-curve forecasts."),
    ModelInfo("ATSR-60", "ATSR-60", ModelRole.CORE, "I1",
              "Adaptive weight from trailing 60-session loss differences (strictly lagged)."),
    ModelInfo("GAS-1F", "GAS-1F", ModelRole.CORE, "returns",
              "One-factor score-driven VaR/ES model (Patton, Ziegel & Chen 2019 style); implementation, not replication."),
    ModelInfo("GJR-GARCH-t", "GJR-GARCH-t", ModelRole.CORE, "returns",
              "GJR-GARCH with standardised Student-t innovations."),
    ModelInfo("GJR-FHS", "GJR-FHS (post-holdout)", ModelRole.POST_HOLDOUT, "returns",
              "GJR-GARCH filtered historical simulation, 500-return windows. Added AFTER 2026 outcomes were known; "
              "not part of the frozen core selection."),
)

PERIODS: tuple[PeriodInfo, ...] = (
    PeriodInfo(PERIOD_HIST, "Historical evaluation 2019–2025", PeriodStatus.HISTORICAL,
               "Expanding-window out-of-sample forecasts; exploratory extensions were examined on this sample."),
    PeriodInfo(PERIOD_HOLD, "Locked retrospective holdout 2026", PeriodStatus.RETROSPECTIVE_HOLDOUT,
               "Rules frozen before scoring, but prices were already realized: retrospective, not prospective. "
               "Some implied-volatility inputs are published after the equity close (timing caveat)."),
)

MARKETS: tuple[MarketInfo, ...] = (
    MarketInfo("SPX", "S&P 500"),
    MarketInfo("NDX", "Nasdaq-100"),
    MarketInfo("RUT", "Russell 2000"),
)


class ResearchSourceError(RuntimeError):
    pass


def _resolve_source() -> tuple[str, Path]:
    z = os.environ.get("BEYONDVIX_RESEARCH_ZIP")
    d = os.environ.get("BEYONDVIX_RESEARCH_DIR")
    if z:
        p = Path(z)
        if not p.is_file():
            raise ResearchSourceError(f"BEYONDVIX_RESEARCH_ZIP does not point to a file: {p.name}")
        return "zip", p
    if d:
        p = Path(d)
        if not p.is_dir():
            raise ResearchSourceError(f"BEYONDVIX_RESEARCH_DIR is not a folder: {p.name}")
        return "dir", p
    raise ResearchSourceError(
        "Research mode requested but no source configured. Set BEYONDVIX_RESEARCH_ZIP or "
        "BEYONDVIX_RESEARCH_DIR. (No synthetic fallback is used in research mode.)"
    )


class _Source:
    """Read-only access to top-level members, whether the root is a ZIP or a folder."""

    def __init__(self, kind: str, path: Path) -> None:
        self.kind, self.path = kind, path
        self._zip = zipfile.ZipFile(path) if kind == "zip" else None
        self._inner: dict[str, zipfile.ZipFile] = {}

    def read(self, member: str) -> bytes:
        if self._zip is not None:
            return self._zip.read(member)
        target = (self.path / member).resolve()
        if self.path.resolve() not in target.parents:
            raise ResearchSourceError("member path escapes research root")
        return target.read_bytes()

    def exists(self, member: str) -> bool:
        if self._zip is not None:
            return member in self._zip.namelist()
        target = (self.path / member).resolve()
        return self.path.resolve() in target.parents and target.is_file()

    def inner(self, container: str) -> zipfile.ZipFile:
        if container not in self._inner:
            self._inner[container] = zipfile.ZipFile(io.BytesIO(self.read(container)))
        return self._inner[container]

    def read_csv(self, container: str | None, member: str) -> pd.DataFrame:
        raw = self.inner(container).read(member) if container else self.read(member)
        return pd.read_csv(io.BytesIO(raw))

    def read_entry(self, entry: Entry) -> pd.DataFrame:
        try:
            return self.read_csv(entry.container, entry.member)
        except (KeyError, FileNotFoundError, zipfile.BadZipFile) as exc:
            raise ResearchSourceError(f"layout entry not found in research source: {entry.label()}") from exc

    def entry_exists(self, entry: Entry) -> bool:
        if entry.container is None:
            return self.exists(entry.member)
        return self.exists(entry.container) and entry.member in self.inner(entry.container).namelist()

    def members(self) -> list[str]:
        if self._zip is not None:
            return [n for n in self._zip.namelist() if not n.endswith("/")]
        return [str(p.relative_to(self.path)).replace("\\", "/") for p in self.path.rglob("*") if p.is_file()]


class LocalResearchProvider:
    mode = DataMode.RESEARCH
    primary_pair = ("Term structure", "VIX-only")  # (rich, baseline): negative mean difference favours the curve

    def __init__(self) -> None:
        kind, path = _resolve_source()
        try:
            self.layout: Layout = load_layout(path)
        except LayoutError as exc:
            raise ResearchSourceError(str(exc)) from None
        self.src = _Source(kind, path)
        L = self.layout
        frames = []
        for period, name in ((PERIOD_HIST, "core_forecasts_historical"), (PERIOD_HOLD, "core_forecasts_holdout")):
            g = self.src.read_entry(L[name])
            g["period"] = period
            frames.append(g)
        fhs = self.src.read_entry(L["fhs_forecasts"])
        fhs["period"] = fhs["date"].astype(str).str[:4].map(lambda y: PERIOD_HOLD if y == "2026" else PERIOD_HIST)
        fhs["model"] = "GJR-FHS"
        frames.append(fhs)
        raw = pd.concat(frames, ignore_index=True)
        self.panel = validate_panel(raw)
        self.models = MODELS
        self.periods = PERIODS
        self.markets = MARKETS
        known = {m.id for m in MODELS}
        unknown = set(self.panel.model.unique()) - known
        if unknown:
            raise ResearchSourceError(f"unexpected model identifiers in source: {sorted(unknown)}")
        self.provenance = Provenance(
            mode=DataMode.RESEARCH,
            source=f"local research archive ({kind}: {path.name})",
            description="Saved archived forecasts replayed and rescored by BeyondVIX. No model refit.",
            last_observed_date=str(self.panel.date.max()),
            record_count=len(self.panel),
            details={
                "core_inputs": ["core_forecasts_historical", "core_forecasts_holdout"],
                "fhs_input": "fhs_forecasts",
                "layout": "local research layout (logical names; archive member names kept out of the repository)",
                "rows_by_model": self.panel.groupby("model").size().to_dict(),
            },
        )

    def archived_tables(self) -> dict[str, pd.DataFrame]:
        out = {}
        for name, logical in ARCHIVED_TABLES.items():
            out[name] = self.src.read_entry(self.layout[logical])
        if "regenerated_scores" in self.layout and self.src.entry_exists(self.layout["regenerated_scores"]):
            out["regenerated_scores"] = self.src.read_entry(self.layout["regenerated_scores"])
        return out

    def verify_manifest(self) -> dict[str, object]:
        """Re-hash package members listed in MANIFEST.csv (path, bytes, sha256)."""
        man = self.src.read_entry(self.layout["manifest"])
        ok, bad, missing = 0, [], []
        for row in man.itertuples():
            if not self.src.exists(row.path):
                missing.append(row.path)
                continue
            b = self.src.read(row.path)
            if len(b) == int(row.bytes) and hashlib.sha256(b).hexdigest() == row.sha256:
                ok += 1
            else:
                bad.append(row.path)
        return {"entries": len(man), "matched": ok, "mismatched": bad, "missing": missing}

    def decomposition(self, *args: object, **kwargs: object) -> dict[str, float]:
        raise NotImplementedError(
            "Not identifiable: empirical paired losses identify only Delta R = -G + E1 - E0, "
            "not G, E1 or E0 separately."
        )
