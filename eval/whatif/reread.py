"""Deskew effect or run-to-run variation? Re-read the pages that regressed in v2.

    uv run python -m eval.whatif.reread --arms v1,v2 --estimate
    uv run python -m eval.whatif.reread --arms v2.1,gentle --yes [--json]
    uv run python -m eval.whatif.reread --from-saved --json      # re-summarise, no API

Each page whose field went right -> wrong from v1 to v2 (eval.compare) is
re-read REPEATS times per arm, live, one request at a time, with the same
prompt, model and effort as the runs, and each read is scored against the label.
Arms: v1 (as scanned), v2 (deskew every page), v2.1 (deskew the passbook only),
gentle (deskew every page with a softer re-sample). Reads are merged into
eval/results/reread_regressions/reads.json (a rerun of an arm replaces its
reads), and the spend goes to the ad-hoc ledger that the budget check counts.
Spends money: estimate first.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from decimal import Decimal

import anthropic
from dotenv import load_dotenv

from agent.client import extract_document, load_prompt
from agent.cost import TokenUsage, load_pricing, request_cost_usd, to_inr
from agent.extract_models import to_document_extraction
from agent.orchestrator import load_file
from agent.preprocess import DESKEW_GENTLE, DESKEW_PASSBOOK, PREPROCESS_VERSION
from agent.schemas import DocType
from eval import RESULTS_DIR, label, load_results
from eval.calibration import value_matches
from eval.compare import regressions
from eval.estimate import record_spend, spent_so_far
from eval.whatif import record

V1 = RESULTS_DIR / "claude-haiku-5-5_batch_all"
V2 = RESULTS_DIR / "claude-haiku-5-5_batch_all_v2"
OUT = RESULTS_DIR / "reread_regressions"
MODEL = "claude-haiku-5-5"
EFFORT = "medium"
REPEATS = 3
BUDGET_USD = Decimal(10)
ARMS = {  # short name: (label, preprocess)
    "v1": ("as scanned (v1)", None),
    "v2": ("deskewed (v2)", PREPROCESS_VERSION),
    "v2.1": ("passbook-only deskew (v2.1)", DESKEW_PASSBOOK),
    "gentle": ("gentle deskew (option ii)", DESKEW_GENTLE),
}
PLAIN, DESKEWED = ARMS["v1"][0], ARMS["v2"][0]


def pages() -> list[dict]:
    """The regressed (file, doc, field)s, with v2's usage for that page (for the estimate)."""
    v1, v2 = load_results(V1), load_results(V2)
    by = {(r.file_id, d.doc_type.value): d.usage for r in v2 for d in r.documents}
    return [{**w, "usage": by[(w["file_id"], w["doc"])]} for w in regressions(v1, v2)["right_to_wrong"]]


def estimate_usd(ps: list[dict], arms: list[str], pricing: dict) -> Decimal:
    """Live price of each page's v2 usage, times reads; output +50% for headroom."""
    total = Decimal(0)
    for p in ps:
        u = p["usage"]
        high = TokenUsage(input_tokens=u.input_tokens, output_tokens=round(u.output_tokens * 1.5))
        total += request_cost_usd(high, MODEL, pricing) * REPEATS * len(arms)
    return total


async def run(ps: list[dict], arms: list[str]) -> list[dict]:
    prompt = load_prompt()
    pricing = load_pricing()
    client = anthropic.AsyncAnthropic(max_retries=4)
    reads = []
    try:
        for p in ps:
            doc = DocType(p["doc"])
            path = load_file(p["file_id"]).document_paths[doc]
            truth = label(p["file_id"])["true_fields"][p["doc"]][p["field"]]
            for arm in arms:
                name, pre = ARMS[arm]
                for i in range(REPEATS):
                    call = await extract_document(client, MODEL, doc, path, prompt, EFFORT, pre)
                    got = None
                    if call.output is not None:
                        f = to_document_extraction(doc, call.output).fields.get(p["field"])
                        got = f.value if f is not None else None
                    row = {"file_id": p["file_id"], "doc": p["doc"], "field": p["field"], "arm": name, "repeat": i,
                           "correct": value_matches(p["field"], got, truth), "value": str(got)[:200],
                           "error": call.error, "deskew_deg": call.deskew_deg, "usage": vars(call.usage),
                           "cost_usd": str(request_cost_usd(call.usage, MODEL, pricing))}
                    reads.append(row)
                    print(f"  {p['file_id']} {p['doc']}.{p['field']} {name} #{i + 1}: "
                          f"{'right' if row['correct'] else 'WRONG'}", flush=True)
    finally:
        await client.close()
    return reads


def same_request_as_scanned(ps: list[dict], arm: str = "v2.1") -> dict[str, bool]:
    """Offline, free: is `arm`'s request for each page byte-identical to the as-scanned one?
    If so, re-reading under `arm` would only resample the as-scanned arm."""
    from agent.client import build_batch_params
    prompt = load_prompt()
    out = {}
    for p in ps:
        doc = DocType(p["doc"])
        path = load_file(p["file_id"]).document_paths[doc]
        out[f"{p['file_id']} {p['doc']}"] = (build_batch_params(MODEL, doc, path, prompt, EFFORT, ARMS[arm][1])
                                             == build_batch_params(MODEL, doc, path, prompt, EFFORT, None))
    return out


def _saved() -> list[dict]:
    path = OUT / "reads.json"
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def _save(reads: list[dict]) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / "reads.json").write_text(json.dumps(reads, indent=2, ensure_ascii=False), encoding="utf-8")


def summarise(reads: list[dict]) -> dict:
    arms = [a for a, _ in ARMS.values() if any(r["arm"] == a for r in reads)]
    keys = sorted({(r["file_id"], r["doc"], r["field"]) for r in reads})
    rows = []
    for k in keys:
        mine = [r for r in reads if (r["file_id"], r["doc"], r["field"]) == k]
        rows.append({"file_id": k[0], "field": f"{k[1]}.{k[2]}",
                     **{arm: sum(r["correct"] for r in mine if r["arm"] == arm) for arm in arms},
                     "reads_per_arm": REPEATS})
    return {"arms": arms, "pages": rows, "right": {arm: sum(r["correct"] for r in reads if r["arm"] == arm)
                                                   for arm in arms},
            "reads_per_arm": REPEATS * len(keys), "usd": str(sum(Decimal(r["cost_usd"]) for r in reads))}


def verdict(s: dict, by_doc: dict) -> str:
    """Deskew effect if the deskewed reads are right at least a third less often;
    run-to-run variation if both arms are right in at least 5/6 of reads."""
    n = s["reads_per_arm"]
    plain, desk = s["right"][PLAIN], s["right"][DESKEWED]
    if plain - desk >= n / 3:
        call = (f"**A deskew effect on these pages, not run-to-run variation:** as scanned they were read right "
                f"{plain}/{n} times, deskewed {desk}/{n}.")
    elif min(plain, desk) >= 5 * n / 6:
        call = f"**Run-to-run variation:** both arms are mostly right (as scanned {plain}/{n}, deskewed {desk}/{n})."
    else:
        call = f"**Inconclusive:** as scanned {plain}/{n}, deskewed {desk}/{n}."
    docs = sorted({p["field"].split(".")[0] for p in s["pages"]})
    overall = "; ".join(f"{d} {by_doc[d]['v1']['correct']}/{by_doc[d]['v1']['n']} → {by_doc[d]['v2']['correct']}/"
                        f"{by_doc[d]['v2']['n']} ({by_doc[d]['right_to_wrong']} lost, {by_doc[d]['wrong_to_right']} "
                        "gained)" for d in docs)
    return (call + " These pages were chosen because v2 got them wrong, so this overstates the harm in general; "
            f"over every field of the same document types, v1 → v2 was {overall}. Deskew re-samples the page, and "
            "on some handwriting-style fields that costs a character (5→S, 8→4).")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.whatif.reread", description=__doc__.splitlines()[0])
    ap.add_argument("--arms", default="v1,v2", help=f"comma-separated, from {list(ARMS)}")
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--yes", action="store_true", help="spend without the typed confirmation")
    ap.add_argument("--json", action="store_true", help="record the summary in eval/whatif/options.json")
    ap.add_argument("--from-saved", action="store_true", help=f"summarise {OUT}/reads.json again; no API")
    args = ap.parse_args(argv)
    arms = args.arms.split(",")
    if unknown := [a for a in arms if a not in ARMS]:
        ap.error(f"unknown arms {unknown}; known: {list(ARMS)}")
    reads = _saved()
    if not args.from_saved:
        pricing = load_pricing()
        ps = pages()
        usd, spent = estimate_usd(ps, arms, pricing), spent_so_far()
        print(f"{len(ps)} regressed pages x {REPEATS} reads x {len(arms)} arms ({', '.join(arms)}) = "
              f"{len(ps) * REPEATS * len(arms)} live requests, {MODEL}: up to ${usd:.3f} "
              f"(₹{to_inr(usd, pricing):.2f}); eval spend so far ${spent:.2f}")
        for p in ps:
            print(f"  {p['file_id']} {p['doc']}.{p['field']} ({p['difficulty']}, {p['language']})")
        if args.estimate:
            return 0
        if spent + usd > BUDGET_USD:
            print(f"refusing: spent ${spent:.2f} + up to ${usd:.3f} > budget ${BUDGET_USD}", file=sys.stderr)
            return 2
        if not args.yes and input("Type yes to spend: ").strip().lower() != "yes":
            print("not confirmed; nothing spent")
            return 1
        load_dotenv()
        new = asyncio.run(run(ps, arms))
        record_spend("eval.whatif.reread", sum(Decimal(r["cost_usd"]) for r in new), len(new),
                     note=f"arms {','.join(arms)}")
        names = {ARMS[a][0] for a in arms}
        reads = [r for r in reads if r["arm"] not in names] + new
        _save(reads)
    s = summarise(reads)
    s["v2_1_same_request_as_scanned"] = same_request_as_scanned(pages())
    print(f"v2.1 request byte-identical to as scanned: {sum(s['v2_1_same_request_as_scanned'].values())}/"
          f"{len(s['v2_1_same_request_as_scanned'])} pages")
    if PLAIN in s["right"] and DESKEWED in s["right"]:
        s["verdict"] = verdict(s, regressions(load_results(V1), load_results(V2))["by_doc"])
    print("| File | Field | " + " | ".join(f"{a}: right of {REPEATS}" for a in s["arms"]) + " |")
    print("|---|---|" + "---|" * len(s["arms"]))
    for r in s["pages"]:
        print(f"| {r['file_id']} | {r['field']} | " + " | ".join(str(r[a]) for a in s["arms"]) + " |")
    print("Total right: " + ", ".join(f"{a} {n}/{s['reads_per_arm']}" for a, n in s["right"].items())
          + f"; all reads ${Decimal(s['usd']):.4f}")
    if s.get("verdict"):
        print(s["verdict"])
    if args.json:
        record("reread_regressions", s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
