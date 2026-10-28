"""Cost estimate for an eval run, printed before anything is spent.

Token counts per document type come from earlier run logs (runs/ and
eval/results/) for the same model: input at the mean, output at the mean (low)
and p90 (high). With no logs for the model, another model's logs are used and
the estimate says so. Optionally, input tokens are counted exactly with the
free count_tokens endpoint (an API call, but not a billed one).
"""

from __future__ import annotations

import json
import statistics
from collections import defaultdict
from datetime import UTC, datetime
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from agent.cost import TokenUsage, load_pricing, request_cost_usd, to_inr
from agent.orchestrator import RUNS_DIR, RunResult
from agent.schemas import DocType
from eval import RESULTS_DIR, label


@dataclass
class TokenProfile:
    """Per document type: input tokens and output tokens seen in logs."""

    model: str  # the model whose logs these are
    inputs: dict[DocType, list[int]] = field(default_factory=lambda: defaultdict(list))
    outputs: dict[DocType, list[int]] = field(default_factory=lambda: defaultdict(list))
    files: int = 0

    def input_mean(self, doc: DocType) -> float:
        return statistics.fmean(self.inputs[doc])

    def output_mean(self, doc: DocType) -> float:
        return statistics.fmean(self.outputs[doc])

    def output_p90(self, doc: DocType) -> float:
        xs = sorted(self.outputs[doc])
        return xs[-1] if len(xs) < 3 else statistics.quantiles(xs, n=10, method="inclusive")[-1]


def _logged_results(dirs: list[Path]) -> list[RunResult]:
    results = []
    for d in dirs:
        for path in sorted(Path(d).rglob("*.json")):
            try:
                results.append(RunResult.model_validate_json(path.read_text(encoding="utf-8")))
            except (ValidationError, ValueError):
                continue  # state.json, raw batch messages, other JSON
    return results


def token_profile(model: str, dirs: list[Path] | None = None) -> TokenProfile:
    """Every logged document call for `model` that produced output, counted once
    per run_id (a run is both in runs/ and in eval/results/)."""
    profile = TokenProfile(model=model)
    seen = set()
    for r in _logged_results(dirs or [RUNS_DIR, RESULTS_DIR]):
        if r.model != model or r.run_id in seen:
            continue
        seen.add(r.run_id)
        profile.files += 1
        for d in r.documents:
            if d.error is None:
                profile.inputs[d.doc_type].append(d.usage.input_tokens)
                profile.outputs[d.doc_type].append(d.usage.output_tokens)
    return profile


@dataclass
class Estimate:
    model: str
    files: int
    requests: int
    batch: bool
    low_usd: Decimal
    high_usd: Decimal
    usd_inr: Decimal
    basis: str

    @property
    def low_inr(self) -> Decimal:
        return self.low_usd * self.usd_inr

    @property
    def high_inr(self) -> Decimal:
        return self.high_usd * self.usd_inr

    def line(self) -> str:
        mode = "batch (discount applied)" if self.batch else "live"
        return (f"{self.model}, {self.files} files / {self.requests} requests, {mode}: "
                f"${self.low_usd:.2f}–{self.high_usd:.2f}  (₹{self.low_inr:,.0f}–{self.high_inr:,.0f})")


def estimate(
    model: str,
    file_ids: list[str],
    *,
    batch: bool,
    profile: TokenProfile,
    input_tokens: dict[DocType, float] | None = None,
    pricing: dict | None = None,
    docs: list[DocType] | None = None,
) -> Estimate:
    """Priced per request with the model's own prices, using `profile`'s token
    counts (which may come from another model's logs; see `basis`). `docs`
    limits the estimate to those document types."""
    pricing = pricing or load_pricing()
    low = high = Decimal(0)
    requests = 0
    for fid in file_ids:
        for doc_name in label(fid)["documents_present"]:
            doc = DocType(doc_name)
            if docs is not None and doc not in docs:
                continue
            n_in = round(input_tokens[doc] if input_tokens else profile.input_mean(doc))
            requests += 1
            low += request_cost_usd(TokenUsage(input_tokens=n_in, output_tokens=round(profile.output_mean(doc))),
                                    model, pricing, batch=batch)
            high += request_cost_usd(TokenUsage(input_tokens=n_in, output_tokens=round(profile.output_p90(doc))),
                                     model, pricing, batch=batch)
    basis = (f"output tokens per document type from {profile.files} logged {profile.model} files "
             f"(mean = low, p90 = high); input tokens from "
             f"{'count_tokens' if input_tokens else 'the same logs'}")
    if profile.model != model:
        basis += f". ASSUMPTION: no {model} logs yet, so {model} is assumed to use {profile.model}'s token counts"
    return Estimate(model=model, files=len(file_ids), requests=requests, batch=batch, low_usd=low,
                    high_usd=high, usd_inr=to_inr(Decimal(1), pricing), basis=basis)


COUNT_SAMPLE = 3  # images counted per document type


def count_input_tokens(client, model: str, paths: dict[DocType, list[Path]], prompt,
                       preprocess: str | None) -> dict[DocType, float]:
    """Mean input tokens per document type, from count_tokens on the exact
    requests (prompt, schema and preprocessed image) for a few of `paths`.
    Free; used when the images differ from the logged runs (e.g. high-res)."""
    from agent.client import batch_request

    out = {}
    for doc, ps in paths.items():
        counts = []
        for p in ps[:COUNT_SAMPLE]:
            params, _ = batch_request(model, doc, p, prompt, "medium", preprocess)
            counts.append(client.messages.count_tokens(
                model=model, system=params["system"], messages=params["messages"],
                output_config={"format": params["output_config"]["format"]}).input_tokens)
        out[doc] = statistics.fmean(counts)
    return out


LEDGER_NAME = "adhoc_spend.jsonl"  # billed calls that leave no RunResult (e.g. eval/whatif/reread.py)


def record_spend(source: str, usd: Decimal, requests: int, note: str = "",
                 results_dir: Path = RESULTS_DIR) -> None:
    """Append an ad-hoc billed call batch to the ledger, so the budget check counts it."""
    results_dir.mkdir(parents=True, exist_ok=True)
    entry = {"at": datetime.now(UTC).isoformat(timespec="seconds"), "source": source, "usd": str(usd),
             "requests": requests, "note": note}
    with (results_dir / LEDGER_NAME).open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry) + "\n")


def ledger_spend(results_dir: Path = RESULTS_DIR) -> Decimal:
    path = results_dir / LEDGER_NAME
    if not path.exists():
        return Decimal(0)
    return sum((Decimal(json.loads(line)["usd"]) for line in path.read_text(encoding="utf-8").splitlines()
                if line.strip()), Decimal(0))


def spent_so_far(results_dir: Path = RESULTS_DIR) -> Decimal:
    """Total cost of every eval run result on disk plus the ad-hoc ledger (the Stage 4 budget so far)."""
    return sum((r.cost_usd for r in _logged_results([results_dir])), Decimal(0)) + ledger_spend(results_dir)
