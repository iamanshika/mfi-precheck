"""Passbook-only preprocessing arms against v1 on the same files.

    uv run python -m eval.whatif.splice [--json]

For each arm (a --docs passbook run in eval/results/), prints:
- the passbook table (metrics.passbook_reading) next to v1 Haiku on the same files;
- a spliced route estimate: v1 Haiku's other documents with the arm's passbook,
  re-decided offline. An estimate only: the other documents were not re-read
  with the arm's preprocessing, so the full v2 run is the real number.
- passbook cost per request (batch).
"""

from __future__ import annotations

import argparse
import statistics
from pathlib import Path

from eval import RESULTS_DIR, load_results, subsets
from eval.metrics import passbook_reading, render_passbooks
from eval.whatif import record
from eval.whatif.hybrid import HAIKU, splice
from rules.config import load_policy_config

ARMS = {
    "deskew only": "claude-haiku-5-5_batch_medium_hard_pb_deskew",
    "high-res only": "claude-haiku-5-5_batch_medium_hard_pb_hires",
    "high-res + deskew": "claude-haiku-5-5_batch_medium_hard_pb_hires_deskew",
}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m eval.whatif.splice", description=__doc__.splitlines()[0])
    p.add_argument("--json", action="store_true", help="record the numbers in eval/whatif/options.json")
    args = p.parse_args(argv)

    threshold = load_policy_config().confidence_threshold
    ids = subsets.get("medium_hard")
    H = {r.file_id: r for r in load_results(HAIKU) if r.file_id in ids}
    readings = {"v1 Haiku": passbook_reading(list(H.values()), threshold)}
    routes = {"v1 Haiku": splice(H, H, ids)}
    cost = {"v1 Haiku": statistics.fmean(float(d.cost_inr) for r in H.values() for d in r.documents
                                         if d.doc_type.value == "passbook")}
    for name, run in ARMS.items():
        run_dir = RESULTS_DIR / run
        A = {r.file_id: r for r in load_results(run_dir)} if run_dir.exists() else {}
        if not A:
            print(f"(no results yet for {name}: {run_dir})")
            continue
        readings[name] = passbook_reading(list(A.values()), threshold)
        routes[name] = splice(H, {**H, **A}, ids)
        cost[name] = statistics.fmean(float(r.cost_inr) for r in A.values())

    print(f"## Passbook monthly inflows, {len(ids)} medium and hard files\n")
    print(render_passbooks(readings))
    print("\n## Spliced route estimate (v1 Haiku's other documents + this passbook; offline)\n")
    print("| Arm | Route accuracy | Escalation | ₹ per passbook request (batch) |\n|---|---|---|---|")
    for name, s in routes.items():
        print(f"| {name} | {s['route_correct']}/{s['files']} | {s['escalated']}/{s['files']} | {cost[name]:.3f} |")
    if args.json:
        record("passbook_arms", {
            "files": ids, "runs": {n: ARMS.get(n, HAIKU.name) for n in readings},
            "passbook_reading": readings,
            "spliced_routes": {n: {k: v for k, v in s.items() if k != "routes"} for n, s in routes.items()},
            "inr_per_passbook_request": {n: round(c, 3) for n, c in cost.items()},
        })


if __name__ == "__main__":
    main()
