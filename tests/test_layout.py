import json

import pytest

from beyondvix.providers.layout import REQUIRED, Layout, LayoutError, layout_path


def _write(tmp_path, members):
    p = tmp_path / "layout.json"
    p.write_text(json.dumps({"members": members}), encoding="utf-8")
    return p


def _full():
    return {k: {"container": "a.zip", "member": f"d/{k}.csv"} for k in REQUIRED}


def test_missing_layout_file_fails_clearly(tmp_path):
    with pytest.raises(LayoutError, match="BEYONDVIX_RESEARCH_LAYOUT"):
        Layout.from_file(tmp_path / "nope.json")


def test_layout_requires_all_application_inputs(tmp_path):
    m = _full()
    m.pop("fhs_forecasts")
    with pytest.raises(LayoutError, match="fhs_forecasts"):
        Layout.from_file(_write(tmp_path, m))


@pytest.mark.parametrize("bad", ["../outside.csv", "/abs/path.csv"])
def test_layout_rejects_paths_escaping_the_research_root(tmp_path, bad):
    m = _full()
    m["manifest"] = {"container": None, "member": bad}
    with pytest.raises(LayoutError, match="relative"):
        Layout.from_file(_write(tmp_path, m))


def test_layout_lookup_and_default_location(tmp_path, monkeypatch):
    lay = Layout.from_file(_write(tmp_path, _full()))
    assert lay["manifest"].label() == "a.zip!d/manifest.csv"
    assert "regenerated_scores" not in lay
    with pytest.raises(LayoutError):
        lay["regenerated_scores"]
    monkeypatch.delenv("BEYONDVIX_RESEARCH_LAYOUT", raising=False)
    root = tmp_path / "research"
    root.mkdir()
    assert layout_path(root) == tmp_path.resolve() / "research_layout.json"


def test_research_mode_without_layout_raises(tmp_path, monkeypatch):
    from beyondvix.providers.research import LocalResearchProvider, ResearchSourceError

    root = tmp_path / "research"
    root.mkdir()
    monkeypatch.delenv("BEYONDVIX_RESEARCH_ZIP", raising=False)
    monkeypatch.setenv("BEYONDVIX_RESEARCH_DIR", str(root))
    monkeypatch.setenv("BEYONDVIX_RESEARCH_LAYOUT", str(tmp_path / "missing.json"))
    with pytest.raises(ResearchSourceError, match="layout"):
        LocalResearchProvider()
