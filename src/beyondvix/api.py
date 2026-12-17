"""FastAPI application: a thin typed layer over ``beyondvix.analysis``.

Run with ``beyondvix serve`` (synthetic by default). Research mode needs a local archive; see
``beyondvix.providers.research``. There is no shell execution, upload, telemetry or outbound network.
"""

from __future__ import annotations

import io
import os
import platform
import sys
from datetime import UTC, date, datetime
from importlib import metadata
from pathlib import Path
from typing import Annotated, Any

import numpy as np
from fastapi import FastAPI, HTTPException, Query
from fastapi import Path as Path_
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, model_validator

from . import __version__, analysis, theory
from .data import DataMode, PanelValidationError
from .metrics import ForecastDomainError

STATIC = Path(__file__).parent / "static"
DATE = r"^\d{4}-\d{2}-\d{2}$"
MAX_DRAWS = 3999  # bounds memory: draws x n int64 index matrix per bootstrap
LOOPBACK_HOSTS = ["127.0.0.1", "localhost"]


class LabParams(BaseModel):
    sigma_low: float = Field(1.0, gt=0, le=10)
    sigma_high: float = Field(2.0, gt=0, le=10)
    p_high: float = Field(0.5, gt=0, lt=1)
    k_q1: float = Field(1.0, gt=0.2, le=3)
    k_s1: float = Field(1.0, gt=0.2, le=3)
    k_q0: float = Field(1.0, gt=0.2, le=3)
    k_s0: float = Field(1.0, gt=0.2, le=3)
    alpha: float = Field(0.05, ge=0.005, le=0.2)

    @model_validator(mode="after")
    def _ordered(self) -> LabParams:
        if self.sigma_low > self.sigma_high:
            raise ValueError("sigma_low must not exceed sigma_high")
        return self


def _valid_date(d: str | None, name: str) -> None:
    if d is None:
        return
    try:
        date.fromisoformat(d)
    except ValueError as exc:
        raise HTTPException(422, f"{name} is not a valid calendar date") from exc


def load_provider(mode: str | None = None) -> Any:
    mode = (mode or os.environ.get("BEYONDVIX_MODE", "synthetic")).lower()
    if mode == DataMode.SYNTHETIC:
        from .providers.synthetic import SyntheticProvider

        return SyntheticProvider()
    if mode == DataMode.RESEARCH:
        from .providers.research import LocalResearchProvider

        return LocalResearchProvider()  # raises ResearchSourceError: never falls back silently
    raise ValueError(f"unknown mode {mode!r} (expected 'synthetic' or 'research')")


def create_app(provider: Any | None = None, allowed_hosts: list[str] | None = None) -> FastAPI:
    prov = provider if provider is not None else load_provider()
    app = FastAPI(
        title="BeyondVIX API",
        version=__version__,
        description="Model Risk Intelligence Lab — research/educational software, not a production risk engine.",
    )
    # Reject foreign Host headers (DNS-rebinding protection for a local-only server).
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts or LOOPBACK_HOSTS)
    model_ids = {m.id for m in prov.models}
    period_ids = {p.id for p in prov.periods}
    market_ids = {m.id for m in prov.markets}
    started = datetime.now(UTC).isoformat(timespec="seconds")

    def check(period: str | None = None, market: str | None = None, models: list[str] | None = None,
              start: str | None = None, end: str | None = None) -> None:
        _valid_date(start, "start")
        _valid_date(end, "end")
        if start and end and start > end:
            raise HTTPException(422, "start date is after end date")
        if models and len(set(models)) != len(models):
            raise HTTPException(422, "duplicate model identifiers")
        if period is not None and period not in period_ids:
            raise HTTPException(422, f"unknown period {period!r}")
        if market is not None and market not in market_ids:
            raise HTTPException(422, f"unknown market {market!r}")
        for m in models or []:
            if m not in model_ids:
                raise HTTPException(422, f"unknown model {m!r}")

    @app.exception_handler(PanelValidationError)
    async def _pve(_: Any, exc: PanelValidationError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(ForecastDomainError)
    async def _fde(_: Any, exc: ForecastDomainError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.exception_handler(analysis.AnalysisInputError)
    async def _aie(_: Any, exc: analysis.AnalysisInputError) -> JSONResponse:
        return JSONResponse(status_code=422, content={"detail": str(exc)})

    @app.get("/api/meta")
    def get_meta() -> dict[str, Any]:
        return analysis.meta(prov)

    @app.get("/api/series")
    def get_series(
        period: str, market: str, models: Annotated[list[str], Query(min_length=1, max_length=8)],
        start: Annotated[str | None, Query(pattern=DATE)] = None,
        end: Annotated[str | None, Query(pattern=DATE)] = None,
    ) -> dict[str, Any]:
        check(period, market, models, start, end)
        return analysis.series(prov, period, market, models, start, end)

    @app.get("/api/scores")
    def get_scores(
        period: str, market: str, models: Annotated[list[str] | None, Query(max_length=12)] = None,
        start: Annotated[str | None, Query(pattern=DATE)] = None,
        end: Annotated[str | None, Query(pattern=DATE)] = None,
    ) -> dict[str, Any]:
        check(period, market, models, start, end)
        return analysis.scores(prov, period, market, models, start, end)

    @app.get("/api/compare")
    def get_compare(
        period: str, market: str, model_a: str, model_b: str,
        start: Annotated[str | None, Query(pattern=DATE)] = None,
        end: Annotated[str | None, Query(pattern=DATE)] = None,
        block: Annotated[int, Query(ge=1, le=60)] = 10,
        draws: Annotated[int, Query(ge=199, le=MAX_DRAWS)] = 3999,
        hac_lags: Annotated[int, Query(ge=0, le=60)] = 10,
    ) -> dict[str, Any]:
        check(period, market, [model_a, model_b], start, end)
        return analysis.compare(prov, period, market, model_a, model_b, start, end, block, draws, hac_lags)

    @app.get("/api/contrasts")
    def get_contrasts(
        model_a: str, model_b: str,
        block: Annotated[int, Query(ge=1, le=60)] = 10,
        draws: Annotated[int, Query(ge=199, le=MAX_DRAWS)] = 3999,
    ) -> dict[str, Any]:
        check(models=[model_a, model_b])
        return analysis.contrast_grid(prov, model_a, model_b, block, draws)

    @app.get("/api/backtest")
    def get_backtest(
        period: str, market: str, model: str,
        start: Annotated[str | None, Query(pattern=DATE)] = None,
        end: Annotated[str | None, Query(pattern=DATE)] = None,
        window: Annotated[int, Query(ge=20, le=500)] = 60,
    ) -> dict[str, Any]:
        check(period, market, [model], start, end)
        return analysis.backtest(prov, period, market, model, start, end, window)

    @app.post("/api/lab/example")
    def post_lab_example(params: LabParams) -> dict[str, Any]:
        try:
            return analysis.lab_example(theory.TwoStateExample(**params.model_dump()))
        except ValueError as exc:  # documented domain errors of the hypothetical example
            raise HTTPException(422, str(exc)) from exc

    @app.get("/api/lab/identification")
    def get_lab_identification(period: str, market: str) -> dict[str, Any]:
        check(period, market)
        return analysis.lab_identification(prov, period, market)

    @app.get("/api/export.csv")
    def get_export(
        period: str, market: str, models: Annotated[list[str], Query(min_length=1, max_length=8)],
        start: Annotated[str | None, Query(pattern=DATE)] = None,
        end: Annotated[str | None, Query(pattern=DATE)] = None,
    ) -> StreamingResponse:
        check(period, market, models, start, end)
        df = analysis.export_frame(prov, period, market, models, start, end)
        df.insert(0, "data_mode", prov.mode.value)
        buf = io.StringIO()
        df.to_csv(buf, index=False, float_format="%.10g")
        name = f"beyondvix_{prov.mode.value}_{market}_{period}.csv".replace(" ", "_")
        return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                                 headers={"Content-Disposition": f'attachment; filename="{name}"',
                                          "X-BeyondVIX-Mode": prov.mode.value,
                                          "X-BeyondVIX-Units": "log-return percentage points",
                                          "X-BeyondVIX-Redistribution": "synthetic" if prov.mode == DataMode.SYNTHETIC
                                          else "local research data: do not redistribute"})

    @app.get("/api/evidence")
    def get_evidence() -> dict[str, Any]:
        def ver(pkg: str) -> str | None:
            try:
                return metadata.version(pkg)
            except metadata.PackageNotFoundError:
                return None

        return {
            "mode": prov.mode.value,
            "provenance": analysis.meta(prov)["provenance"],
            "run_metadata": {
                "beyondvix": __version__, "python": sys.version.split()[0], "platform": platform.platform(),
                "numpy": np.__version__, "pandas": ver("pandas"), "scipy": ver("scipy"),
                "fastapi": ver("fastapi"), "server_started_utc": started,
            },
            "manifest_verification_available": prov.mode == DataMode.RESEARCH,
        }

    @app.post("/api/evidence/verify-manifest")
    def post_verify_manifest() -> dict[str, Any]:
        if prov.mode != DataMode.RESEARCH:
            raise HTTPException(409, "Manifest verification applies to the local research archive only.")
        res = prov.verify_manifest()
        res["checked_utc"] = datetime.now(UTC).isoformat(timespec="seconds")
        return res

    store: dict[str, Any] = {}

    def evidence_store() -> Any:
        from .evidence import EvidenceStore, EvidenceUnavailableError

        if prov.mode != DataMode.RESEARCH:
            raise HTTPException(409, "The Research Evidence Explorer needs local research mode.")
        if "s" not in store:
            try:
                store["s"] = EvidenceStore.from_env(prov)
            except EvidenceUnavailableError as exc:
                raise HTTPException(409, str(exc)) from exc
        return store["s"]

    @app.get("/api/research/catalog")
    def get_research_catalog() -> dict[str, Any]:
        return evidence_store().summary()

    @app.get("/api/research/component/{cid}")
    def get_research_component(cid: Annotated[str, Path_(pattern=r"^[A-Za-z0-9._-]{1,32}$")]) -> dict[str, Any]:
        try:
            return evidence_store().component(cid)
        except KeyError as exc:
            raise HTTPException(404, "unknown component") from exc

    @app.get("/api/research/table/{cid}/{index}")
    def get_research_table(
        cid: Annotated[str, Path_(pattern=r"^[A-Za-z0-9._-]{1,32}$")],
        index: Annotated[int, Path_(ge=0, le=99)],
        limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    ) -> dict[str, Any]:
        try:
            return evidence_store().table(cid, index, limit)
        except KeyError as exc:
            raise HTTPException(404, "unknown component or output") from exc

    @app.get("/api/research/reproduced/{cid}/{task}/{index}")
    def get_research_reproduced(
        cid: Annotated[str, Path_(pattern=r"^[A-Za-z0-9._-]{1,32}$")],
        task: Annotated[str, Path_(pattern=r"^[a-z0-9-]{1,40}$")],
        index: Annotated[int, Path_(ge=0, le=999)],
        limit: Annotated[int, Query(ge=1, le=1000)] = 200,
    ) -> dict[str, Any]:
        try:
            return evidence_store().reproduced(cid, task, index, limit)
        except KeyError as exc:
            raise HTTPException(404, "no reproduced table for this request") from exc

    @app.get("/vendor/plotly.min.js", include_in_schema=False)
    def plotly_js() -> FileResponse:
        import plotly

        path = Path(plotly.__file__).parent / "package_data" / "plotly.min.js"
        return FileResponse(path, media_type="application/javascript",
                            headers={"Cache-Control": "public, max-age=86400"})

    @app.get("/", include_in_schema=False)
    def index() -> FileResponse:
        return FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-cache"})

    app.mount("/static", StaticFiles(directory=STATIC), name="static")
    return app
