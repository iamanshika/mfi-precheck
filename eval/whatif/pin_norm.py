"""PIN look-alike normalisation, measured on its own: v2's extractions re-decided offline.

    uv run python -m eval.whatif.pin_norm [--json]

The stored v2 decisions were made before agent.crosscheck.pin_code read
look-alike letters in a PIN as digits (S→5, O→0, I/l→1, B→8). Re-deciding the
same extractions with the current code isolates that change from deskew. Found
on eval data (SYN-F033's "S91035" in v2), so the effect is measured on the same
files that suggested it.
"""

from __future__ import annotations

import argparse

from agent.crosscheck import pin_code
from agent.schemas import DocType
from eval import RESULTS_DIR, load_results
from eval.calibration import reroute
from eval.metrics import SHORT, expected_route
from eval.whatif import record, route_stats
from rules.config import load_policy_config

V2 = RESULTS_DIR / "claude-haiku-5-5_batch_all_v2"


def _addr(r, doc):
    d = r.extraction.documents.get(doc)
    f = d.fields.get("address") if d else None
    return str(f.value) if f is not None and f.value else ""


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m eval.whatif.pin_norm", description=__doc__.splitlines()[0])
    p.add_argument("--json", action="store_true", help="record the numbers in eval/whatif/options.json")
    args = p.parse_args(argv)
    cfg = load_policy_config()
    results = sorted(load_results(V2), key=lambda r: r.file_id)
    before = {r.file_id: r.decision.route for r in results}
    after = {r.file_id: reroute(r, cfg) for r in results}
    normalised = []
    for r in results:  # addresses whose PIN is only found thanks to the normalisation
        for doc in (DocType.APPLICATION_FORM, DocType.ADDRESS_PROOF):
            a = _addr(r, doc)
            if a and pin_code(a) and pin_code(a) not in a:
                normalised.append({"file_id": r.file_id, "doc": doc.value, "pin": pin_code(a)})
    changed = [{"file_id": f, "v2": SHORT[before[f]], "v2_pin": SHORT[after[f]], "expected": SHORT[expected_route(f)]}
               for f in before if before[f] is not after[f]]
    out = {"run": V2.name, "before": route_stats(before), "after": route_stats(after),
           "addresses_normalised": normalised, "routes_changed": changed}
    for name in ("before", "after"):
        s = out[name]
        print(f"{name}: route accuracy {s['route_correct']}/{s['files']}, escalation {s['escalated']}/{s['files']}")
    print(f"addresses whose PIN is read only after normalisation: {len(normalised)} {normalised}")
    print(f"routes changed: {changed or 'none'}")
    if args.json:
        record("pin_normalisation", out)


if __name__ == "__main__":
    main()
