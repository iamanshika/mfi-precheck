"""What-if (a): derive deposits from balance changes, with the amount columns as a cross-check.

    uv run python -m eval.whatif.balance eval/results/claude-haiku-5-5_batch_all [--json]

Rule per row i after the opening balance, with net_i = bal_i - bal_{i-1},
stated_i = deposit_i - withdrawal_i and err_i = net_i - stated_i:
- err_i == 0: the row agrees.
- isolated mismatch (rows i-1 and i+1 agree, i-1 is not the opening balance):
  the amount was misread, so amount := |net_i| in the column that was filled.
- adjacent pair with err_i == -err_{i+1}: bal_i was misread; amounts are kept.
- anything else (first or last entry, unreadable balance or date, longer runs):
  unresolved, confidence 0 as in production.

Result on v1 Haiku: no effect, because in nearly every wrong passbook the
amounts and balances already add up; the rows are misaligned, not misread.
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from pathlib import Path

import agent.crosscheck as cc
from agent.extract_models import parse_date
from agent.schemas import DocType, ExtractedField
from eval import label, load_results
from eval.calibration import reroute, revive, value_matches
from eval.whatif import record, route_stats
from rules.config import load_policy_config

production_inflows = cc.passbook_inflows


def repaired_inflows(doc):
    txns = doc.fields.get("transactions")
    if txns is None or not txns.value:
        return None
    rows = [dict(r) for r in txns.value]
    open_i = next((i for i, r in enumerate(rows) if r["kind"] == "opening_balance"), None)
    entries = [i for i, r in enumerate(rows) if r["kind"] != "opening_balance"]
    problems, repairs = [], []

    def stated(r):
        return (r.get("deposit") or 0) - (r.get("withdrawal") or 0)

    err = {}
    prev = rows[open_i]["balance"] if open_i is not None else None
    for i in entries:
        b = rows[i].get("balance")
        # As in production: an unreadable opening balance is not a problem, an unreadable row balance is.
        err[i] = None if b is None else 0 if prev is None else (b - prev) - stated(rows[i])
        prev = b
    k = 0
    while k < len(entries):
        i = entries[k]
        e = err[i]
        if e == 0:
            k += 1
            continue
        nxt = entries[k + 1] if k + 1 < len(entries) else None
        prv_ok = k == 0 or err[entries[k - 1]] == 0
        if e is None:
            problems.append(f"row {i + 1}: balance unreadable")
            k += 1
            continue
        if nxt is not None and err[nxt] is not None and err[nxt] == -e:
            repairs.append(f"row {i + 1}: balance misread, amounts kept")
            k += 2
            continue
        isolated = prv_ok and k > 0 and nxt is not None and err[nxt] == 0
        r = rows[i]
        net = stated(r) + e
        if isolated and r.get("deposit") and not r.get("withdrawal") and net > 0:
            repairs.append(f"row {i + 1}: deposit {r['deposit']} -> {net} from balance change")
            r["deposit"] = net
        elif isolated and r.get("withdrawal") and not r.get("deposit") and net < 0:
            repairs.append(f"row {i + 1}: withdrawal {r['withdrawal']} -> {-net} from balance change")
            r["withdrawal"] = -net
        else:
            problems.append(f"row {i + 1}: unresolved mismatch {e:+d}")
        k += 1

    by_month = defaultdict(int)
    for i in entries:
        r = rows[i]
        on = parse_date(r.get("date"))
        if on is None:
            if r.get("deposit"):
                problems.append(f"row {i + 1}: deposit with an unreadable date")
            continue
        by_month[(on.year, on.month)] += r.get("deposit") or 0
    months = sorted(by_month)
    return ExtractedField(
        value=[by_month[m] for m in months] or None,
        confidence=0.0 if problems or not months else txns.confidence,
        source_doc=DocType.PASSBOOK,
        source_hint="repaired: " + "; ".join(repairs) + (" | unresolved: " + "; ".join(problems) if problems else ""),
    )


def _arithmetic(rows: list[dict]) -> tuple[int, int]:
    """(rows whose readable balance disagrees with the previous one plus the amounts,
    rows with an unreadable balance)."""
    bad = blank = 0
    prev = None
    for x in rows:
        b = x.get("balance")
        if x["kind"] != "opening_balance":
            if b is None:
                blank += 1
            elif prev is not None and prev + (x.get("deposit") or 0) - (x.get("withdrawal") or 0) != b:
                bad += 1
        prev = b
    return bad, blank


def wrong_series_arithmetic(results) -> dict:
    """For wrong passbook series: how many add up wherever the balance is readable,
    and how many of those still have a blank balance (which fails reconciliation)."""
    out = {"wrong_series": 0, "arithmetic_adds_up": 0, "adds_up_but_a_balance_blank": 0}
    for r in results:
        lb = label(r.file_id)
        doc = r.extraction.documents.get(DocType.PASSBOOK)
        if doc is None or "passbook" not in lb["documents_present"]:
            continue
        f = production_inflows(revive(r.extraction).documents[DocType.PASSBOOK])
        if f is None or f.value is None or value_matches("monthly_inflows", f.value,
                                                         lb["true_fields"]["passbook"]["monthly_inflows"]):
            continue
        out["wrong_series"] += 1
        txns = doc.fields.get("transactions")
        bad, blank = _arithmetic(txns.value) if txns and txns.value else (1, 0)
        out["arithmetic_adds_up"] += bad == 0
        out["adds_up_but_a_balance_blank"] += bad == 0 and blank > 0
    return out


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m eval.whatif.balance", description=__doc__.splitlines()[0])
    p.add_argument("run_dir", type=Path)
    p.add_argument("--json", action="store_true", help="record the numbers in eval/whatif/options.json")
    args = p.parse_args(argv)

    cfg = load_policy_config()
    results = sorted(load_results(args.run_dir), key=lambda r: r.file_id)
    before = {r.file_id: r.decision.route for r in results}
    cc.passbook_inflows = repaired_inflows
    try:
        after = {r.file_id: reroute(r, cfg) for r in results}
    finally:
        cc.passbook_inflows = production_inflows
    arith = wrong_series_arithmetic(results)
    out = {"run": args.run_dir.name, "before": route_stats(before), "after": route_stats(after),
           "routes_changed": sorted(f for f in before if before[f] is not after[f]), **arith}
    for name in ("before", "after"):
        s = out[name]
        print(f"{name}: route accuracy {s['route_correct']}/{s['files']}, escalation {s['escalated']}/{s['files']}")
    print(f"wrong passbook series: {arith['wrong_series']}; amounts and balances add up wherever the balance "
          f"is readable: {arith['arithmetic_adds_up']} (of which a balance is blank: "
          f"{arith['adds_up_but_a_balance_blank']})")
    if args.json:
        record("a_balance_derived", out)


if __name__ == "__main__":
    main()
