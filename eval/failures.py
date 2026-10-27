"""Failure analysis: every wrong decision, grouped by its primary cause.

    python -m eval.failures eval/results/<run_name>

Items are wrong routes, missed defects and false defect flags. Each gets one
primary cause, by precedence:

1. ocr_hard_scan:    a field the decision depended on was misread, on a hard scan
2. hindi:            ... misread, on a Hindi file (not hard)
3. extraction_miss:  ... misread otherwise (incl. a failed extraction call or a
                     missed integrity observation)
4. rule_edge_case:   the fields it depended on were read correctly, the outcome was still wrong
5. over_flagging:    a flag or low-confidence escalation on correctly read fields

A difficulty × language cross-table of misses sits alongside, so Hindi problems
are visible even where "hard scan" takes precedence.
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path

from agent.orchestrator import RunResult
from agent.schemas import BUREAU_SOURCE, PROPOSED_LOAN_SOURCE, ObservationKind
from eval import label, load_results
from eval.calibration import FieldScore, score_fields
from eval.metrics import LOW_CONF, SHORT, expected_codes, expected_route, raised_codes
from rules.config import PolicyConfig, load_policy_config

CAUSES = ("ocr_hard_scan", "hindi", "extraction_miss", "rule_edge_case", "over_flagging")
CAUSE_LABEL = {
    "ocr_hard_scan": "Extraction miss on a hard scan",
    "hindi": "Extraction miss on a Hindi file",
    "extraction_miss": "Extraction miss (other)",
    "rule_edge_case": "Rule or cross-check edge case",
    "over_flagging": "Over-flagging / over-escalation",
}

# The extracted fields each defect check depends on (bureau-only rules depend on none).
DEFECT_FIELDS: dict[str, list[tuple[str, str]]] = {
    "D1": [],
    "D2": [("application_form", "applicant_name"), ("identity", "name"), ("address_proof", "name"),
           ("passbook", "account_holder")],
    "D3": [("application_form", "dob"), ("identity", "dob")],
    "D4": [("income_assessment", "household_monthly_income")],
    "D5": [("income_assessment", "household_monthly_income")],
    "D6": [],
    "D7": [],
    "D8": [("income_assessment", "household_monthly_income"), ("passbook", "monthly_inflows")],
    "D9": [("application_form", "signature_present")],
    "D10": [("application_form", "loan_amount"), ("income_assessment", "household_monthly_income"),
            ("income_assessment", "members")],
    "D11": [("application_form", "address"), ("address_proof", "address")],
}
STRUCTURED = {BUREAU_SOURCE, PROPOSED_LOAN_SOURCE}


def _cause_for_misread(r: RunResult) -> str:
    lb = label(r.file_id)
    if lb["difficulty"] == "hard":
        return "ocr_hard_scan"
    if lb["language"] == "hi":
        return "hindi"
    return "extraction_miss"


def _missed_observation(r: RunResult, code: str) -> bool:
    """D10 on a field with no system copy is only visible to the model: did it say so?"""
    defect = next((d for d in label(r.file_id)["defects"] if d["code"] == "D10"), None) if code == "D10" else None
    if defect is None or code in raised_codes(r):
        return False  # no D10 to see, or it was seen
    if defect["doc"] == "application_form" and defect["field"] == "loan_amount":
        return False  # checked in code against the lender's system record
    doc = r.extraction.documents.get(defect["doc"])
    visual = {ObservationKind.OVERWRITTEN_DIGIT, ObservationKind.FONT_MISMATCH}
    return not doc or not any(o.kind in visual for o in doc.observations)


def classify(r: RunResult, cfg: PolicyConfig) -> list[dict]:
    """Failure items for one file, each with a primary cause and evidence."""
    scores = score_fields(r, cfg)
    by_key = {(s.doc, s.field): s for s in scores}
    errors = [d for d in r.documents if d.error]
    items = []

    def depends(keys: list[tuple[str, str]]) -> list[FieldScore]:
        return [by_key[k] for k in keys if k in by_key]

    def item(kind: str, code: str, cause: str, evidence: str) -> dict:
        lb = label(r.file_id)
        return {"file_id": r.file_id, "kind": kind, "code": code, "cause": cause,
                "difficulty": lb["difficulty"], "language": lb["language"], "evidence": evidence}

    def misread_cause(fields: list[FieldScore], code: str) -> tuple[str, str] | None:
        bad = [f for f in fields if not f.correct]
        failed = [d for d in errors if any(f.doc == d.doc_type.value for f in fields)]
        if bad or failed or _missed_observation(r, code):
            ev = "; ".join([f"{f.doc}.{f.field} read {f.extracted!r} (conf {f.confidence:.2f}), "
                            f"printed {f.true!r}" for f in bad]
                           + [f"{d.doc_type.value}: {d.error}" for d in failed]
                           + (["no alteration observation from the model"] if _missed_observation(r, code) else []))
            return _cause_for_misread(r), ev
        return None

    expected, raised = expected_codes(r.file_id), raised_codes(r)
    for code in sorted(expected - raised, key=lambda c: int(c[1:])):
        found = misread_cause(depends(DEFECT_FIELDS[code]), code)
        cause, ev = found or ("rule_edge_case", "fields read correctly; check did not fire")
        items.append(item("missed_defect", code, cause, ev))
    for code in sorted(raised - expected, key=lambda c: int(c[1:])):
        flag_fields = [(e.source_doc, e.field) for f in r.decision.flags if f.code == code
                       for e in f.evidence if e.source_doc not in STRUCTURED]
        found = misread_cause(depends([(str(d), n) for d, n in flag_fields] or DEFECT_FIELDS.get(code, [])), code)
        cause, ev = found or ("over_flagging", "; ".join(f.message for f in r.decision.flags if f.code == code))
        items.append(item("false_flag", code, cause, ev))

    exp = expected_route(r.file_id)
    if r.decision.route is not exp:
        if items:  # the route follows from the defect-level items
            cause, ev = items[0]["cause"], f"from {items[0]['kind']} {items[0]['code']}"
        else:
            low = [e for f in r.decision.flags if f.code == LOW_CONF for e in f.evidence]
            found = misread_cause(depends([(str(e.source_doc), e.field) for e in low]), "")
            if found:
                cause, ev = found
            elif low:
                cause, ev = "over_flagging", "low confidence on correctly read fields: " + "; ".join(
                    f"{e.source_doc}.{e.field} ({e.detail})" for e in low)
            else:
                cause, ev = "rule_edge_case", "flags match the label, route differs"
        items.insert(0, item("wrong_route", f"{SHORT[exp]}→{SHORT[r.decision.route]}", cause, ev))
    return items


def analyse(results: list[RunResult], cfg: PolicyConfig | None = None) -> dict:
    cfg = cfg or load_policy_config()
    items = [i for r in results for i in classify(r, cfg)]
    routes = [i for i in items if i["kind"] == "wrong_route"]
    by_cause = {}
    for cause in CAUSES:
        mine = [i for i in items if i["cause"] == cause]
        by_cause[cause] = {"label": CAUSE_LABEL[cause], "items": len(mine),
                           "wrong_routes": sum(i["kind"] == "wrong_route" for i in mine),
                           "example": mine[0] if mine else None}
    # difficulty × language: files, wrong routes, misread required fields
    cross = {}
    scores = [s for r in results for s in score_fields(r, cfg)]
    for lang in ("en", "hi"):
        for diff in ("easy", "medium", "hard"):
            files = [r for r in results if label(r.file_id)["language"] == lang and label(r.file_id)["difficulty"] == diff]
            cell = [s for s in scores if s.language == lang and s.difficulty == diff]
            cross[f"{lang}/{diff}"] = {
                "files": len(files),
                "wrong_routes": sum(r.decision.route is not expected_route(r.file_id) for r in files),
                "missed_or_false_defects": sum(1 for i in items if i["kind"] != "wrong_route"
                                               and i["language"] == lang and i["difficulty"] == diff),
                "misread_fields": sum(not s.correct for s in cell),
                "fields": len(cell),
            }
    return {"items": items, "by_cause": by_cause, "cross_table": cross,
            "counts": dict(Counter(i["kind"] for i in items)), "wrong_routes": len(routes)}


def render(a: dict) -> str:
    lines = [f"Failure analysis: {a['wrong_routes']} wrong routes; items {a['counts']}", "",
             "| Cause | Items | Wrong routes | Example |", "|---|---|---|---|"]
    for c in a["by_cause"].values():
        ex = c["example"]
        ex_s = f"{ex['file_id']} {ex['kind']} {ex['code']}: {ex['evidence'][:140]}" if ex else "–"
        lines.append(f"| {c['label']} | {c['items']} | {c['wrong_routes']} | {ex_s} |")
    lines += ["", "| Language / difficulty | Files | Wrong routes | Missed or false defects | Misread fields |",
              "|---|---|---|---|---|"]
    for k, v in a["cross_table"].items():
        lines.append(f"| {k} | {v['files']} | {v['wrong_routes']} | {v['missed_or_false_defects']} | "
                     f"{v['misread_fields']}/{v['fields']} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m eval.failures", description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--all-items", action="store_true", help="also list every item")
    args = parser.parse_args(argv)
    results = load_results(args.run_dir)
    if not results:
        print(f"no results in {args.run_dir}", file=sys.stderr)
        return 1
    a = analyse(results)
    print(render(a))
    if args.all_items:
        for i in a["items"]:
            print(f"- {i['file_id']} [{i['difficulty']}/{i['language']}] {i['kind']} {i['code']} "
                  f"→ {i['cause']}: {i['evidence']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
