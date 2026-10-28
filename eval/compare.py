"""v1 vs v2 on the same files: headline metrics side by side, field accuracy per
document type, and every field that flipped between the runs. Pure code, no API.

    python -m eval.compare eval/results/<v1_run> eval/results/<v2_run>

A document type is flagged as worse in v2 if its field accuracy fell or if any
of its fields went from right to wrong on some file. Each regressed field is
listed with the deskew angle applied to that page in v2 (0.0 = left as is).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from agent.orchestrator import RunResult
from eval import DEV_FILES, label, load_results
from eval import metrics
from eval.calibration import FieldScore, doc_accuracy, score_fields
from rules.config import load_policy_config

ROWS = (  # (label, path into summarise())
    ("Route accuracy", ("route_accuracy",)),
    ("Escalation rate", ("escalation_rate",)),
    ("Low-confidence-only escalations", ("escalation_low_conf_only",)),
    ("Defect recall", ("defect_recall_overall",)),
    ("Return precision (strict)", ("return_precision", "strict")),
    ("Clean files with any defect flag (false flags)", ("clean_files", "any_defect_flag")),
    ("Clean files not routed READY", ("clean_files", "not_routed_ready")),
    ("D2v traps flagged D2", ("clean_files", "d2v_trap_false_d2")),
)


def _get(d: dict, path: tuple[str, ...]):
    for k in path:
        d = d[k]
    return d


def _scores(results: list[RunResult]) -> dict[tuple[str, str, str], FieldScore]:
    cfg = load_policy_config()
    return {(s.file_id, s.doc, s.field): s for r in results for s in score_fields(r, cfg)}


def regressions(v1: list[RunResult], v2: list[RunResult]) -> dict:
    """Fields scored in both runs that flipped, and per-document-type verdicts."""
    a, b = _scores(v1), _scores(v2)
    angle = {(r.file_id, d.doc_type.value): d.deskew_deg for r in v2 for d in r.documents}
    worse, better = [], []
    for key in sorted(set(a) & set(b)):
        if a[key].correct == b[key].correct:
            continue
        f, doc, field = key
        row = {"file_id": f, "doc": doc, "field": field, "difficulty": label(f)["difficulty"],
               "language": label(f)["language"], "deskew_deg": angle.get((f, doc)),
               "v1": a[key].extracted, "v2": b[key].extracted, "true": b[key].true}
        (worse if a[key].correct else better).append(row)
    acc1 = doc_accuracy(list(a.values()))
    acc2 = doc_accuracy(list(b.values()))
    docs = {}
    for doc in sorted(set(acc1) | set(acc2)):
        lost = [w for w in worse if w["doc"] == doc]
        x1, x2 = acc1.get(doc, {}).get("accuracy"), acc2.get(doc, {}).get("accuracy")
        docs[doc] = {"v1": acc1.get(doc), "v2": acc2.get(doc),
                     "right_to_wrong": len(lost), "wrong_to_right": sum(w["doc"] == doc for w in better),
                     "worse": bool(lost) or (x1 is not None and x2 is not None and x2 < x1)}
    return {"by_doc": docs, "right_to_wrong": worse, "wrong_to_right": better}


def _why(r: RunResult) -> list[dict]:
    """The escalate/return flags behind a wrong route, each checked against the label."""
    expected = metrics.expected_codes(r.file_id)
    low = {x["trigger"]: x for x in metrics.low_conf_rows(r)}
    out = []
    for f in r.decision.flags:
        if f.code == metrics.LOW_CONF:
            continue
        out.append({"code": f.code, "true_defect": f.code in expected, "message": f.message})
    for trigger, x in low.items():
        out.append({"code": metrics.LOW_CONF, "trigger": trigger, "confidence": x["confidence"], "source": x["source"],
                    "value_wrong": x["value_wrong"]})
    return out


def persistent_failures(v1: list[RunResult], v2: list[RunResult]) -> list[dict]:
    """Files routed wrong in both runs, with what drove each run's route."""
    a, b = {r.file_id: r for r in v1}, {r.file_id: r for r in v2}
    out = []
    for f in sorted(set(a) & set(b)):
        exp = metrics.expected_route(f)
        if a[f].decision.route is exp or b[f].decision.route is exp:
            continue
        lb = label(f)
        out.append({"file_id": f, "difficulty": lb["difficulty"], "language": lb["language"],
                    "expected": metrics.SHORT[exp],
                    "v1": {"route": metrics.SHORT[a[f].decision.route], "why": _why(a[f])},
                    "v2": {"route": metrics.SHORT[b[f].decision.route], "why": _why(b[f])}})
    return out


def render_persistent(rows: list[dict]) -> str:
    if not rows:
        return "No file is routed wrong in both v1 and v2."
    lines = []
    for p in rows:
        lines += [f"**{p['file_id']}** ({p['language']} / {p['difficulty']}, expected {p['expected']}):", ""]
        for v in ("v1", "v2"):
            parts = []
            for w in p[v]["why"]:
                if w["code"] == metrics.LOW_CONF:
                    right = {True: "the value was wrong", False: "the value was right", None: "value not scored"}
                    parts.append(f"low confidence on {w['trigger']} ({w['confidence']:.2f}, {w['source']}; "
                                 f"{right[w['value_wrong']]})")
                else:
                    parts.append(f"{w['code']} ({'a real defect' if w['true_defect'] else 'false: not in the label'})")
            counts: dict[str, int] = {}
            for x in parts:
                counts[x] = counts.get(x, 0) + 1
            lines.append(f"- {v}: {p[v]['route']}, from " + "; ".join(f"{x} ×{n}" if n > 1 else x
                                                                        for x, n in counts.items()) + ".")
        same = ({(w["code"], w.get("trigger")) for w in p["v1"]["why"]}
                == {(w["code"], w.get("trigger")) for w in p["v2"]["why"]})
        lines += ["", "The same cause in both runs." if same else
                  "Different causes: what went wrong in v1 was fixed in v2, and a different signal escalated the "
                  "file.", ""]
    return "\n".join(lines).rstrip()


def compare(v1: list[RunResult], v2: list[RunResult]) -> dict:
    ids = {r.file_id for r in v1} & {r.file_id for r in v2}
    v1 = [r for r in v1 if r.file_id in ids]
    v2 = [r for r in v2 if r.file_id in ids]
    out = {"files": len(ids)}
    for name, keep in (("all", lambda f: True), ("excl_dev", lambda f: f not in DEV_FILES)):
        s1 = metrics.summarise([r for r in v1 if keep(r.file_id)])
        s2 = metrics.summarise([r for r in v2 if keep(r.file_id)])
        out[name] = {"rows": {lbl: {"v1": _get(s1, p), "v2": _get(s2, p)} for lbl, p in ROWS},
                     "per_defect": {c: {"v1": s1["per_defect"][c], "v2": s2["per_defect"][c]}
                                    for c in s1["per_defect"]},
                     "inr_per_file": {"v1": s1["cost"]["inr_per_file"]["mean"],
                                      "v2": s2["cost"]["inr_per_file"]["mean"]},
                     "passbook_reading": {"v1": s1["passbook_reading"], "v2": s2["passbook_reading"]},
                     "low_conf_triggers": {"v1": s1["low_conf_breakdown"]["by_trigger"],
                                           "v2": s2["low_conf_breakdown"]["by_trigger"]}}
    out["fields"] = regressions(v1, v2)
    out["persistent_failures"] = persistent_failures(v1, v2)
    a, b = {r.file_id: r for r in v1}, {r.file_id: r for r in v2}
    flips = {"right_to_wrong": [], "wrong_to_right": []}
    for f in sorted(ids):
        exp = metrics.expected_route(f)
        ok1, ok2 = a[f].decision.route is exp, b[f].decision.route is exp
        if ok1 != ok2:
            flips["right_to_wrong" if ok1 else "wrong_to_right"].append(
                {"file_id": f, "expected": metrics.SHORT[exp], "v1": metrics.SHORT[a[f].decision.route],
                 "v2": metrics.SHORT[b[f].decision.route], "difficulty": label(f)["difficulty"],
                 "language": label(f)["language"]})
    out["route_flips"] = flips
    return out


def render(c: dict, before: str = "v1", after: str = "v2") -> str:
    """`before` / `after` are the column labels (the data keys stay "v1" / "v2")."""
    b, a_ = before, after
    lines = [f"Same {c['files']} files. Rates are k/n = %.", "",
             f"| Metric | {b} (all) | {a_} (all) | {b} (excl. dev) | {a_} (excl. dev) |", "|---|---|---|---|---|"]
    for lbl in c["all"]["rows"]:
        a, e = c["all"]["rows"][lbl], c["excl_dev"]["rows"][lbl]
        lines.append(f"| {lbl} | {metrics.fmt(a['v1'])} | {metrics.fmt(a['v2'])} | "
                     f"{metrics.fmt(e['v1'])} | {metrics.fmt(e['v2'])} |")
    a, e = c["all"]["inr_per_file"], c["excl_dev"]["inr_per_file"]
    lines.append(f"| ₹ per file (batch) | {a['v1']:.3f} | {a['v2']:.3f} | {e['v1']:.3f} | {e['v2']:.3f} |")
    lines += ["", "Defect recall by code (all files):", "", f"| Code | {b} | {a_} |", "|---|---|---|"]
    for code, d in c["all"]["per_defect"].items():
        lines.append(f"| {code} | {metrics.fmt(d['v1']['recall'])} | {metrics.fmt(d['v2']['recall'])} |")
    f = c["fields"]
    lines += ["", "Field accuracy by document type (all files):", "",
              f"| Document | {b} | {a_} | Right → wrong | Wrong → right | Worse in {a_} |", "|---|---|---|---|---|---|"]
    for doc, d in f["by_doc"].items():
        def acc(x):
            return f"{x['correct']}/{x['n']} = {100 * x['accuracy']:.1f}%" if x and x["n"] else "–"
        lines.append(f"| {doc} | {acc(d['v1'])} | {acc(d['v2'])} | {d['right_to_wrong']} | "
                     f"{d['wrong_to_right']} | {'**yes**' if d['worse'] else 'no'} |")
    if f["right_to_wrong"]:
        lines += ["", f"Fields that went right → wrong in {a_}:", "",
                  f"| File | Lang / difficulty | Field | Deskew applied | {b} | {a_} | True |",
                  "|---|---|---|---|---|---|---|"]
        for w in f["right_to_wrong"]:
            deg = "not deskewed" if w["deskew_deg"] is None else f"{w['deskew_deg']:+.2f}°"
            lines.append(f"| {w['file_id']} | {w['language']} / {w['difficulty']} | {w['doc']}.{w['field']} | {deg} | "
                         f"{w['v1'][:40]} | {w['v2'][:40]} | {w['true'][:40]} |")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="python -m eval.compare", description=__doc__.splitlines()[0])
    p.add_argument("v1", type=Path)
    p.add_argument("v2", type=Path)
    args = p.parse_args(argv)
    print(render(compare(load_results(args.v1), load_results(args.v2))))
    return 0


if __name__ == "__main__":
    sys.exit(main())
