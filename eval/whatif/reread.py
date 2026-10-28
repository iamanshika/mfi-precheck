"""Deskew effect or run-to-run variation? Re-read the pages that regressed in v2.

    uv run python -m eval.whatif.reread --estimate
    uv run python -m eval.whatif.reread --yes [--json]

Each page whose field went right -> wrong from v1 to v2 (eval.compare) is
re-read REPEATS times as it is (v1) and REPEATS times deskewed (v2), live, one
request at a time, with the same prompt, model and effort as the runs. Each
read is scored against the label. If the deskewed reads are wrong much more
often than the plain ones, deskew is the cause; if both are right most of the
time, the v2 regression was a one-off. Raw reads are saved under
eval/results/reread_regressions/. Spends money: estimate first.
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
from agent.preprocess import PREPROCESS_VERSION
from agent.schemas import DocType
from eval import RESULTS_DIR, label, load_results
from eval.calibration import value_matches
from eval.compare import regressions
from eval.estimate import spent_so_far
from eval.whatif import record

V1 = RESULTS_DIR / "claude-haiku-5-5_batch_all"
V2 = RESULTS_DIR / "claude-haiku-5-5_batch_all_v2"
OUT = RESULTS_DIR / "reread_regressions"
MODEL = "claude-haiku-5-5"
EFFORT = "medium"
REPEATS = 3
ARMS = {"as scanned (v1)": None, "deskewed (v2)": PREPROCESS_VERSION}


def pages() -> list[dict]:
    """The regressed (file, doc, field)s, with v2's usage for that page (for the estimate)."""
    v1, v2 = load_results(V1), load_results(V2)
    by = {(r.file_id, d.doc_type.value): d.usage for r in v2 for d in r.documents}
    return [{**w, "usage": by[(w["file_id"], w["doc"])]} for w in regressions(v1, v2)["right_to_wrong"]]


def estimate_usd(ps: list[dict], pricing: dict) -> Decimal:
    """Live price of each page's v2 usage, times reads; output +50% for headroom."""
    total = Decimal(0)
    for p in ps:
        u = p["usage"]
        high = TokenUsage(input_tokens=u.input_tokens, output_tokens=round(u.output_tokens * 1.5))
        total += request_cost_usd(high, MODEL, pricing) * REPEATS * len(ARMS)
    return total


async def run(ps: list[dict]) -> list[dict]:
    prompt = load_prompt()
    client = anthropic.AsyncAnthropic(max_retries=4)
    OUT.mkdir(parents=True, exist_ok=True)
    reads = []
    try:
        for p in ps:
            doc = DocType(p["doc"])
            path = load_file(p["file_id"]).document_paths[doc]
            truth = label(p["file_id"])["true_fields"][p["doc"]][p["field"]]
            for arm, pre in ARMS.items():
                for i in range(REPEATS):
                    call = await extract_document(client, MODEL, doc, path, prompt, EFFORT, pre)
                    got = None
                    if call.output is not None:
                        f = to_document_extraction(doc, call.output).fields.get(p["field"])
                        got = f.value if f is not None else None
                    row = {"file_id": p["file_id"], "doc": p["doc"], "field": p["field"], "arm": arm, "repeat": i,
                           "correct": value_matches(p["field"], got, truth), "value": str(got)[:200],
                           "error": call.error, "deskew_deg": call.deskew_deg,
                           "usage": call.usage.model_dump() if hasattr(call.usage, "model_dump") else vars(call.usage),
                           "cost_usd": str(request_cost_usd(call.usage, MODEL, load_pricing()))}
                    reads.append(row)
                    print(f"  {p['file_id']} {p['doc']}.{p['field']} {arm} #{i + 1}: "
                          f"{'right' if row['correct'] else 'WRONG'}", flush=True)
    finally:
        await client.close()
    (OUT / "reads.json").write_text(json.dumps(reads, indent=2, ensure_ascii=False), encoding="utf-8")
    return reads


def verdict(s: dict, by_doc: dict) -> str:
    """Deskew effect if the deskewed reads are right at least a third less often;
    run-to-run variation if both arms are right in at least 5/6 of reads."""
    n = s["reads_per_arm"]
    plain, desk = s["right"]["as scanned (v1)"], s["right"]["deskewed (v2)"]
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


def summarise(reads: list[dict]) -> dict:
    keys = sorted({(r["file_id"], r["doc"], r["field"]) for r in reads})
    rows = []
    for k in keys:
        mine = [r for r in reads if (r["file_id"], r["doc"], r["field"]) == k]
        rows.append({"file_id": k[0], "field": f"{k[1]}.{k[2]}",
                     **{arm: sum(r["correct"] for r in mine if r["arm"] == arm) for arm in ARMS},
                     "reads_per_arm": REPEATS})
    totals = {arm: sum(r["correct"] for r in reads if r["arm"] == arm) for arm in ARMS}
    return {"pages": rows, "right": totals, "reads_per_arm": REPEATS * len(keys),
            "usd": str(sum(Decimal(r["cost_usd"]) for r in reads))}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m eval.whatif.reread", description=__doc__.splitlines()[0])
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--yes", action="store_true", help="spend without the typed confirmation")
    ap.add_argument("--json", action="store_true", help="record the summary in eval/whatif/options.json")
    ap.add_argument("--from-saved", action="store_true", help=f"summarise {OUT}/reads.json again; no API")
    args = ap.parse_args(argv)
    if args.from_saved:
        reads = json.loads((OUT / "reads.json").read_text(encoding="utf-8"))
    else:
        pricing = load_pricing()
        ps = pages()
        usd = estimate_usd(ps, pricing)
        print(f"{len(ps)} regressed pages x {REPEATS} reads x {len(ARMS)} arms = {len(ps) * REPEATS * len(ARMS)} "
              f"live requests, {MODEL}: up to ${usd:.3f} (₹{to_inr(usd, pricing):.2f}); eval spend so far "
              f"${spent_so_far():.2f}")
        for p in ps:
            print(f"  {p['file_id']} {p['doc']}.{p['field']} ({p['difficulty']}, {p['language']})")
        if args.estimate:
            return 0
        if not args.yes and input("Type yes to spend: ").strip().lower() != "yes":
            print("not confirmed; nothing spent")
            return 1
        load_dotenv()
        reads = asyncio.run(run(ps))
    s = summarise(reads)
    s["verdict"] = verdict(s, regressions(load_results(V1), load_results(V2))["by_doc"])
    print("| File | Field | " + " | ".join(f"{a}: right of {REPEATS}" for a in ARMS) + " |")
    print("|---|---|" + "---|" * len(ARMS))
    for r in s["pages"]:
        print(f"| {r['file_id']} | {r['field']} | " + " | ".join(str(r[a]) for a in ARMS) + " |")
    print("Total right: " + ", ".join(f"{a} {n}/{s['reads_per_arm']}" for a, n in s["right"].items())
          + f"; spent ${Decimal(s['usd']):.4f}")
    print(s["verdict"])
    if args.json:
        record("reread_regressions", s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
