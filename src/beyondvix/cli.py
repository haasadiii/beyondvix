"""Command-line interface.

    beyondvix serve [--mode synthetic|research] [--host 127.0.0.1] [--port 8000]
    beyondvix scores --period P --market M [--mode ...]
    beyondvix lab [--k-q1 1.5 --k-s1 1.5 ...]
    beyondvix parity --out DIR          (research mode: rescoring parity vs archived tables; local only)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any


def _provider(mode: str | None) -> Any:
    from .api import load_provider

    return load_provider(mode)


def cmd_serve(a: argparse.Namespace) -> int:
    import uvicorn

    if a.mode:
        os.environ["BEYONDVIX_MODE"] = a.mode
    from .api import create_app

    try:
        hosts = None if a.host in ("127.0.0.1", "localhost") else ["127.0.0.1", "localhost", a.host]
        app = create_app(allowed_hosts=hosts)
    except Exception as exc:  # surface configuration errors clearly, never fall back
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2
    if a.host not in ("127.0.0.1", "localhost"):
        print("WARNING: binding to a non-loopback interface exposes local data to your network.", file=sys.stderr)
    uvicorn.run(app, host=a.host, port=a.port, log_level="info")
    return 0


def cmd_scores(a: argparse.Namespace) -> int:
    from . import analysis

    p = _provider(a.mode)
    res = analysis.scores(p, a.period, a.market)
    print(f"mode={p.mode.value} period={a.period} market={a.market} n={res['n_common_dates']}")
    print(f"{'rank':>4} {'model':<34} {'meanFZ0':>9} {'pinball':>8} {'hits':>5} {'rate':>6}")
    for r in res["rows"]:
        print(f"{r['rank_fz0']:>4} {r['model']:<34} {r['mean_fz0']:>9.4f} {r['mean_pinball']:>8.4f} "
              f"{r['hits']:>5} {r['hit_rate']:>6.3f}")
    return 0


def cmd_lab(a: argparse.Namespace) -> int:
    from .theory import TwoStateExample, decompose_two_state

    r = decompose_two_state(TwoStateExample(a.sigma_low, a.sigma_high, a.p_high, a.k_q1, a.k_s1, a.k_q0, a.k_s0))
    print(json.dumps({"G": r.G, "E1": r.E1, "E0": r.E0, "delta_R": r.delta_R,
                      "rich_wins": r.rich_wins, "identity_residual": r.identity_residual}, indent=2))
    return 0


def cmd_parity(a: argparse.Namespace) -> int:
    from .parity import run_parity

    os.environ["BEYONDVIX_MODE"] = "research"
    rep = run_parity(_provider("research"), Path(a.out))
    print(json.dumps(rep["summary"], indent=2))
    return 0 if rep["summary"]["all_within_tolerance"] else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="beyondvix", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("serve", help="start the local web app")
    s.add_argument("--mode", choices=["synthetic", "research"])
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    s.set_defaults(func=cmd_serve)
    sc = sub.add_parser("scores", help="print the score table for one period/market")
    sc.add_argument("--mode", choices=["synthetic", "research"])
    sc.add_argument("--period", required=True)
    sc.add_argument("--market", required=True)
    sc.set_defaults(func=cmd_scores)
    lb = sub.add_parser("lab", help="exact two-state information-vs-model-risk example")
    for name, default in (("sigma-low", 1.0), ("sigma-high", 2.0), ("p-high", 0.5), ("k-q1", 1.0),
                          ("k-s1", 1.0), ("k-q0", 1.0), ("k-s0", 1.0)):
        lb.add_argument(f"--{name}", type=float, default=default)
    lb.set_defaults(func=cmd_lab)
    pa = sub.add_parser("parity", help="research parity report (local archive required; output stays local)")
    pa.add_argument("--out", required=True)
    pa.set_defaults(func=cmd_parity)
    a = ap.parse_args(argv)
    return int(a.func(a))


if __name__ == "__main__":
    raise SystemExit(main())
