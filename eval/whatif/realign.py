"""What-if (d): re-pair dates with amounts when the particulars show the rows are one off.

    uv run python -m eval.whatif.realign eval/results/claude-haiku-5-5_batch_all [--no-verify] [--json]

On hard scans the model pairs one row's date and particulars with the next
row's amounts. The particulars say which column an amount belongs in (BY CASH,
UPI/CR... are deposits; ATM, UPI/DR... are withdrawals), so a shift of +-1 row
that makes every row agree is taken. With verification (the default), a series
whose rows agree and whose balances reconcile passes at confidence 0.9 instead
of the model's own score.

NOT SHIPPED in v2. It was designed on the same eval data it is scored on, so
its numbers are optimistic, and it depends on the generator's small fixed set
of particulars (real passbooks vary far more).
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from functools import partial
from pathlib import Path

import agent.crosscheck as cc
from agent.extract_models import parse_date
from agent.schemas import DocType, ExtractedField
from eval import label, load_results
from eval.calibration import reroute, revive, value_matches
from eval.whatif import record, route_stats
from rules.config import load_policy_config

DEP = ("BY ", "UPI/CR", "NEFT/CR", "DAIRY")
WDL = ("UPI/DR", "ATM", "CASH WDL", "SMS")
VERIFIED = 0.9
MIN_AGREEMENT = 0.8

production_inflows = cc.passbook_inflows


def direction(particulars: str | None) -> str | None:
    p = (particulars or "").upper()
    if any(p.startswith(k) for k in WDL):
        return "wdl"
    if any(p.startswith(k) for k in DEP):
        return "dep"
    return None


def side(row: dict) -> str | None:
    if row.get("deposit") and not row.get("withdrawal"):
        return "dep"
    if row.get("withdrawal") and not row.get("deposit"):
        return "wdl"
    return None


def agreement(entries: list[dict], s: int) -> tuple[int, int]:
    """(agree, disagree) when the amounts of row i are paired with the particulars of row i - s."""
    ok = bad = 0
    for i, r in enumerate(entries):
        j = i - s
        if not 0 <= j < len(entries):
            continue
        a, b = direction(entries[j]["particulars"]), side(r)
        if a and b:
            ok += a == b
            bad += a != b
    return ok, bad


def reconciles(txns: ExtractedField) -> bool:
    bal = None
    for r in txns.value:
        if r["kind"] == "opening_balance":
            bal = r["balance"]
            continue
        if r.get("balance") is None:
            return False
        if bal is not None and bal + (r.get("deposit") or 0) - (r.get("withdrawal") or 0) != r["balance"]:
            return False
        bal = r["balance"]
    return True


def realigned(doc, verify: bool = True) -> ExtractedField | None:
    base = production_inflows(doc)
    txns = doc.fields.get("transactions")
    if base is None or txns is None or not txns.value:
        return base
    entries = [r for r in txns.value if r["kind"] != "opening_balance"]
    if verify and base.value and reconciles(txns):
        ok, bad = agreement(entries, 0)
        if bad == 0 and base.confidence > 0 and ok >= MIN_AGREEMENT * len(entries):
            return base.model_copy(update={"confidence": max(base.confidence, VERIFIED)})
    scores = {s: agreement(entries, s) for s in (-1, 0, 1)}
    if scores[0][1] == 0:
        return base  # rows agree as read
    best = [s for s in (-1, 1) if scores[s][1] == 0 and scores[s][0] >= MIN_AGREEMENT * len(entries)]
    if len(best) != 1:
        return base
    s = best[0]
    by_month = defaultdict(int)
    for i, r in enumerate(entries):
        j = i - s
        on = parse_date(entries[j]["date"]) if 0 <= j < len(entries) else None
        if r.get("deposit"):
            if on is None:
                return base  # a deposit still has no date: leave it to the reviewer
            by_month[(on.year, on.month)] += r["deposit"]
    conf = max(VERIFIED, txns.confidence) if verify and reconciles(txns) else txns.confidence
    return ExtractedField(value=[by_month[m] for m in sorted(by_month)], confidence=conf,
                          source_doc=DocType.PASSBOOK, source_hint=f"realigned dates by {s:+d} row")


def passbook_states(results, inflows, threshold: float) -> Counter:
    """(difficulty, right/WRONG, pass/held) for each passbook under `inflows`."""
    tab = Counter()
    for r in results:
        lb = label(r.file_id)
        if "passbook" not in lb["documents_present"] or DocType.PASSBOOK not in r.extraction.documents:
            continue
        f = inflows(revive(r.extraction).documents[DocType.PASSBOOK])
        if f is None or f.value is None:
            tab[(lb["difficulty"], "none", "held")] += 1
            continue
        ok = value_matches("monthly_inflows", f.value, lb["true_fields"]["passbook"]["monthly_inflows"])
        tab[(lb["difficulty"], "right" if ok else "WRONG", "pass" if f.confidence >= threshold else "held")] += 1
    return tab


def evaluate(run_dir: Path, verify: bool = True) -> dict:
    cfg = load_policy_config()
    results = sorted(load_results(run_dir), key=lambda r: r.file_id)
    fn = partial(realigned, verify=verify)
    before_pb = passbook_states(results, production_inflows, cfg.confidence_threshold)
    after_pb = passbook_states(results, fn, cfg.confidence_threshold)
    before = {r.file_id: r.decision.route for r in results}
    cc.passbook_inflows = fn
    try:
        after = {r.file_id: reroute(r, cfg) for r in results}
    finally:
        cc.passbook_inflows = production_inflows
    return {"run": run_dir.name, "verify": verify,
            "passbooks": sum(before_pb.values()),
            "right_and_passing": {"before": sum(v for (_, ok, g), v in before_pb.items() if ok == "right" and g == "pass"),
                                  "after": sum(v for (_, ok, g), v in after_pb.items() if ok == "right" and g == "pass")},
            "wrong_and_passing": {"before": sum(v for (_, ok, g), v in before_pb.items() if ok == "WRONG" and g == "pass"),
                                  "after": sum(v for (_, ok, g), v in after_pb.items() if ok == "WRONG" and g == "pass")},
            "before": route_stats(before), "after": route_stats(after)}


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m eval.whatif.realign", description=__doc__.splitlines()[0])
    p.add_argument("run_dirs", type=Path, nargs="+")
    p.add_argument("--no-verify", action="store_true", help="realign only; keep the model's confidence")
    p.add_argument("--json", action="store_true", help="record the numbers in eval/whatif/options.json")
    args = p.parse_args(argv)
    out = {}
    for run_dir in args.run_dirs:
        o = out[run_dir.name] = evaluate(run_dir, verify=not args.no_verify)
        print(f"{run_dir.name} (verify={o['verify']}): {o['passbooks']} passbooks")
        for k in ("right_and_passing", "wrong_and_passing"):
            print(f"  {k.replace('_', ' ')}: {o[k]['before']} -> {o[k]['after']}")
        for name in ("before", "after"):
            s = o[name]
            print(f"  {name}: route accuracy {s['route_correct']}/{s['files']}, escalation {s['escalated']}/{s['files']}")
    if args.json:
        record("d_realign" if not args.no_verify else "d_realign_no_verify", out)


if __name__ == "__main__":
    main()
