"""What-if (c): Sonnet reads the passbook, Haiku the other documents; with and without (d).

    uv run python -m eval.whatif.hybrid [--haiku DIR] [--sonnet DIR] [--json]

Offline: both models' stored extractions on the Sonnet file set are combined
and re-decided. Cost per file is Haiku's cost with its passbook request
swapped for the other run's passbook request (batch prices, as run).
"""

from __future__ import annotations

import argparse
from decimal import Decimal
from functools import partial
from pathlib import Path

import agent.crosscheck as cc
from agent.orchestrator import RunResult, decide, load_file
from agent.schemas import DocType
from eval import RESULTS_DIR, load_results
from eval.calibration import revive
from eval.whatif import realign, record, route_stats
from rules.config import load_policy_config

HAIKU = RESULTS_DIR / "claude-haiku-5-5_batch_all"
SONNET = RESULTS_DIR / "claude-sonnet-5-5_batch_subset40"


def doc_cost(r: RunResult, doc: DocType) -> Decimal:
    return sum((d.cost_inr for d in r.documents if d.doc_type == doc), Decimal(0))


def splice(base: dict[str, RunResult], passbooks: dict[str, RunResult], ids: list[str],
           realign_too: bool = False) -> dict:
    """Re-decide `ids` with base's extractions, the passbook taken from `passbooks`."""
    cfg = load_policy_config()
    if realign_too:
        cc.passbook_inflows = partial(realign.realigned, verify=True)
    try:
        routes, inr = {}, Decimal(0)
        for f in ids:
            ext = revive(base[f].extraction)
            src = passbooks[f]
            if DocType.PASSBOOK in src.extraction.documents:
                ext.documents[DocType.PASSBOOK] = revive(src.extraction).documents[DocType.PASSBOOK]
            routes[f] = decide(load_file(f), ext, cfg).route
            inr += base[f].cost_inr - doc_cost(base[f], DocType.PASSBOOK) + doc_cost(src, DocType.PASSBOOK)
    finally:
        cc.passbook_inflows = realign.production_inflows
    return {**route_stats(routes), "inr_per_file": round(float(inr) / len(ids), 3), "routes": {
        f: r.value for f, r in routes.items()}}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m eval.whatif.hybrid", description=__doc__.splitlines()[0])
    p.add_argument("--haiku", type=Path, default=HAIKU)
    p.add_argument("--sonnet", type=Path, default=SONNET)
    p.add_argument("--json", action="store_true", help="record the numbers in eval/whatif/options.json")
    args = p.parse_args(argv)

    H = {r.file_id: r for r in load_results(args.haiku)}
    S = {r.file_id: r for r in load_results(args.sonnet)}
    ids = sorted(S)
    rows = {
        "haiku_as_run": splice(H, H, ids),
        "haiku_plus_d": splice(H, H, ids, realign_too=True),
        "c_sonnet_passbook": splice(H, S, ids),
        "c_plus_d": splice(H, S, ids, realign_too=True),
        "sonnet_all_documents": {**route_stats({f: S[f].decision.route for f in ids}),
                                 "inr_per_file": round(sum(float(S[f].cost_inr) for f in ids) / len(ids), 3)},
    }
    for name, s in rows.items():
        print(f"{name:22s} route accuracy {s['route_correct']}/{s['files']}, "
              f"escalation {s['escalated']}/{s['files']}, ₹/file {s['inr_per_file']:.3f} (batch)")
    if args.json:
        record("c_hybrid", {"haiku_run": args.haiku.name, "sonnet_run": args.sonnet.name, "files": ids,
                            **{k: {kk: vv for kk, vv in v.items() if kk != "routes"} for k, v in rows.items()}})


if __name__ == "__main__":
    main()
