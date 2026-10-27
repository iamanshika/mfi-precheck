"""Confidence calibration: is the model's self-reported confidence worth trusting?

    python -m eval.calibration eval/results/<run_name>           # show, change nothing
    python -m eval.calibration eval/results/<run_name> --write 0.85

1. Every required field (rules/config.yaml required_fields) on every document
   present is scored against the label's true_fields, which hold what is
   printed on the page (tampered values included).
2. Fields are bucketed by confidence, with accuracy per bucket.
3. The recommended threshold is the lowest candidate where accuracy of all
   fields at or above it is >= TARGET_ACCURACY.
4. The trade-off is measured, not estimated: decide() re-runs offline on the
   stored extractions at each candidate threshold.
Only --write changes rules/config.yaml, after the table has been reviewed.
"""

from __future__ import annotations

import argparse
import re
import sys
import unicodedata
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from agent.crosscheck import DEVANAGARI_DIGITS, pin_code, place_words
from agent.extract_models import parse_date
from agent.orchestrator import RunResult, decide, load_file
from agent.schemas import Extraction, Route
from eval import label, load_results
from rules.config import DEFAULT_CONFIG_PATH, PolicyConfig, load_policy_config

TARGET_ACCURACY = 0.98
BUCKETS = ((0.0, 0.5), (0.5, 0.7), (0.7, 0.8), (0.8, 0.9), (0.9, 1.0))
CANDIDATES = (0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95)
DATE_FIELDS = {"dob"}


# --- matching -----------------------------------------------------------------------

def norm_text(s: Any) -> str:
    """NFC, case-folded, without punctuation, symbols or spaces: "Kailash G." == "kailash g"."""
    s = unicodedata.normalize("NFC", str(s)).casefold()
    return "".join(ch for ch in s if unicodedata.category(ch)[0] not in "PZS")


def _numbers(address: str) -> list[str]:
    return re.findall(r"\d+", address.translate(DEVANAGARI_DIGITS))


def address_matches(got: str, true: str) -> bool:
    """Same numbers (house, ward, PIN) in order, and every place name on each
    side found on the other; "Vill-"/"Village" and spelling keys are tolerated."""
    if _numbers(got) != _numbers(true) or pin_code(got) != pin_code(true):
        return False
    wg, wt = place_words(got), place_words(true)
    return len(wg) == len(wt) and all(any(a & b for b in wt) for a in wg) and all(any(b & a for a in wg) for b in wt)


def _income(x: Any) -> int:
    return int(x or 0)


def members_match(got: list[dict] | None, true: list[dict]) -> bool:
    if not got or len(got) != len(true):
        return False
    return sorted(_income(m.get("monthly_income")) for m in got) == sorted(_income(m["monthly_income"]) for m in true)


def value_matches(name: str, got: Any, true: Any) -> bool:
    if got is None:
        return true is None
    if name == "members":
        return members_match(got, true)
    if name == "monthly_inflows":
        return [int(x) for x in got] == [int(x) for x in true]
    if name == "address":
        return address_matches(str(got), str(true))
    if isinstance(true, bool):
        return got is true
    if isinstance(true, int):
        try:
            return int(got) == true
        except (TypeError, ValueError):
            return False
    if name in DATE_FIELDS:
        return str(got) == str(true)
    return norm_text(got) == norm_text(true)


# --- scoring ------------------------------------------------------------------------

@dataclass
class FieldScore:
    file_id: str
    doc: str
    field: str
    confidence: float
    correct: bool
    difficulty: str
    language: str
    extracted: str
    true: str


def score_fields(r: RunResult, cfg: PolicyConfig) -> list[FieldScore]:
    lb = label(r.file_id)
    out = []
    for doc, names in cfg.required_fields.items():
        if doc.value not in lb["documents_present"]:
            continue  # D1: nothing to read
        truth = lb["true_fields"][doc.value]
        d = r.extraction.documents.get(doc)
        for name in names:
            f = d.fields.get(name) if d else None
            got = f.value if f is not None else None
            out.append(FieldScore(
                file_id=r.file_id, doc=doc.value, field=name,
                confidence=f.confidence if f is not None and got is not None else 0.0,
                correct=value_matches(name, got, truth[name]),
                difficulty=lb["difficulty"], language=lb["language"],
                extracted=str(got)[:120], true=str(truth[name])[:120],
            ))
    return out


def _acc(scores: list[FieldScore]) -> dict:
    n = len(scores)
    k = sum(s.correct for s in scores)
    return {"n": n, "correct": k, "accuracy": round(k / n, 4) if n else None}


def buckets(scores: list[FieldScore]) -> list[dict]:
    rows = []
    for lo, hi in BUCKETS:
        inside = [s for s in scores if lo <= s.confidence < hi or (hi == 1.0 and s.confidence == 1.0)]
        rows.append({"bucket": f"{lo:.1f}–{hi:.1f}", **_acc(inside)})
    return rows


def recommend(scores: list[FieldScore], target: float = TARGET_ACCURACY) -> float | None:
    for t in CANDIDATES:
        above = [s for s in scores if s.confidence >= t]
        if above and sum(s.correct for s in above) / len(above) >= target:
            return t
    return None


# --- offline re-routing -------------------------------------------------------------

def revive(extraction: Extraction) -> Extraction:
    """A stored extraction as decide() first saw it: dates were serialised as strings."""
    e = extraction.model_copy(deep=True)
    for d in e.documents.values():
        for name in DATE_FIELDS & set(d.fields):
            v = d.fields[name].value
            if isinstance(v, str):
                d.fields[name].value = parse_date(v)
    return e


def reroute(r: RunResult, cfg: PolicyConfig, data_dir: Path | None = None) -> Route:
    file = load_file(r.file_id, data_dir) if data_dir else load_file(r.file_id)
    return decide(file, revive(r.extraction), cfg).route


def tradeoff(results: list[RunResult], scores: list[FieldScore], cfg: PolicyConfig,
             data_dir: Path | None = None) -> list[dict]:
    rows = []
    for t in CANDIDATES:
        cfg_t = cfg.model_copy(update={"confidence_threshold": t})
        routes = {r.file_id: reroute(r, cfg_t, data_dir) for r in results}
        above = [s for s in scores if s.confidence >= t]
        silent = [s for s in above if not s.correct]
        silent_files = {s.file_id for s in silent}
        n = len(results)
        rows.append({
            "threshold": t,
            "fields_at_or_above": _acc(above),
            "silent_errors": len(silent),  # wrong fields that pass the confidence gate
            "ready_files_with_silent_error": sum(routes[f] is Route.READY for f in silent_files),
            "escalation_rate": round(sum(rt is Route.ESCALATE for rt in routes.values()) / n, 4),
            "route_accuracy": round(sum(routes[r.file_id] is Route(label(r.file_id)["expected_route"])
                                        for r in results) / n, 4),
        })
    return rows


def two_fold(scores: list[FieldScore]) -> list[dict]:
    """Fit on half the files, check on the other half."""
    files = sorted({s.file_id for s in scores})
    halves = [set(files[0::2]), set(files[1::2])]
    out = []
    for i, fit in enumerate(halves):
        t = recommend([s for s in scores if s.file_id in fit])
        held = [s for s in scores if s.file_id in halves[1 - i] and t is not None and s.confidence >= t]
        out.append({"fit_on": f"half {i + 1}", "threshold": t, "held_out_accuracy_at_or_above": _acc(held)})
    return out


def calibrate(results: list[RunResult], cfg: PolicyConfig | None = None, data_dir: Path | None = None) -> dict:
    cfg = cfg or load_policy_config()
    scores = [s for r in results for s in score_fields(r, cfg)]
    by_lang_diff = {}
    for lang in ("en", "hi"):
        for diff in ("easy", "medium", "hard"):
            by_lang_diff[f"{lang}/{diff}"] = _acc([s for s in scores if s.language == lang and s.difficulty == diff])
    return {
        "models": sorted({r.model for r in results}),
        "files": len(results),
        "target_accuracy": TARGET_ACCURACY,
        "current_threshold": cfg.confidence_threshold,
        "fields": _acc(scores),
        "buckets": buckets(scores),
        "by_field": {f"{d}.{n}": _acc([s for s in scores if s.doc == d and s.field == n])
                     for d, n in sorted({(s.doc, s.field) for s in scores})},
        "by_language_difficulty": by_lang_diff,
        "recommended_threshold": recommend(scores),
        "two_fold": two_fold(scores),
        "tradeoff": tradeoff(results, scores, cfg, data_dir),
        "scores": [asdict(s) for s in scores],
    }


# --- writing the threshold ----------------------------------------------------------

_THRESHOLD_BLOCK = re.compile(r"(?:^#.*\n)*^confidence_threshold:.*$", re.MULTILINE)


def write_threshold(t: float, note: str, path: Path = DEFAULT_CONFIG_PATH) -> None:
    """Replace the confidence_threshold line and the comment block above it."""
    text = path.read_text(encoding="utf-8")
    block = (f"# Calibrated in Stage 4 from eval data: {note}\n"
             f"# Method and trade-off table: eval/report.md (Confidence calibration).\n"
             f"confidence_threshold: {t}")
    new, n = _THRESHOLD_BLOCK.subn(block, text, count=1)
    if n != 1:
        raise ValueError(f"no confidence_threshold line in {path}")
    path.write_text(new, encoding="utf-8")


# --- CLI ----------------------------------------------------------------------------

def render(c: dict) -> str:
    lines = [f"Confidence calibration: {', '.join(c['models'])}, {c['files']} files, {c['fields']['n']} fields, "
             f"overall field accuracy {c['fields']['accuracy']:.1%}", "",
             "| Confidence | Fields | Correct | Accuracy |", "|---|---|---|---|"]
    for b in c["buckets"]:
        acc = f"{b['accuracy']:.1%}" if b["accuracy"] is not None else "–"
        lines.append(f"| {b['bucket']} | {b['n']} | {b['correct']} | {acc} |")
    lines += ["", "| Threshold | Fields ≥ t | Accuracy ≥ t | Silent errors | READY files with a silent error "
              "| Escalation rate | Route accuracy |", "|---|---|---|---|---|---|---|"]
    for row in c["tradeoff"]:
        a = row["fields_at_or_above"]
        mark = " ← current" if row["threshold"] == c["current_threshold"] else ""
        mark += " ← recommended" if row["threshold"] == c["recommended_threshold"] else ""
        lines.append(f"| {row['threshold']}{mark} | {a['n']} | {a['accuracy']:.1%} | {row['silent_errors']} | "
                     f"{row['ready_files_with_silent_error']} | {row['escalation_rate']:.1%} | "
                     f"{row['route_accuracy']:.1%} |")
    lines += ["", f"Recommended threshold (lowest with ≥ {c['target_accuracy']:.0%} accuracy at or above): "
              f"{c['recommended_threshold']}",
              "2-fold check: " + "; ".join(f"{f['fit_on']} → {f['threshold']}, held-out accuracy "
                                           f"{f['held_out_accuracy_at_or_above']['accuracy']}" for f in c["two_fold"]),
              "", "Field accuracy by language/difficulty: " + ", ".join(
                  f"{k} {v['accuracy']:.1%} (n={v['n']})" for k, v in c["by_language_difficulty"].items() if v["n"])]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m eval.calibration", description=__doc__.splitlines()[0])
    parser.add_argument("run_dir", type=Path)
    parser.add_argument("--write", type=float, metavar="THRESHOLD",
                        help="write this threshold to rules/config.yaml (only after review)")
    args = parser.parse_args(argv)
    results = load_results(args.run_dir)
    if not results:
        print(f"no results in {args.run_dir}", file=sys.stderr)
        return 1
    c = calibrate(results)
    print(render(c))
    if args.write is not None:
        if args.write not in CANDIDATES:
            print(f"--write must be one of the evaluated candidates {CANDIDATES}", file=sys.stderr)
            return 2
        row = next(r for r in c["tradeoff"] if r["threshold"] == args.write)
        write_threshold(args.write, f"{', '.join(c['models'])}, {c['files']} files, accuracy at or above "
                                    f"{row['fields_at_or_above']['accuracy']:.1%} (target {TARGET_ACCURACY:.0%})")
        print(f"\nwrote confidence_threshold: {args.write} to {DEFAULT_CONFIG_PATH}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
