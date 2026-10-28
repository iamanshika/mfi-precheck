"""Where a passbook request's output tokens go: the visible JSON vs adaptive thinking.

    uv run python -m eval.whatif.tokens [--json]

Haiku 5.5 thinks adaptively; the thinking text is omitted from the response by
default but its tokens are billed as output. For each passbook request in v1
and in the deskew arm (same 79 medium and hard files), the visible JSON is
counted with count_tokens (free) and thinking = output_tokens - JSON tokens.
Input tokens are compared too (deskew keeps the image size, so they should match).
"""

from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

import anthropic
from dotenv import load_dotenv

from eval import RESULTS_DIR, label, subsets
from eval.whatif import record

RUNS = {"v1": "claude-haiku-5-5_batch_all", "deskew": "claude-haiku-5-5_batch_medium_hard_pb_deskew"}
MODEL = "claude-haiku-5-5"


def _overhead(client) -> int:
    return client.messages.count_tokens(model=MODEL, messages=[{"role": "user", "content": "x"}]).input_tokens - 1


def split(client, run: str, ids: list[str], overhead: int) -> dict[str, dict]:
    out = {}
    for f in ids:
        p = RESULTS_DIR / run / "raw" / f"{f}__passbook.json"
        if not p.exists():
            continue
        m = json.loads(p.read_text(encoding="utf-8"))
        text = "".join(b.get("text", "") for b in m["content"] if b["type"] == "text")
        n = client.messages.count_tokens(model=MODEL, messages=[{"role": "user", "content": text}]).input_tokens
        json_tokens = n - overhead
        out[f] = {"input": m["usage"]["input_tokens"], "output": m["usage"]["output_tokens"],
                  "json": json_tokens, "thinking": m["usage"]["output_tokens"] - json_tokens}
    return out


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="python -m eval.whatif.tokens", description=__doc__.splitlines()[0])
    p.add_argument("--json", action="store_true", help="record the numbers in eval/whatif/options.json")
    args = p.parse_args(argv)
    load_dotenv()
    client = anthropic.Anthropic()
    overhead = _overhead(client)
    ids = subsets.get("medium_hard")
    per = {name: split(client, run, ids, overhead) for name, run in RUNS.items()}
    both = sorted(set(per["v1"]) & set(per["deskew"]))
    table = {}
    for diff in ("medium", "hard", "all"):
        fs = [f for f in both if diff == "all" or label(f)["difficulty"] == diff]
        table[diff] = {name: {k: round(statistics.fmean(per[name][f][k] for f in fs))
                              for k in ("input", "output", "json", "thinking")} | {"requests": len(fs)}
                       for name in RUNS}
    print("| Difficulty | Run | Requests | Input | Output | of which JSON | of which thinking |")
    print("|---|---|---|---|---|---|---|")
    for diff, rows in table.items():
        for name, r in rows.items():
            print(f"| {diff} | {name} | {r['requests']} | {r['input']:,} | {r['output']:,} | {r['json']:,} | "
                  f"{r['thinking']:,} |")
    if args.json:
        record("passbook_token_split", {"runs": RUNS, "model": MODEL, "means": table,
                                        "method": "JSON tokens by count_tokens on the response text; "
                                                  "thinking = output_tokens - JSON tokens"})


if __name__ == "__main__":
    main()
