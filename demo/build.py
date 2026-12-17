"""Build the static online demo of BeyondVIX (synthetic mode only) for GitHub Pages.

The site serves the unmodified interface (src/beyondvix/static) and answers its /api/ requests in the
browser.
  * Default views are precomputed here by sending each request through the real FastAPI app
    (demo/engine.py). This includes every period and market at default settings.
  * Every other request runs the same app in a Web Worker on Pyodide (CPython compiled to WebAssembly)
    with the BeyondVIX wheel built from this checkout.
No research data is involved: the provider is forced to synthetic mode.

Usage:
    python demo/build.py --pyodide-dir /path/to/extracted/pyodide --out _site

--pyodide-dir is the `pyodide/` folder of an extracted full Pyodide release (pyodide-<ver>.tar.bz2).
Only the runtime core and the packages BeyondVIX needs are copied.
"""
from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

ROOT = Path(__file__).resolve().parents[1]
DEMO = ROOT / "demo"
STATIC = ROOT / "src" / "beyondvix" / "static"
REPO_URL = "https://github.com/haasadiii/beyondvix"

# Top-level Pyodide packages; their dependencies are resolved from pyodide-lock.json.
PY_PACKAGES = ["numpy", "scipy", "pandas", "fastapi", "pydantic"]
PYODIDE_CORE = ["pyodide.mjs", "pyodide.asm.mjs", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"]

sys.path.insert(0, str(DEMO))
from engine import handle  # noqa: E402  (same handler the browser uses)


# ------------------------------------------------------------------ request keys (mirrored in shim.js)
def _num(x: float) -> str:
    """Number formatting identical to JavaScript's String(x) for ordinary values."""
    x = float(x)
    return str(int(x)) if x.is_integer() and abs(x) < 1e21 else repr(x)


def _canon(v: Any) -> Any:
    if isinstance(v, bool) or v is None or isinstance(v, str):
        return v
    if isinstance(v, int | float):
        return _num(v)
    if isinstance(v, list):
        return [_canon(x) for x in v]
    if isinstance(v, dict):
        return [[k, _canon(v[k])] for k in sorted(v)]
    raise TypeError(type(v))


def request_key(method: str, path: str, pairs: list[tuple[str, str]], body: Any = None) -> str:
    """Canonical request key: parameters sorted by name (stable), JSON body with sorted keys."""
    ordered = [[k, v] for k, v in sorted(pairs, key=lambda kv: kv[0])]
    return json.dumps([method, path, ordered, None if body is None else _canon(body)],
                      separators=(",", ":"), ensure_ascii=False)


def _pairs(params: dict[str, Any]) -> list[tuple[str, str]]:
    out: list[tuple[str, str]] = []
    for k, v in params.items():
        for x in v if isinstance(v, list) else [v]:
            out.append((k, str(x)))
    return out


# ------------------------------------------------------------------ default views (mirror app.js defaults)
LAB_DEFAULT: dict[str, float] = {
    "sigma_low": 1, "sigma_high": 2, "p_high": 0.5, "k_q1": 1.5, "k_s1": 1.5, "k_q0": 1, "k_s0": 1,
}
LAB_PRESETS: list[dict[str, float]] = [
    {"k_q1": 1, "k_s1": 1, "k_q0": 1, "k_s0": 1},
    {"sigma_low": 1, "sigma_high": 2, "p_high": 0.5, "k_q1": 1.5, "k_s1": 1.5, "k_q0": 1, "k_s0": 1},
    {"k_q1": 1.15, "k_s1": 1.15, "k_q0": 1, "k_s0": 1},
    {"k_q1": 1.3, "k_s1": 1.25, "k_q0": 0.85, "k_s0": 0.9},
]


def default_requests(meta: dict[str, Any]) -> list[tuple[str, str, dict[str, Any], Any]]:
    rich, base = meta["primary_pair"]["rich"], meta["primary_pair"]["baseline"]
    dash_models = [m["id"] for m in meta["models"] if m["id"] in (rich, base)]
    reqs: list[tuple[str, str, dict[str, Any], Any]] = [
        ("GET", "/api/contrasts", {"model_a": rich, "model_b": base, "draws": 999}, None),
        ("GET", "/api/contrasts", {"model_a": rich, "model_b": base, "block": 10, "draws": 3999}, None),
    ]
    for p in meta["periods"]:
        for m in meta["markets"]:
            per, mk = p["id"], m["id"]
            dates: dict[str, Any] = {"start": p["start"], "end": p["end"]}
            pair: dict[str, Any] = {"model_a": rich, "model_b": base, "block": 10, "draws": 3999}
            reqs += [
                ("GET", "/api/series", {"period": per, "market": mk, "models": dash_models, **dates}, None),
                ("GET", "/api/scores", {"period": per, "market": mk, **dates}, None),
                ("GET", "/api/compare", {**pair, "market": mk, "period": per}, None),
                ("GET", "/api/lab/identification", {"period": per, "market": mk}, None),
                ("GET", "/api/backtest", {"model": base, "market": mk, "period": per, "window": 60}, None),
            ]
    reqs.append(("POST", "/api/lab/example", {}, LAB_DEFAULT))
    reqs += [("POST", "/api/lab/example", {}, {**LAB_DEFAULT, **preset}) for preset in LAB_PRESETS]
    return reqs


def precompute(out: Path) -> int:
    pre = out / "precomputed"
    pre.mkdir(parents=True)
    index: dict[str, dict[str, Any]] = {}

    def run(method: str, path: str, params: dict[str, Any], body: Any) -> bytes:
        pairs = _pairs(params)
        url = path + ("?" + urlencode(pairs) if pairs else "")
        status, ctype, _, data = asyncio.run(handle(method, url, json.dumps(body).encode() if body is not None else b""))
        if status != 200:
            raise SystemExit(f"precompute failed: {method} {url} -> {status} {data[:200]!r}")
        key = request_key(method, path, pairs, body)
        if key not in index:
            name = f"r{len(index):03d}.json"
            (pre / name).write_bytes(data)
            index[key] = {"file": name, "status": status, "type": ctype}
        return data

    meta = json.loads(run("GET", "/api/meta", {}, None))
    for method, path, params, body in default_requests(meta):
        run(method, path, params, body)
    (pre / "index.json").write_text(json.dumps(index, ensure_ascii=False, separators=(",", ":")))
    return len(index)


# ------------------------------------------------------------------ assets
def copy_pyodide(src: Path, out: Path) -> tuple[str, list[str]]:
    lock = json.loads((src / "pyodide-lock.json").read_text())
    pk = {k.lower().replace("_", "-"): v for k, v in lock["packages"].items()}
    need: set[str] = set()
    stack = list(PY_PACKAGES)
    while stack:
        name = stack.pop().lower().replace("_", "-")
        if name not in need:
            need.add(name)
            stack += pk[name].get("depends", [])
    dst = out / "pyodide"
    dst.mkdir(parents=True)
    for f in PYODIDE_CORE + [pk[n]["file_name"] for n in sorted(need)]:
        shutil.copy2(src / f, dst / f)
    version = json.loads((src / "package.json").read_text())["version"]
    return f"{version} (Python {lock['info']['python']})", sorted(need)


def build_wheel(out: Path) -> str:
    dst = out / "engine"
    dst.mkdir(parents=True)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run([sys.executable, "-m", "pip", "wheel", str(ROOT), "--no-deps", "-q", "-w", tmp], check=True)
        (whl,) = Path(tmp).glob("beyondvix-*.whl")
        shutil.copy2(whl, dst / whl.name)
        return whl.name


def write_index(out: Path) -> None:
    html = (STATIC / "index.html").read_text()
    head = ('<meta name="description" content="BeyondVIX online demonstration: evaluation of one-day 5% VaR and '
            'Expected Shortfall forecasts on synthetic data, computed in the browser.">\n'
            '<link rel="stylesheet" href="static/styles.css">\n'
            '<link rel="stylesheet" href="demo/demo.css">\n'
            '<script src="demo/shim.js"></script>')
    bar = (
        '<body>\n<div class="demo-bar" role="note"><span>'
        "<b>Online demo on synthetic data.</b> "
        '<span class="demo-long">Default views are precomputed. Other settings are computed in your browser: the '
        "BeyondVIX Python code runs on Pyodide, a WebAssembly build of Python. Nothing you enter is sent to a "
        "server. </span>"
        '<span id="demo-engine" class="demo-engine" data-state="idle">Engine starting soon</span> · '
        f'<a href="{REPO_URL}" rel="noopener">Source on GitHub</a></span></div>'
    )
    for old, new in [
        ('<link rel="stylesheet" href="/static/styles.css">', head),
        ("<body>", bar),
    ]:
        if html.count(old) != 1:
            raise SystemExit(f"index.html changed; cannot find exactly one {old!r}")
        html = html.replace(old, new)
    # Root-relative asset paths become relative, because the site is served from a subdirectory.
    html = html.replace('="/static/', '="static/').replace('="/vendor/', '="vendor/')
    if '="/static/' in html or '="/vendor/' in html or "plotly.min.js" not in html:
        raise SystemExit("index.html asset paths could not be rewritten")
    (out / "index.html").write_text(html)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pyodide-dir", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=ROOT / "_site")
    a = ap.parse_args()
    out: Path = a.out
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)

    shutil.copytree(STATIC, out / "static", ignore=shutil.ignore_patterns("index.html"))
    import plotly

    (out / "vendor").mkdir()
    shutil.copy2(Path(plotly.__file__).parent / "package_data" / "plotly.min.js", out / "vendor" / "plotly.min.js")
    (out / "demo").mkdir()
    for f in ("shim.js", "worker.js", "demo.css", "engine.py"):
        shutil.copy2(DEMO / f, out / "demo" / f)
    write_index(out)

    version, packages = copy_pyodide(a.pyodide_dir, out)
    wheel = build_wheel(out)
    (out / "engine" / "manifest.json").write_text(json.dumps(
        {"pyodide": version, "packages": packages, "wheel": wheel}, indent=1))
    n = precompute(out)
    (out / ".nojekyll").write_text("")
    size = sum(f.stat().st_size for f in out.rglob("*") if f.is_file()) / 2**20
    print(f"demo site: {out}  ({size:.1f} MB; Pyodide {version}; {len(packages)} packages; {n} precomputed responses)")


if __name__ == "__main__":
    main()
