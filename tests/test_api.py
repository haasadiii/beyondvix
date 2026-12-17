import pytest
from fastapi.testclient import TestClient

from beyondvix.api import create_app


@pytest.fixture(scope="module")
def client(synth):
    return TestClient(create_app(synth, allowed_hosts=["testserver"]))


def test_meta_and_banner_fields(client):
    m = client.get("/api/meta").json()
    assert m["mode"] == "synthetic" and m["decomposition_identifiable"] is True
    assert {p["status"] for p in m["periods"]} == {"synthetic"}


def test_scores_ranking(client):
    r = client.get("/api/scores", params={"period": "SYN-historical", "market": "SYN-A"}).json()
    fz = [row["mean_fz0"] for row in r["rows"]]
    assert fz == sorted(fz) and r["execution"] == "rescoring"


def test_series_hits_consistent(client):
    r = client.get("/api/series", params={"period": "SYN-holdout", "market": "SYN-B",
                                          "models": ["Baseline EWMA"]}).json()
    d = r["models"]["Baseline EWMA"]
    assert d["hits"] == [int(y < q) for y, q in zip(r["returns"], d["q"], strict=True)]
    assert all(e <= q < 0 for q, e in zip(d["q"], d["e"], strict=True))


def test_compare_sign_convention(client):
    p = {"period": "SYN-historical", "market": "SYN-A", "model_a": "Signal-augmented",
         "model_b": "Baseline EWMA", "draws": 199}
    a = client.get("/api/compare", params=p).json()
    b = client.get("/api/compare", params={**p, "model_a": p["model_b"], "model_b": p["model_a"]}).json()
    assert a["mean_diff_fz0"] == pytest.approx(-b["mean_diff_fz0"])


def test_compare_same_model_rejected(client):
    r = client.get("/api/compare", params={"period": "SYN-historical", "market": "SYN-A",
                                           "model_a": "Baseline EWMA", "model_b": "Baseline EWMA"})
    assert r.status_code == 422


@pytest.mark.parametrize("params", [
    {"period": "nope", "market": "SYN-A"},
    {"period": "SYN-historical", "market": "SPX"},
    {"period": "SYN-historical", "market": "SYN-A", "start": "2101-1-1"},
    {"period": "SYN-historical", "market": "SYN-A", "models": ["../etc"]},
])
def test_invalid_inputs_422(client, params):
    assert client.get("/api/scores", params=params).status_code == 422


def test_date_range_without_data_is_clear_error(client):
    r = client.get("/api/scores", params={"period": "SYN-historical", "market": "SYN-A", "start": "2001-01-01",
                                          "end": "2001-02-01"})
    assert r.status_code == 422 and "no data" in r.json()["detail"]


def test_contrasts_holm_family(client):
    params = {"model_a": "Signal-augmented", "model_b": "Baseline EWMA", "draws": 199}
    r = client.get("/api/contrasts", params=params).json()
    assert len(r["rows"]) == 6 and all(row["holm_boot"] >= row["p_boot"] for row in r["rows"])
    assert "archived" not in r  # synthetic mode has no archived tables


def test_backtest(client):
    params = {"period": "SYN-holdout", "market": "SYN-C", "model": "Historical simulation"}
    r = client.get("/api/backtest", params=params).json()
    assert r["coverage"]["n"] == 229 and any("Short sample" in w for w in r["warnings"])


def test_lab_example_and_validation(client):
    r = client.post("/api/lab/example", json={"k_q1": 1.5, "k_s1": 1.5}).json()
    assert r["result"]["G"] == pytest.approx(0.18931, abs=5e-6)
    assert client.post("/api/lab/example", json={"p_high": 1.5}).status_code == 422
    assert client.post("/api/lab/example", json={"k_q1": 2.0, "k_s1": 0.5}).status_code == 422


def test_identification_synthetic_has_truth(client):
    r = client.get("/api/lab/identification", params={"period": "SYN-historical", "market": "SYN-A"}).json()
    assert r["identifiable"] and r["truth"]["G"] > 0




def test_manifest_verification_refused_in_synthetic(client):
    assert client.post("/api/evidence/verify-manifest").status_code == 409


def test_static_and_vendor(client):
    assert client.get("/").status_code == 200
    assert client.get("/vendor/plotly.min.js").status_code == 200
    assert client.get("/static/../api.py").status_code in (400, 404)


def test_research_mode_fails_clearly_without_source(monkeypatch):
    from beyondvix.api import load_provider
    from beyondvix.providers.research import ResearchSourceError

    monkeypatch.delenv("BEYONDVIX_RESEARCH_ZIP", raising=False)
    monkeypatch.delenv("BEYONDVIX_RESEARCH_DIR", raising=False)
    with pytest.raises(ResearchSourceError, match="No synthetic fallback"):
        load_provider("research")


def test_unknown_mode_rejected():
    from beyondvix.api import load_provider

    with pytest.raises(ValueError):
        load_provider("live")


def test_foreign_host_rejected(synth):
    c = TestClient(create_app(synth))  # default: loopback only
    assert c.get("/api/meta", headers={"Host": "attacker.example"}).status_code == 400
    assert c.get("/api/meta", headers={"Host": "127.0.0.1:8000"}).status_code == 200


@pytest.mark.parametrize("params,msg", [
    ({"start": "2104-13-45"}, "valid calendar date"),
    ({"start": "2102-06-01", "end": "2102-01-01"}, "after end"),
    ({"models": ["Baseline EWMA", "Baseline EWMA"]}, "duplicate"),
])
def test_stricter_validation(client, params, msg):
    r = client.get("/api/scores", params={"period": "SYN-historical", "market": "SYN-A", **params})
    assert r.status_code == 422 and msg in r.json()["detail"]


def test_block_longer_than_sample_is_422(client):
    p = {"period": "SYN-holdout", "market": "SYN-A", "model_a": "Signal-augmented", "model_b": "Baseline EWMA",
         "start": "2110-09-01", "end": "2110-09-30", "block": 60, "draws": 199}
    r = client.get("/api/compare", params=p)
    assert r.status_code == 422


def test_draws_capped(client):
    p = {"period": "SYN-holdout", "market": "SYN-A", "model_a": "Signal-augmented", "model_b": "Baseline EWMA",
         "draws": 9999}
    assert client.get("/api/compare", params=p).status_code == 422


def test_lab_sigma_order_validated(client):
    assert client.post("/api/lab/example", json={"sigma_low": 3, "sigma_high": 1}).status_code == 422


def test_export_has_mode_column_and_headers(client):
    r = client.get("/api/export.csv", params={"period": "SYN-holdout", "market": "SYN-A", "models": ["Baseline EWMA"]})
    assert r.text.startswith("data_mode,date,return_pct") and r.headers["X-BeyondVIX-Mode"] == "synthetic"


def test_backtest_includes_conditional_calibration_and_exact_coverage(client):
    params = {"period": "SYN-historical", "market": "SYN-A", "model": "Baseline EWMA"}
    r = client.get("/api/backtest", params=params).json()
    names = [c["test"] for c in r["conditional_calibration"]]
    assert names == ["DQ", "DES"] and all(0 <= c["p_value"] <= 1 for c in r["conditional_calibration"])
    ec = r["exact_coverage"]
    assert ec["ci_lower"] <= ec["rate"] <= ec["ci_upper"]


def test_compare_includes_alternative_scores_and_combination_tests(client):
    p = {"period": "SYN-historical", "market": "SYN-A", "model_a": "Signal-augmented",
         "model_b": "Baseline EWMA", "draws": 199}
    a = client.get("/api/compare", params=p).json()
    assert [x["shape"] for x in a["alternative_scores"]] == [0.5, 1.0, 1.5]
    assert a["alternative_scores"][1]["mean_diff"] == pytest.approx(a["mean_diff_fz0"])
    assert {c["endpoint"] for c in a["combination_tests"]} == {"Signal-augmented", "Baseline EWMA"}
    assert all(len(c["fixed_weights"]) == 3 for c in a["combination_tests"])
