"""Metrics over saved RunResults and ground-truth labels. Pure code, no API.

    python -m eval.metrics eval/results/<run_name> [--files subset40]

Every rate is reported as {k, n, pct} so small denominators stay visible.
A defect counts as caught when the file carries a flag with that code;
LOW_CONF flags are not defect hits and are counted on their own.
"""

from __future__ import annotations

import argparse
import statistics
import sys
from decimal import Decimal
from pathlib import Path

from agent.cost import load_pricing, request_cost_usd, to_inr
from agent.orchestrator import RunResult
from agent.extract_models import parse_date
from agent.schemas import DocType, Route, Severity
from eval import DEV_FILES, label, load_results, subsets
from eval.calibration import value_matches
from rules.config import load_policy_config

DEFECT_CODES = tuple(f"D{i}" for i in range(1, 12))
ROUTES = (Route.READY, Route.RETURN, Route.ESCALATE)
SHORT = {Route.READY: "READY", Route.RETURN: "RETURN", Route.ESCALATE: "ESCALATE"}
LOW_CONF = "LOW_CONF"


def ratio(k: int, n: int) -> dict:
    return {"k": k, "n": n, "pct": round(100 * k / n, 1) if n else None}


def fmt(r: dict) -> str:
    return f"{r['k']}/{r['n']} = {r['pct']}%" if r["n"] else "n/a (0 files)"


def expected_codes(file_id: str) -> set[str]:
    return {d["code"] for d in label(file_id)["defects"]}


def raised_codes(r: RunResult) -> set[str]:
    return {f.code for f in r.decision.flags if f.code != LOW_CONF}


def expected_route(file_id: str) -> Route:
    return Route(label(file_id)["expected_route"])


def low_conf_only_escalation(r: RunResult) -> bool:
    """Escalated, and every escalate-severity flag is a low-confidence one."""
    esc = [f for f in r.decision.flags if f.severity is Severity.ESCALATE]
    return r.decision.route is Route.ESCALATE and bool(esc) and all(f.code == LOW_CONF for f in esc)


def percentile(xs: list[float], q: int) -> float | None:
    if not xs:
        return None
    if len(xs) == 1:
        return xs[0]
    return statistics.quantiles(sorted(xs), n=100, method="inclusive")[q - 1]


def per_defect(results: list[RunResult]) -> dict[str, dict]:
    out = {}
    for code in DEFECT_CODES:
        has = [r for r in results if code in expected_codes(r.file_id)]
        flagged = [r for r in results if code in raised_codes(r)]
        tp = sum(code in raised_codes(r) for r in has)
        out[code] = {"recall": ratio(tp, len(has)),
                     "precision": ratio(sum(code in expected_codes(r.file_id) for r in flagged), len(flagged))}
    return out


def confusion(results: list[RunResult]) -> dict[str, dict[str, int]]:
    m = {SHORT[e]: {SHORT[p]: 0 for p in ROUTES} for e in ROUTES}
    for r in results:
        m[SHORT[expected_route(r.file_id)]][SHORT[r.decision.route]] += 1
    return m


def cost(results: list[RunResult], pricing: dict | None = None) -> dict:
    """₹ per file as run (batch discount applied for batch runs), plus what the
    same tokens would cost live."""
    pricing = pricing or load_pricing()
    inr = [float(r.cost_inr) for r in results]
    live = [float(to_inr(sum((request_cost_usd(d.usage, r.model, pricing) for d in r.documents), Decimal(0)),
                         pricing)) for r in results]
    return {
        "batch": all(r.batch for r in results) if results else None,
        "inr_per_file": {"mean": _round(statistics.fmean(inr) if inr else None), "median": _round(percentile(inr, 50)),
                         "p90": _round(percentile(inr, 90))},
        "inr_total": _round(sum(inr)),
        "usd_total": _round(float(sum((r.cost_usd for r in results), Decimal(0))), 4),
        "live_equivalent_inr_per_file_mean": _round(statistics.fmean(live) if live else None),
        "tokens_per_file_mean": {
            "input": round(statistics.fmean(r.usage.input_tokens for r in results)) if results else None,
            "output": round(statistics.fmean(r.usage.output_tokens for r in results)) if results else None,
        },
    }


def _round(x: float | None, nd: int = 3) -> float | None:
    return None if x is None else round(x, nd)


def latency(results: list[RunResult]) -> dict | None:
    """Live runs only: batch latency is queue time, not agent latency."""
    live = [r.latency_s for r in results if not r.batch]
    if not live:
        return None
    return {"n": len(live), "median_s": _round(percentile(live, 50), 1), "p90_s": _round(percentile(live, 90), 1),
            "max_s": _round(max(live), 1)}


def _low_conf_source(hint: str | None) -> str:
    """Passbook inflows get confidence 0 from code when the running balance
    doesn't reconcile (agent.crosscheck.passbook_inflows); everything else is
    the model's own confidence."""
    h = hint or ""
    return "balance reconciliation" if "does not reconcile" in h or "unreadable" in h else "model confidence"


def low_conf_rows(r: RunResult) -> list[dict]:
    """One row per field behind the file's LOW_CONF flags: confidence, where the
    low confidence came from, and whether the value was really wrong."""
    lb = label(r.file_id)
    rows = []
    for flag in r.decision.flags:
        if flag.code != LOW_CONF:
            continue
        for ev in flag.evidence:
            doc = r.extraction.documents.get(ev.source_doc)
            f = doc.fields.get(ev.field) if doc else None
            got = f.value if f is not None else None
            true = lb["true_fields"].get(str(ev.source_doc), {}).get(ev.field)
            rows.append({
                "file_id": r.file_id, "dev": r.file_id in DEV_FILES,
                "language": lb["language"], "difficulty": lb["difficulty"],
                "expected": SHORT[expected_route(r.file_id)],
                "trigger": f"{ev.source_doc}.{ev.field}",
                "confidence": None if f is None or got is None else f.confidence,
                "source": "not extracted" if got is None else _low_conf_source(f.source_hint),
                "value_wrong": None if true is None else not value_matches(ev.field, got, true),
            })
    return rows


def low_conf_breakdown(results: list[RunResult]) -> dict:
    """What triggered each low-confidence-only escalation, and was the field
    really wrong? One row per triggering field."""
    rows = [row for r in sorted(results, key=lambda r: r.file_id) if low_conf_only_escalation(r)
            for row in low_conf_rows(r)]

    def count(key) -> dict[str, int]:
        files: dict[str, set[str]] = {}
        for row in rows:
            files.setdefault(key(row), set()).add(row["file_id"])
        return {k: len(v) for k, v in sorted(files.items(), key=lambda kv: (-len(kv[1]), kv[0]))}

    return {
        "files": len({row["file_id"] for row in rows}),
        "rows": rows,
        "by_trigger": count(lambda x: x["trigger"]),
        "by_source": count(lambda x: x["source"]),
        "by_language_difficulty": count(lambda x: f"{x['language']}/{x['difficulty']}"),
        "by_expected_route": count(lambda x: x["expected"]),
        "value_wrong": ratio(sum(bool(x["value_wrong"]) for x in rows),
                             sum(x["value_wrong"] is not None for x in rows)),
    }


PASSBOOK_STATES = ("right", "right, held back by low confidence", "wrong, failed reconciliation",
                   "wrong, low model confidence", "wrong, passed unflagged", "not extracted")


def _inflows_with_dates_shifted(rows: list[dict], shift: int) -> list[int]:
    """Monthly deposits if each amount belonged to the date `shift` rows away."""
    dates = [r.get("date") for r in rows]
    dates = dates[shift:] + [None] * shift if shift >= 0 else [None] * -shift + dates[:shift]
    by_month: dict[tuple[int, int], int] = {}
    for r, d in zip(rows, dates):
        on = parse_date(d)
        if on is not None and r.get("deposit"):
            by_month[(on.year, on.month)] = by_month.get((on.year, on.month), 0) + r["deposit"]
    return [by_month[m] for m in sorted(by_month)]


def passbook_reading(results: list[RunResult], threshold: float) -> dict:
    """How each passbook's monthly inflows came out, by difficulty. Files whose
    passbook is missing (D1) are left out. `date_shift_explains` counts wrong
    series that come out exactly right when the dates are moved one row against
    the amounts: the row-misalignment signature."""
    out: dict[str, dict] = {}
    for r in results:
        lb = label(r.file_id)
        doc = r.extraction.documents.get(DocType.PASSBOOK)
        if "passbook" not in lb["documents_present"]:
            continue
        truth = lb["true_fields"]["passbook"]["monthly_inflows"]
        f = doc.fields.get("monthly_inflows") if doc else None
        if f is None or f.value is None:
            state = "not extracted"
        elif value_matches("monthly_inflows", f.value, truth):
            state = "right" if f.confidence >= threshold else "right, held back by low confidence"
        elif _low_conf_source(f.source_hint) == "balance reconciliation":
            state = "wrong, failed reconciliation"
        elif f.confidence < threshold:
            state = "wrong, low model confidence"
        else:
            state = "wrong, passed unflagged"
        d = out.setdefault(lb["difficulty"], {"passbooks": 0, **{s: 0 for s in PASSBOOK_STATES},
                                              "failed_reconciliation": 0, "date_shift_explains": 0})
        d["passbooks"] += 1
        d[state] += 1
        d["failed_reconciliation"] += f is not None and _low_conf_source(f.source_hint) == "balance reconciliation"
        if state.startswith("wrong") and doc is not None and (txns := doc.fields.get("transactions")) and txns.value:
            rows = [x for x in txns.value if x["kind"] != "opening_balance"]
            d["date_shift_explains"] += any(value_matches("monthly_inflows", _inflows_with_dates_shifted(rows, s), truth)
                                            for s in (1, -1))
    order = {"easy": 0, "medium": 1, "hard": 2}
    by_diff = dict(sorted(out.items(), key=lambda kv: order.get(kv[0], 9)))
    total = {k: sum(d[k] for d in by_diff.values()) for k in next(iter(by_diff.values()), {})}
    return {"by_difficulty": by_diff, "total": total}


def summarise(results: list[RunResult]) -> dict:
    n = len(results)
    clean = [r for r in results if not expected_codes(r.file_id)]
    traps = [r for r in clean if label(r.file_id)["d2v_trap"]]
    returned = [r for r in results if r.decision.route is Route.RETURN]
    escalated = [r for r in results if r.decision.route is Route.ESCALATE]
    errored = [r for r in results if any(d.error for d in r.documents)]
    return {
        "files": n,
        "route_accuracy": ratio(sum(r.decision.route is expected_route(r.file_id) for r in results), n),
        "confusion": confusion(results),
        "per_defect": per_defect(results),
        "defect_recall_overall": ratio(
            sum(len(expected_codes(r.file_id) & raised_codes(r)) for r in results),
            sum(len(expected_codes(r.file_id)) for r in results)),
        "clean_files": {
            "any_defect_flag": ratio(sum(bool(raised_codes(r)) for r in clean), len(clean)),
            "not_routed_ready": ratio(sum(r.decision.route is not Route.READY for r in clean), len(clean)),
            "d2v_trap_false_d2": ratio(sum("D2" in raised_codes(r) for r in traps), len(traps)),
        },
        "return_precision": {
            "strict": ratio(sum(expected_route(r.file_id) is Route.RETURN for r in returned), len(returned)),
            "lenient": ratio(sum(expected_route(r.file_id) is not Route.READY for r in returned), len(returned)),
        },
        "escalation_rate": ratio(len(escalated), n),
        "escalation_low_conf_only": ratio(sum(low_conf_only_escalation(r) for r in results), n),
        "low_conf_breakdown": low_conf_breakdown(results),
        "passbook_reading": passbook_reading(results, load_policy_config().confidence_threshold),
        "files_with_extraction_errors": ratio(len(errored), n),
        "cost": cost(results) if results else None,
        "latency": latency(results),
    }


def headline(results: list[RunResult]) -> dict:
    """All files, and without the Stage 3 development files."""
    return {"all": summarise(results),
            "excl_dev": summarise([r for r in results if r.file_id not in DEV_FILES]),
            "dev_files_in_run": sorted({r.file_id for r in results} & DEV_FILES)}


def per_file(results: list[RunResult]) -> list[dict]:
    rows = []
    for r in results:
        lb = label(r.file_id)
        rows.append({
            "file_id": r.file_id,
            "dev": r.file_id in DEV_FILES,
            "difficulty": lb["difficulty"],
            "language": lb["language"],
            "expected": SHORT[expected_route(r.file_id)],
            "agent": SHORT[r.decision.route],
            "correct": r.decision.route is expected_route(r.file_id),
            "expected_defects": sorted(expected_codes(r.file_id), key=lambda c: int(c[1:])),
            "d2v_trap": lb["d2v_trap"],
            "flags": sorted({f.code for f in r.decision.flags}),
            "cost_inr": float(r.cost_inr),
            "latency_s": None if r.batch else r.latency_s,
        })
    return rows


# --- text output --------------------------------------------------------------------

def render(s: dict, title: str) -> str:
    lines = [f"### {title} ({s['files']} files)", "",
             f"- Route accuracy: {fmt(s['route_accuracy'])}",
             f"- Defect recall (all defects): {fmt(s['defect_recall_overall'])}",
             f"- Clean files with any defect flag: {fmt(s['clean_files']['any_defect_flag'])}; "
             f"not routed READY: {fmt(s['clean_files']['not_routed_ready'])}",
             f"- D2v traps falsely flagged D2: {fmt(s['clean_files']['d2v_trap_false_d2'])}",
             f"- Return precision: strict {fmt(s['return_precision']['strict'])}; "
             f"lenient {fmt(s['return_precision']['lenient'])}",
             f"- Escalation rate: {fmt(s['escalation_rate'])} (low confidence only: {fmt(s['escalation_low_conf_only'])})",
             f"- Files with an extraction error: {fmt(s['files_with_extraction_errors'])}"]
    if c := s["cost"]:
        lines.append(f"- ₹ per file: mean {c['inr_per_file']['mean']}, median {c['inr_per_file']['median']}, "
                     f"p90 {c['inr_per_file']['p90']} ({'batch, discount applied' if c['batch'] else 'live'}; "
                     f"live-equivalent mean ₹{c['live_equivalent_inr_per_file_mean']}); total ₹{c['inr_total']} "
                     f"(${c['usd_total']})")
    if lat := s["latency"]:
        lines.append(f"- Latency per file (live, n={lat['n']}): median {lat['median_s']}s, p90 {lat['p90_s']}s")
    lines += ["", "| Expected ↓ / Agent → | " + " | ".join(SHORT[p] for p in ROUTES) + " |",
              "|---|" + "---|" * len(ROUTES)]
    for e, row in s["confusion"].items():
        lines.append(f"| {e} | " + " | ".join(str(v) for v in row.values()) + " |")
    lines += ["", "| Defect | Recall | Precision |", "|---|---|---|"]
    for code, m in s["per_defect"].items():
        lines.append(f"| {code} | {fmt(m['recall'])} | {fmt(m['precision'])} |")
    if s["low_conf_breakdown"]["files"]:
        lines += ["", render_low_conf(s["low_conf_breakdown"])]
    return "\n".join(lines)


def _counts(d: dict[str, int]) -> str:
    return ", ".join(f"{k} {v}" for k, v in d.items())


def render_passbooks(by_model: dict[str, dict]) -> str:
    """passbook_reading() side by side: one row per difficulty, k/n per model."""
    models = list(by_model)
    cols = (("Read right", "right"), ("Right, held back", "right, held back by low confidence"),
            ("Failed reconciliation", "failed_reconciliation"), ("Wrong, low model confidence", "wrong, low model confidence"),
            ("Wrong, unflagged", "wrong, passed unflagged"), ("Dates one row off", "date_shift_explains"))
    lines = ["| Difficulty | Model | Passbooks | " + " | ".join(c for c, _ in cols) + " |",
             "|---|---|---|" + "---|" * len(cols)]
    diffs = list(dict.fromkeys(d for m in models for d in by_model[m]["by_difficulty"])) + ["total"]
    for d in diffs:
        for m in models:
            row = by_model[m]["total"] if d == "total" else by_model[m]["by_difficulty"].get(d)
            if row:
                lines.append(f"| {d} | {m} | {row['passbooks']} | " + " | ".join(str(row[k]) for _, k in cols) + " |")
    return "\n".join(lines)


def render_low_conf(b: dict, rows: bool = False, summary: bool = True) -> str:
    lines = [f"Low-confidence-only escalations: {b['files']} files (counts are files; a file can have several triggers)",
             f"- Trigger: {_counts(b['by_trigger'])}",
             f"- Source of the low confidence: {_counts(b['by_source'])}",
             f"- Language/difficulty: {_counts(b['by_language_difficulty'])}",
             f"- Expected route: {_counts(b['by_expected_route'])}",
             f"- Flagged value really wrong (vs label): {fmt(b['value_wrong'])}"] if summary else []
    if rows:
        lines += [""] * bool(lines) + ["| File | Lang / difficulty | Expected | Trigger | Confidence | Source | Value wrong |",
                  "|---|---|---|---|---|---|---|"]
        for x in b["rows"]:
            conf = "–" if x["confidence"] is None else f"{x['confidence']:.2f}"
            wrong = {True: "yes", False: "no", None: "–"}[x["value_wrong"]]
            lines.append(f"| {x['file_id']}{' †' if x['dev'] else ''} | {x['language']} / {x['difficulty']} | "
                         f"{x['expected']} | {x['trigger']} | {conf} | {x['source']} | {wrong} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m eval.metrics", description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--files", help="restrict to a file set from eval/subsets.json")
    args = parser.parse_args(argv)
    results = load_results(args.run_dir)
    if args.files:
        keep = set(subsets.get(args.files))
        results = [r for r in results if r.file_id in keep]
    if not results:
        print(f"no results in {args.run_dir}", file=sys.stderr)
        return 1
    h = headline(results)
    print(render(h["all"], "All files"))
    if h["dev_files_in_run"]:
        print()
        print(render(h["excl_dev"], f"Excluding dev files {', '.join(h['dev_files_in_run'])}"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
