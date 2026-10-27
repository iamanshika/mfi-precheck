"""CLI: python -m agent.run <file_id> [<file_id> ...] --model claude-haiku-5-5

--compare reads data/labels/<file_id>.json *after* the decision is made and
prints the ground truth alongside; the label never feeds the agent.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from dotenv import load_dotenv

from agent.orchestrator import DATA_DIR, DEFAULT_EFFORT, DEFAULT_MODEL, RunResult, run_file_async
from agent.schemas import Route

LABELS_DIR = DATA_DIR.parent / "labels"
SHORT = {Route.READY: "READY", Route.RETURN: "RETURN", Route.ESCALATE: "ESCALATE"}


def _label(file_id: str) -> dict:
    return json.loads((LABELS_DIR / f"{file_id}.json").read_text(encoding="utf-8"))


def print_result(r: RunResult) -> None:
    d = r.decision
    print(f"\n=== {r.file_id}: {d.route.value}  ({r.model}, effort {r.effort}, {r.prompt_version}, profile {r.profile})")
    for f in d.flags:
        print(f"  [{f.severity.value:8}] {f.code:8} {f.rule_id:10} {f.message}")
        for e in f.evidence:
            detail = f"  ({e.detail})" if e.detail else ""
            print(f"               - {e.source_doc}.{e.field} = {e.value}{detail}")
    if d.officer_notes:
        print("  Notes for the field officer:")
        for n in d.officer_notes:
            print(f"    EN: {n.en}\n    HI: {n.hi}")
    for doc in r.documents:
        if doc.error:
            print(f"  ! {doc.doc_type.value}: {doc.error}")
    u = r.usage
    print(f"  tokens in {u.input_tokens:,} / out {u.output_tokens:,} · {r.latency_s:.1f}s · "
          f"₹{r.cost_inr:.4f} (${r.cost_usd:.5f})")
    print(f"  log: {r.log_path}")


def print_comparison(results: list[RunResult]) -> None:
    print("\n| File | Lang / difficulty | Expected | Agent | Expected defects | Flags raised | ₹ | Latency |")
    print("|---|---|---|---|---|---|---|---|")
    for r in results:
        label = _label(r.file_id)
        expected = Route(label["expected_route"])
        defects = [d["code"] + (f":{d['variant']}" if d["variant"] else "") for d in label["defects"]]
        defects += ["D2v trap"] if label["d2v_trap"] else []
        flags = sorted({f"{f.code} ({f.rule_id})" for f in r.decision.flags})
        mark = "✓" if r.decision.route is expected else "✗"
        print(f"| {r.file_id} | {label['language']} / {label['difficulty']} | {SHORT[expected]} | "
              f"{SHORT[r.decision.route]} {mark} | {', '.join(defects) or 'none'} | "
              f"{', '.join(flags) or 'none'} | {r.cost_inr:.3f} | {r.latency_s:.1f}s |")


async def _main(args: argparse.Namespace) -> list[RunResult]:
    results = []
    for file_id in args.file_ids:  # files in sequence; documents within a file in parallel
        results.append(await run_file_async(file_id, args.model, profile=args.profile, effort=args.effort))
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m agent.run", description=__doc__.splitlines()[0])
    parser.add_argument("file_ids", nargs="+", help="e.g. SYN-F013")
    parser.add_argument("--model", default=DEFAULT_MODEL)
    parser.add_argument("--profile", default=None, help="rule profile from rules/config.yaml (default: its default_profile)")
    parser.add_argument("--effort", default=DEFAULT_EFFORT, choices=["low", "medium", "high", "xhigh", "max"])
    parser.add_argument("--compare", action="store_true", help="show the ground-truth label next to each decision")
    parser.add_argument("--json", action="store_true", help="print the full RunResult JSON instead")
    args = parser.parse_args(argv)

    load_dotenv()
    results = asyncio.run(_main(args))
    for r in results:
        if args.json:
            print(r.model_dump_json(indent=2))
        else:
            print_result(r)
    if args.compare:
        print_comparison(results)
    return 0


if __name__ == "__main__":
    sys.exit(main())
