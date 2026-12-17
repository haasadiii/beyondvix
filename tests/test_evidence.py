"""Evidence explorer: verdict derivation, catalog access control and API gating (synthetic fixtures only)."""

from __future__ import annotations

import io
import json
import zipfile
from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from beyondvix.api import create_app
from beyondvix.evidence import EvidenceStore, EvidenceUnavailableError, verdict


def _cmp(abs_d: float, rel_d: float | None = None, **kw: Any) -> dict[str, Any]:
    c = {"table": "t.csv", "status": "numeric_comparison", "rows_new": 3, "rows_archived": 3,
         "text_columns_equal": True, "max_abs_diff": {"x": abs_d}}
    if rel_d is not None:
        c["max_rel_diff"] = {"x": rel_d}
    c.update(kw)
    return c


def test_verdict_exact_drift_incomplete() -> None:
    assert verdict({"exit_code": 0, "comparisons": [_cmp(0.0)]})["verdict"] == "exact"
    # large absolute difference on a large value is still exact in relative terms
    assert verdict({"exit_code": 0, "comparisons": [_cmp(7e-9, 1e-12)]})["verdict"] == "exact"
    v = verdict({"exit_code": 0, "comparisons": [_cmp(0.3, 0.1)]})
    assert v["verdict"] == "numerical_drift" and v["tables"][0]["max_rel_diff"] == 0.1
    assert verdict({"exit_code": 1, "comparisons": []})["verdict"] == "incomplete"
    assert verdict({"exit_code": 0, "comparisons": [_cmp(0.0, rows_new=2)]})["verdict"] == "incomplete"


class _Src:
    def __init__(self, root: Path) -> None:
        self.root = root

    def inner(self, container: str) -> zipfile.ZipFile:
        return zipfile.ZipFile(self.root / container)

    def exists(self, member: str) -> bool:
        return (self.root / member).is_file()

    def read_csv(self, container: str | None, member: str) -> pd.DataFrame:
        if container:
            with self.inner(container) as z:
                return pd.read_csv(io.BytesIO(z.read(member)))
        return pd.read_csv(self.root / member)


class _Prov:
    def __init__(self, root: Path) -> None:
        self.src = _Src(root)


@pytest.fixture
def store(tmp_path: Path) -> EvidenceStore:
    with zipfile.ZipFile(tmp_path / "a.zip", "w") as z:
        z.writestr("dir/out.csv", "k,v\na,1.5\nb,2.5\n")
    (tmp_path / "plain.csv").write_text("k,v\nz,9\n", encoding="utf-8")
    cat = {"title": "test", "components": [
        {"id": "C1", "title": "One", "category": "Cat", "versions": "V1", "method": "m", "sources": [],
         "archived_outputs": [{"container": "a.zip", "member": "dir/out.csv", "label": "L1"},
                              {"container": None, "member": "plain.csv", "label": "L2"},
                              {"container": "a.zip", "member": "dir/missing.csv", "label": "L3"}],
         "engine_tasks": ["t1", "t2"], "beyondvix": [], "coverage": "executable", "flags": ["exploratory"],
         "execution_labels": ["archived"], "rationale": "r", "caveats": []}]}
    (tmp_path / "cat.json").write_text(json.dumps(cat), encoding="utf-8")
    runs = tmp_path / "runs"
    for name, comps in [("20260101T000000Z_t1", [_cmp(1.0, 1.0)]), ("20260102T000000Z_t1", [_cmp(0.0)])]:
        (runs / name).mkdir(parents=True)
        (runs / name / "run.json").write_text(json.dumps({"exit_code": 0, "comparisons": comps}), encoding="utf-8")
    (runs / "20260102T000000Z_t1" / "conclusion_check.json").write_text(json.dumps({"total_flips": 1, "tables": [
        {"table": "t.csv", "p_columns": {"p": {"decisions_flipped_at_5pct": 1,
                                               "flipped_rows": [{"archived": 0.9, "new": 0.04}]},
                                         "holm": {"decisions_flipped_at_5pct": 0}}}]}), encoding="utf-8")
    latest = runs / "20260102T000000Z_t1"
    (latest / "x").mkdir()
    (latest / "x" / "t.csv").write_text("k,v\na,1.5\n", encoding="utf-8")
    meta = json.loads((latest / "run.json").read_text(encoding="utf-8"))
    meta["comparisons"].append({**_cmp(0.0), "table": "../../../cat.csv"})
    (latest / "run.json").write_text(json.dumps(meta), encoding="utf-8")
    (tmp_path / "cat.csv").write_text("secret\n1\n", encoding="utf-8")
    return EvidenceStore(_Prov(tmp_path), tmp_path / "cat.json", runs)


def test_store_uses_latest_run_and_marks_missing(store: EvidenceStore) -> None:
    s = store.summary()
    assert s["components"][0]["reproduction"] == ["exact", "not_run"]
    c = store.component("C1")
    assert c["reproduction"][0]["run_id"] == "20260102T000000Z_t1"
    cc = c["reproduction"][0]["conclusion_check"]
    assert cc["p_value_columns"] == 2 and cc["decisions_flipped"] == 1 and cc["flipped"][0]["column"] == "p"
    assert [a["available"] for a in c["archived_outputs"]] == [True, True, False]


def test_store_tables_only_from_catalog(store: EvidenceStore) -> None:
    t = store.table("C1", 0)
    assert t["execution"] == "archived" and t["rows"] == 2 and t["columns"] == ["k", "v"]
    assert store.table("C1", 1)["records"] == [{"k": "z", "v": 9}]
    with pytest.raises(KeyError):
        store.table("C1", 5)
    with pytest.raises(KeyError):
        store.table("NOPE", 0)


def test_from_env_requires_catalog(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.delenv("BEYONDVIX_EVIDENCE_CATALOG", raising=False)
    with pytest.raises(EvidenceUnavailableError):
        EvidenceStore.from_env(_Prov(tmp_path))


def test_api_research_endpoints_refuse_synthetic_mode() -> None:
    c = TestClient(create_app(allowed_hosts=["testserver"]))
    assert c.get("/api/research/catalog").status_code == 409
    assert c.get("/api/research/component/C1").status_code == 409
    assert c.get("/api/research/component/..%2Fetc").status_code in (404, 409, 422)


def test_reproduced_tables_stay_inside_run(store: EvidenceStore) -> None:
    t = store.reproduced("C1", "t1", 0)
    assert t["execution"] == "new_execution" and t["records"] == [{"k": "a", "v": 1.5}]
    with pytest.raises(KeyError):
        store.reproduced("C1", "t1", 1)          # path outside the run directory is never read
    with pytest.raises(KeyError):
        store.reproduced("C1", "other", 0)       # task not declared for the component
