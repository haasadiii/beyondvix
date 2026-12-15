"""Research parity: compare BeyondVIX's independent rescoring with archived research tables.

Runs only against a locally held archive (research mode). Output is written to a local directory
that must stay out of version control (it contains research-derived numbers).

Checks
  1. Aggregate scores (n, mean FZ0, mean pinball, hits, hit rate) for every period x market x model
     vs the archived regenerated score table. Deterministic: tolerance 1e-9.
  2. Kupiec and Christoffersen conditional-coverage p-values vs the archived comparison tables
     (core models). Deterministic given identical conventions: tolerance 1e-6; deviations reported.
  3. Primary paired mean differences vs archived bootstrap tables (deterministic, 1e-9), and new
     bootstrap CI / p-values vs archived ones (Monte Carlo: different draws, reported, not asserted).
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from . import analysis, metrics

TOL_DET = 1e-9
TOL_P = 1e-6


def _recompute_scores(panel: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for (period, market, model), g in panel.groupby(["period", "market", "model"]):
        s = metrics.score_summary(g.return_pct, g.q_pct, g.es_pct)
        cov = metrics.christoffersen_lr(metrics.hits(g.sort_values("date").return_pct, g.sort_values("date").q_pct))
        rows.append({"period": period, "market": market, "model": model, **s,
                     "kupiec_p": cov.p_uc, "cc_p": cov.p_cc})
    return pd.DataFrame(rows)


def run_parity(provider: Any, out: Path) -> dict[str, Any]:
    out.mkdir(parents=True, exist_ok=True)
    tables = provider.archived_tables()
    new = _recompute_scores(provider.panel)
    report: dict[str, Any] = {"generated_utc": datetime.now(UTC).isoformat(timespec="seconds"), "checks": {}}

    # 1. aggregate scores
    ref = tables.get("regenerated_scores")
    if ref is not None:
        key = ["period", "market", "model"]
        m = new.merge(ref.astype({"period": str}), on=key, suffixes=("_new", "_arch"), how="outer", indicator=True)
        unmatched = int((m["_merge"] != "both").sum())
        both = m[m["_merge"] == "both"]
        devs = {c: float(np.max(np.abs(both[f"{c}_new"] - both[f"{c}_arch"]))) for c in
                ("n", "mean_fz0", "mean_pinball", "hits", "hit_rate")}
        ok = unmatched == 0 and all(v <= TOL_DET for v in devs.values())
        both[key + [f"{c}_{s}" for c in ("mean_fz0", "hits") for s in ("new", "arch")]].to_csv(
            out / "parity_scores.csv", index=False)
        report["checks"]["aggregate_scores"] = {"rows": len(both), "unmatched": unmatched, "max_abs_dev": devs,
                                                "tolerance": TOL_DET, "pass": ok}

    # 2. coverage p-values
    cov_rows = []
    for period, name in (("2019-2025", "historical_comparison"), ("2026", "holdout_comparison")):
        t = tables.get(name)
        if t is None:
            continue
        t = t[["market", "model", "kupiec_p", "conditional_coverage_p"]].rename(
            columns={"kupiec_p": "kupiec_arch", "conditional_coverage_p": "cc_arch"}).assign(period=period)
        mm = new.rename(columns={"kupiec_p": "kupiec_new", "cc_p": "cc_new"}).merge(
            t, on=["period", "market", "model"], how="inner")
        cov_rows.extend(mm[["period", "market", "model", "kupiec_new", "kupiec_arch", "cc_new", "cc_arch"]]
                        .to_dict("records"))
    if cov_rows:
        cdf = pd.DataFrame(cov_rows)
        cdf.to_csv(out / "parity_coverage.csv", index=False)
        dk = float(np.nanmax(np.abs(cdf["kupiec_new"] - cdf["kupiec_arch"])))
        dc = float(np.nanmax(np.abs(cdf["cc_new"].astype(float) - cdf["cc_arch"])))
        report["checks"]["coverage_pvalues"] = {
            "rows": len(cdf), "max_abs_dev_kupiec": dk, "max_abs_dev_cc": dc, "tolerance": TOL_P,
            "pass": dk <= TOL_P and dc <= TOL_P,
        }

    # 3. primary contrasts
    rich, base = provider.primary_pair
    arch = analysis.archived_primary_contrasts(provider) or []
    prim = []
    for a in arch:
        c = analysis.compare(provider, a["period"], a["market"], rich, base, block=10, draws=3999)
        b = c["bootstrap"]
        prim.append({"period": a["period"], "market": a["market"], "mean_new": c["mean_diff_fz0"],
                     "mean_arch": a["mean_diff"], "ci_lo_new": b["ci_lower"], "ci_lo_arch": a["ci_lower"],
                     "ci_hi_new": b["ci_upper"], "ci_hi_arch": a["ci_upper"], "p_new": b["p_centered"],
                     "p_arch": a["p"]})
    if prim:
        pdf = pd.DataFrame(prim)
        pdf.to_csv(out / "parity_primary.csv", index=False)
        dm = float(np.max(np.abs(pdf.mean_new - pdf.mean_arch)))
        report["checks"]["primary_means"] = {"rows": len(pdf), "max_abs_dev": dm, "tolerance": TOL_DET,
                                             "pass": dm <= TOL_DET}
        report["checks"]["primary_bootstrap_mc"] = {
            "rows": len(pdf),
            "max_abs_dev_ci": float(max(np.max(np.abs(pdf.ci_lo_new - pdf.ci_lo_arch)),
                                        np.max(np.abs(pdf.ci_hi_new - pdf.ci_hi_arch)))),
            "max_abs_dev_p": float(np.max(np.abs(pdf.p_new - pdf.p_arch))),
            "note": "Monte Carlo comparison with different random draws; reported, not asserted.",
        }

    det = [v["pass"] for k, v in report["checks"].items() if "pass" in v]
    report["summary"] = {k: v.get("pass", "reported") for k, v in report["checks"].items()}
    report["summary"]["all_within_tolerance"] = bool(det) and all(det)
    (out / "parity_report.json").write_text(json.dumps(report, indent=2))
    return report
