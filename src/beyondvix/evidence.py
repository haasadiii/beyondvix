"""Research Evidence Explorer: catalog of research components, archived outputs and reproduction runs.

Local research mode only. Three inputs, all outside this repository:

  * an evidence catalog (JSON, ``BEYONDVIX_EVIDENCE_CATALOG``) describing every research component:
    method, original source files, archived outputs, coverage status and scientific flags;
  * the read-only research archive (via the research provider) for archived output tables;
  * a directory of reproduction runs (``BEYONDVIX_RESEARCH_RUNS``) written by the local research engine,
    each with a ``run.json`` comparing newly executed original code against archived outputs.

The reproduction verdict is *derived* from run.json at request time (never typed by hand):
  exact          every compared table matched (rows, keys, labels) and max |a - b| / max(1, |a|) <= 1e-9
  numerical_drift rows/keys/labels matched but some value differs by more (max abs and relative reported)
  incomplete     the run failed, an expected output is missing or rows do not match
Only paths declared in the catalog can be read; requests cannot name arbitrary files.
"""

from __future__ import annotations

import json
import math
import os
from pathlib import Path
from typing import Any

EXACT_TOL = 1e-9

COVERAGE_LEVELS = {
    "integrated": "Implemented in BeyondVIX and verified against the archived original output.",
    "executable": "Original code runs unmodified in the local research engine; output compared with the archive.",
    "archived": "Archived original output shown verbatim; not re-executed here (reason given).",
    "superseded": "Replaced by a later version of the research; kept for traceability.",
    "excluded": "Intentionally not integrated (reason given).",
}
FLAGS = {
    "primary": "Part of the frozen primary design.",
    "exploratory": "Exploratory: designed after earlier results were examined.",
    "post_holdout": "Run after the 2026 holdout outcomes were known.",
    "sensitivity": "Sensitivity analysis; not a primary result.",
    "failed_inference": "Inference failed or is invalid (e.g. size distortion, failed runs); not evidence.",
    "superseded": "Superseded by a later version.",
    "r_required": "Official implementation requires R and pinned R packages.",
}


class EvidenceUnavailableError(RuntimeError):
    pass


def _finite(x: Any) -> bool:
    return isinstance(x, (int, float)) and not (isinstance(x, float) and math.isnan(x))


def verdict(run: dict[str, Any]) -> dict[str, Any]:
    """Classify a reproduction run from its own comparison records."""
    if run.get("exit_code") != 0:
        return {"verdict": "incomplete", "reason": f"exit code {run.get('exit_code')}"}
    comps = [c for c in run.get("comparisons") or [] if c.get("status") != "not_rewritten"]
    if run.get("comparison_error") or not comps:
        return {"verdict": "incomplete", "reason": run.get("comparison_error") or "no comparable outputs"}
    worst, drift_tables, problems = 0.0, [], []
    for c in comps:
        st = c.get("status")
        if st == "byte_identical":
            continue
        if st in ("missing_output",):
            problems.append(f"{c['table']}: missing output")
            continue
        if st == "new_file_no_archived_counterpart":
            continue
        rows_ok = c.get("rows_new") == c.get("rows_archived") and not c.get("only_archived") and not c.get("only_new")
        if not rows_ok or c.get("text_columns_equal") is False:
            problems.append(f"{c['table']}: rows or labels differ")
            continue
        absd = [v for v in (c.get("max_abs_diff") or {}).values() if _finite(v)]
        reld = [v for v in (c.get("max_rel_diff") or {}).values() if _finite(v)]
        m = max(absd) if absd else 0.0
        r = max(reld) if reld else m
        worst = max(worst, m)
        if r > EXACT_TOL:
            drift_tables.append({"table": c["table"], "max_abs_diff": m, "max_rel_diff": r})
    if problems:
        return {"verdict": "incomplete", "reason": "; ".join(problems), "max_abs_diff": worst}
    if drift_tables:
        return {"verdict": "numerical_drift", "max_abs_diff": worst, "tables": drift_tables}
    return {"verdict": "exact", "max_abs_diff": worst}


def _conclusion_summary(path: Path) -> dict[str, Any] | None:
    """Summary of the engine's 5%-decision check for a run (conclusion_check.json), if present."""
    if not path.is_file():
        return None
    raw = json.loads(path.read_text(encoding="utf-8"))
    cols = [(t["table"], k, v) for t in raw.get("tables", []) for k, v in t.get("p_columns", {}).items()]
    return {"p_value_columns": len(cols), "decisions_flipped": raw.get("total_flips", 0),
            "flipped": [{"table": t, "column": k, "rows": v.get("flipped_rows", [])}
                        for t, k, v in cols if v.get("decisions_flipped_at_5pct")]}


def _reproduced_file(run: Path, table: str) -> Path | None:
    """Locate the CSV a run wrote for a compared table name, strictly inside the run directory."""
    if not table.endswith(".csv"):
        return None                      # keyed comparisons (e.g. "forecasts_vs_v6") are not single files
    name = table.split("!")[-1]
    cands = [run / "x" / name, run / "out" / name, run / "out" / Path(name).name]
    if "/" in name:
        cands.append(run / "out" / name.split("/", 1)[1])
    for c in cands:
        c = c.resolve()
        if run in c.parents and c.is_file():
            return c
    hits = [p for sub in ("out", "work") if (run / sub).is_dir() for p in (run / sub).rglob(Path(name).name)]
    return hits[0].resolve() if len(hits) == 1 else None


class EvidenceStore:
    def __init__(self, provider: Any, catalog_path: Path, runs_dir: Path | None) -> None:
        self.provider = provider
        self.catalog_path = catalog_path
        self.runs_dir = runs_dir
        raw = json.loads(catalog_path.read_text(encoding="utf-8"))
        self.meta = {k: v for k, v in raw.items() if k != "components"}
        self.components: list[dict[str, Any]] = raw["components"]
        self.by_id = {c["id"]: c for c in self.components}
        if len(self.by_id) != len(self.components):
            raise ValueError("duplicate component ids in evidence catalog")

    @classmethod
    def from_env(cls, provider: Any) -> EvidenceStore:
        cat = os.environ.get("BEYONDVIX_EVIDENCE_CATALOG")
        if not cat or not Path(cat).is_file():
            raise EvidenceUnavailableError("Evidence catalog not configured (set BEYONDVIX_EVIDENCE_CATALOG).")
        runs = os.environ.get("BEYONDVIX_RESEARCH_RUNS")
        return cls(provider, Path(cat), Path(runs) if runs and Path(runs).is_dir() else None)

    # -------------------------------------------------------------- runs
    def latest_run(self, task: str) -> dict[str, Any] | None:
        if self.runs_dir is None:
            return None
        cands = sorted(p for p in self.runs_dir.glob(f"*_{task}") if (p / "run.json").is_file())
        if not cands:
            return None
        run = json.loads((cands[-1] / "run.json").read_text(encoding="utf-8"))
        env = run.get("environment") or {}
        return {
            "task": task, "run_id": cands[-1].name, "started_utc": run.get("started_utc"),
            "exit_code": run.get("exit_code"), "wall_seconds": run.get("wall_seconds"),
            "python": (env.get("python") or "").split(" ")[0], "packages": {k: v for k, v in env.items() if k != "python"},
            "host": run.get("host"), "execution_label": run.get("execution_label"),
            "path_patch": (run.get("prepare") or {}).get("substitutions"),
            "r_versions": (run.get("prepare") or {}).get("r_versions"),   # "R esback esreg" for R tasks
            "comparisons": run.get("comparisons") or [], **verdict(run),
            "review_note": (self.meta.get("reproduction_notes") or {}).get(task),
            "conclusion_check": _conclusion_summary(cands[-1] / "conclusion_check.json"),
        }

    def _reproduction(self, comp: dict[str, Any]) -> list[dict[str, Any]]:
        out = []
        for t in comp.get("engine_tasks") or []:
            r = self.latest_run(t)
            out.append(r if r is not None else {"task": t, "verdict": "not_run"})
        return out

    # -------------------------------------------------------------- views
    def summary(self) -> dict[str, Any]:
        rows = []
        for c in self.components:
            rep = self._reproduction(c)
            rows.append({
                "id": c["id"], "title": c["title"], "category": c["category"], "versions": c.get("versions"),
                "coverage": c["coverage"], "flags": c.get("flags", []), "execution_labels": c.get("execution_labels", []),
                "n_archived": len(c.get("archived_outputs") or []),
                "reproduction": sorted({r["verdict"] for r in rep}) if rep else [],
            })
        return {"meta": self.meta, "coverage_levels": COVERAGE_LEVELS, "flags": FLAGS, "components": rows,
                "runs_configured": self.runs_dir is not None}

    def component(self, cid: str) -> dict[str, Any]:
        if cid not in self.by_id:
            raise KeyError(cid)
        c = dict(self.by_id[cid])
        c["reproduction"] = self._reproduction(c)
        c["archived_outputs"] = [
            {**a, "index": i, "available": self._exists(a)} for i, a in enumerate(c.get("archived_outputs") or [])
        ]
        return c

    def _exists(self, a: dict[str, Any]) -> bool:
        src = self.provider.src
        try:
            if a.get("container"):
                return a["member"] in src.inner(a["container"]).namelist()
            return bool(src.exists(a["member"]))
        except Exception:
            return False

    def reproduced(self, cid: str, task: str, index: int, limit: int = 200) -> dict[str, Any]:
        """A table written by a local re-execution run, for a comparison recorded in its run.json.

        Only files that the run's own comparison records name can be read, and only inside that run directory.
        """
        if cid not in self.by_id or task not in (self.by_id[cid].get("engine_tasks") or []) or self.runs_dir is None:
            raise KeyError(cid)
        cands = sorted(p for p in self.runs_dir.glob(f"*_{task}") if (p / "run.json").is_file())
        if not cands:
            raise KeyError(task)
        run = cands[-1].resolve()
        comps = json.loads((run / "run.json").read_text(encoding="utf-8")).get("comparisons") or []
        if not (0 <= index < len(comps)):
            raise KeyError(f"{task}#{index}")
        f = _reproduced_file(run, str(comps[index].get("table", "")))
        if f is None:
            raise KeyError("reproduced file not available")
        import pandas as pd

        df = pd.read_csv(f)
        head = df.head(limit)
        return {"component": cid, "task": task, "run_id": run.name, "table": comps[index].get("table"),
                "execution": "new_execution", "rows": len(df), "shown": len(head), "columns": [str(c) for c in df.columns],
                "records": json.loads(head.to_json(orient="records", double_precision=10))}

    def table(self, cid: str, index: int, limit: int = 200) -> dict[str, Any]:
        if cid not in self.by_id:
            raise KeyError(cid)
        outs = self.by_id[cid].get("archived_outputs") or []
        if not (0 <= index < len(outs)):
            raise KeyError(f"{cid}#{index}")
        a = outs[index]
        df = self.provider.src.read_csv(a.get("container"), a["member"])
        head = df.head(limit)
        records = json.loads(head.to_json(orient="records", double_precision=10))
        source = f"{a.get('container') or ''}!{a['member']}".lstrip("!")
        return {"component": cid, "label": a.get("label"), "source": source, "execution": "archived",
                "rows": len(df), "shown": len(head), "columns": list(df.columns), "records": records}
