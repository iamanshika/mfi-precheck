"""Run the agent over a file set and save one RunResult per file.

    python -m eval.run_eval --model claude-haiku-5-5 --mode batch --files all --estimate
    python -m eval.run_eval --model claude-haiku-5-5 --mode batch --files all
    python -m eval.run_eval --model claude-haiku-5-5 --mode live --files latency12
    python -m eval.run_eval --model claude-haiku-5-5 --mode batch --files medium_hard --docs passbook

Pages are deskewed before extraction (--preprocess deskew_v1, the agent's v2
default); --preprocess none sends the scans as they are, as v1 did. --docs
limits a batch run to some document types: its per-file routes are then not
file-level metrics (the other documents were never read), and report.py
refuses such a run as a headline input. --data-dir reads the scans from another
rendering of the same files (e.g. data/files_hires).

Batch mode (Message Batches API, batch_discount applied) is for metrics; live
mode is for latency. Results go to eval/results/<run_name>/<file_id>.json (and
run logs to runs/). Nothing is spent without printing an estimate first and
getting a typed "yes" (or --yes).

Resumable: rerun the same command. Files with a result are skipped; submitted
batches are polled again, never resubmitted; requests that errored or expired
are retried in a follow-up batch (MAX_ROUNDS in all), after which the document
counts as an extraction failure and the file escalates, as in production.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from collections.abc import Iterable, Iterator
from typing import Any

import anthropic
from anthropic.types import Message
from dotenv import load_dotenv

from agent.client import (
    DocCall,
    Prompt,
    batch_request,
    load_prompt,
    parse_batch_message,
)
from agent.cost import load_pricing
from agent.orchestrator import (
    DATA_DIR,
    DEFAULT_PREPROCESS,
    RUNS_DIR,
    RunResult,
    assemble,
    load_file,
    run_file_async,
)
from agent.preprocess import PREPROCESSORS
from agent.schemas import DocType
from eval import RESULTS_DIR, subsets
from eval.estimate import COUNT_SAMPLE, count_input_tokens, estimate, spent_so_far, token_profile
from rules.config import load_policy_config

EFFORT = "medium"  # pinned for both models so the comparison is like for like
FALLBACK_PROFILE_MODEL = "claude-haiku-5-5"  # token counts to assume for a model with no logs yet
MAX_ROUNDS = 3  # first submission plus two retry rounds
MAX_BATCH_BYTES = 150_000_000  # API limit is 256 MB per batch; images dominate the size
POLL_SECONDS = 30
LIVE_FILE_ATTEMPTS = 3


def custom_id(file_id: str, doc: DocType) -> str:
    return f"{file_id}__{doc.value}"


def split_custom_id(cid: str) -> tuple[str, DocType]:
    file_id, doc = cid.split("__")
    return file_id, DocType(doc)


# --- run directory state ------------------------------------------------------------

class RunDir:
    """eval/results/<run_name>/: state.json, raw/<custom_id>.json, <file_id>.json."""

    def __init__(self, path: Path):
        self.path = Path(path)
        self.raw = self.path / "raw"
        self.state_path = self.path / "state.json"

    def init(self, **meta: Any) -> dict:
        """Load state, or create it; refuse to mix models, modes or prompts in one run."""
        self.path.mkdir(parents=True, exist_ok=True)
        if self.state_path.exists():
            state = json.loads(self.state_path.read_text(encoding="utf-8"))
            clash = {k: (state.get(k), v) for k, v in meta.items() if k != "file_ids" and state.get(k) != v}
            if clash:
                raise SystemExit(f"{self.path} was started with different settings {clash}; use another --run-name")
            state["file_ids"] = sorted(set(state["file_ids"]) | set(meta["file_ids"]))
        else:
            state = {**meta, "created_at": datetime.now(UTC).isoformat(), "batches": [], "errors": {}}
        self.save(state)
        return state

    def save(self, state: dict) -> None:
        tmp = self.state_path.with_suffix(".tmp")
        tmp.write_text(json.dumps(state, indent=2), encoding="utf-8")
        tmp.replace(self.state_path)  # atomic: an interrupt never leaves half a state file

    def done(self, file_id: str) -> bool:
        return (self.path / f"{file_id}.json").exists()

    def write_result(self, result: RunResult) -> None:
        self.path.mkdir(parents=True, exist_ok=True)
        (self.path / f"{result.file_id}.json").write_text(result.model_dump_json(indent=2), encoding="utf-8")

    def has_raw(self, cid: str) -> bool:
        return (self.raw / f"{cid}.json").exists()

    def write_raw(self, cid: str, message: dict) -> None:
        self.raw.mkdir(exist_ok=True)
        (self.raw / f"{cid}.json").write_text(json.dumps(message), encoding="utf-8")

    def read_raw(self, cid: str) -> Message:
        return Message.model_validate_json((self.raw / f"{cid}.json").read_text(encoding="utf-8"))


# --- batch mode ---------------------------------------------------------------------

REQUEST_OVERHEAD_BYTES = 50_000  # prompt text and schema, on top of the image


def _request_size(params: dict) -> int:
    image = params["messages"][0]["content"][0]["source"]["data"]  # base64, as sent
    return len(image) + REQUEST_OVERHEAD_BYTES


def _chunks(requests: Iterable[dict]) -> Iterator[list[dict]]:
    """Group requests so no batch carries more than MAX_BATCH_BYTES. Lazy: a
    request is built (and its page deskewed) only when its batch is being
    filled, and is sized as it will be sent; requests are never all held at once."""
    current, size = [], 0
    for req in requests:
        n = _request_size(req["params"])
        if current and size + n > MAX_BATCH_BYTES:
            yield current
            current, size = [], 0
        current.append(req)
        size += n
    if current:
        yield current


def _collect(client: anthropic.Anthropic, run: RunDir, state: dict, batch: dict, poll_s: float) -> None:
    while (b := client.messages.batches.retrieve(batch["id"])).processing_status != "ended":
        c = b.request_counts
        print(f"  batch {batch['id']}: {b.processing_status}, processing {c.processing}, "
              f"succeeded {c.succeeded}, errored {c.errored}", flush=True)
        time.sleep(poll_s)
    for item in client.messages.batches.results(batch["id"]):  # any order: keyed by custom_id
        cid, result = item.custom_id, item.result
        if result.type == "succeeded":
            run.write_raw(cid, result.message.to_dict())
            state["errors"].pop(cid, None)
        else:
            detail = getattr(getattr(result, "error", None), "error", None)
            state["errors"][cid] = f"{result.type}: {getattr(detail, 'message', '') or result.type}"
    batch["collected"] = True
    run.save(state)


def run_batch(
    client: anthropic.Anthropic,
    run: RunDir,
    state: dict,
    *,
    model: str,
    prompt: Prompt,
    file_ids: list[str],
    data_dir: Path = DATA_DIR,
    runs_dir: Path | None = RUNS_DIR,
    profile: str | None = None,
    poll_s: float = POLL_SECONDS,
    preprocess: str | None = DEFAULT_PREPROCESS,
    docs: list[DocType] | None = None,
) -> list[RunResult]:
    files = {fid: load_file(fid, data_dir) for fid in file_ids if not run.done(fid)}
    if docs is not None:
        for f in files.values():
            f.document_paths = {d: p for d, p in f.document_paths.items() if d in docs}
        files = {fid: f for fid, f in files.items() if f.document_paths}
    wanted = {custom_id(fid, doc): path for fid, f in files.items() for doc, path in f.document_paths.items()}
    angles = state.setdefault("deskew_deg", {})  # a batch result can't carry the angle back

    def requests(cids: list[str]) -> Iterator[dict]:
        for cid in cids:
            params, angle = batch_request(model, split_custom_id(cid)[1], wanted[cid], prompt, EFFORT, preprocess)
            angles[cid] = angle
            yield {"custom_id": cid, "params": params}

    while True:
        for batch in state["batches"]:  # resume: poll what was already submitted
            if not batch["collected"]:
                _collect(client, run, state, batch, poll_s)
        missing = sorted(cid for cid in wanted if not run.has_raw(cid))
        rounds = max((b["round"] for b in state["batches"]), default=-1) + 1
        if not missing or rounds >= MAX_ROUNDS:
            break
        for chunk in _chunks(requests(missing)):
            created = client.messages.batches.create(requests=chunk)
            state["batches"].append({"id": created.id, "round": rounds, "collected": False,
                                     "custom_ids": [r["custom_id"] for r in chunk],
                                     "created_at": datetime.now(UTC).isoformat()})
            run.save(state)  # saved before polling, so an interrupt can't lead to a resubmit
            print(f"  submitted batch {created.id} (round {rounds}, {len(chunk)} requests)", flush=True)

    cfg = load_policy_config(profile=profile)
    pricing = load_pricing()
    first_batch: dict[str, str] = {}  # the batch each request was first submitted in
    for b in state["batches"]:
        for cid in b["custom_ids"]:
            first_batch.setdefault(cid, b["id"])
    results = []
    for fid, file in files.items():
        calls = []
        for doc in file.document_paths:
            cid = custom_id(fid, doc)
            if run.has_raw(cid):
                call = parse_batch_message(doc, run.read_raw(cid))
            else:
                call = DocCall(doc, None, error=state["errors"].get(cid, "no batch result"))
            call.deskew_deg = angles.get(cid)
            calls.append(call)
        first = min((first_batch[c] for d in file.document_paths if (c := custom_id(fid, d)) in first_batch),
                    key=[b["id"] for b in state["batches"]].index, default=None)
        result = assemble(file, calls, model=model, effort=EFFORT, prompt=prompt, cfg=cfg, pricing=pricing,
                          started=datetime.now(UTC), latency_s=0.0, batch=True, batch_id=first,
                          runs_dir=runs_dir, preprocess=preprocess)
        run.write_result(result)
        results.append(result)
    return results


# --- live mode ----------------------------------------------------------------------

async def run_live(
    run: RunDir,
    *,
    model: str,
    prompt: Prompt,
    file_ids: list[str],
    concurrency: int,
    client: anthropic.AsyncAnthropic | None = None,
    data_dir: Path = DATA_DIR,
    runs_dir: Path | None = RUNS_DIR,
    profile: str | None = None,
    preprocess: str | None = DEFAULT_PREPROCESS,
) -> list[RunResult]:
    own = client is None
    client = client or anthropic.AsyncAnthropic(max_retries=4)
    sem = asyncio.Semaphore(concurrency)
    results: list[RunResult] = []

    async def one(fid: str) -> None:
        async with sem:
            for attempt in range(1, LIVE_FILE_ATTEMPTS + 1):
                try:
                    r = await run_file_async(fid, model, profile=profile, effort=EFFORT, prompt=prompt,
                                             client=client, data_dir=data_dir, runs_dir=runs_dir,
                                             preprocess=preprocess)
                except Exception as e:  # noqa: BLE001 - retried, then reported, never silently dropped
                    print(f"  {fid}: attempt {attempt} failed: {type(e).__name__}: {e}", file=sys.stderr)
                    continue
                run.write_result(r)
                results.append(r)
                print(f"  {fid}: {r.decision.route.value} in {r.latency_s:.1f}s, ₹{r.cost_inr:.3f}", flush=True)
                return
            print(f"  {fid}: gave up after {LIVE_FILE_ATTEMPTS} attempts; rerun to resume", file=sys.stderr)

    try:
        await asyncio.gather(*(one(fid) for fid in file_ids if not run.done(fid)))
    finally:
        if own:
            await client.close()
    return results


# --- CLI ----------------------------------------------------------------------------

def _repo_relative(path: Path) -> str:
    root = DATA_DIR.parent.parent
    p = Path(path).resolve()
    return str(p.relative_to(root)) if p.is_relative_to(root) else str(p)


def _estimate(model: str, file_ids: list[str], batch: bool, docs: list[DocType] | None = None,
              data_dir: Path = DATA_DIR, preprocess: str | None = None):
    profile = token_profile(model)
    if profile.files == 0:
        profile = token_profile(FALLBACK_PROFILE_MODEL)
    if profile.files == 0:
        raise SystemExit(f"no run logs for {model} or {FALLBACK_PROFILE_MODEL} to estimate from")
    input_tokens = None
    if Path(data_dir) != DATA_DIR:  # other images than the logged runs read: count, don't assume
        load_dotenv()
        paths: dict[DocType, list[Path]] = {}
        for fid in file_ids:
            for doc, p in load_file(fid, data_dir).document_paths.items():
                if docs is None or doc in docs:
                    paths.setdefault(doc, []).append(p)
        input_tokens = count_input_tokens(anthropic.Anthropic(), model, paths, load_prompt(), preprocess)
    est = estimate(model, file_ids, batch=batch, profile=profile, docs=docs, input_tokens=input_tokens)
    if input_tokens:
        est.basis += (f"; input counted on {COUNT_SAMPLE} images per document type from {data_dir}; "
                      f"output tokens assumed unchanged by the image resolution")
    return est


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m eval.run_eval", description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True)
    parser.add_argument("--mode", choices=["batch", "live"], required=True)
    parser.add_argument("--files", default="all", help="file set from eval/subsets.json, or comma-separated IDs")
    parser.add_argument("--run-name", help="default: <model>_<mode>_<files>")
    parser.add_argument("--profile", default=None, help="rule profile (default: config default)")
    parser.add_argument("--concurrency", type=int, default=1,
                        help="live mode: files in parallel (default 1, so latency isn't inflated)")
    parser.add_argument("--preprocess", choices=[*PREPROCESSORS, "none"], default=DEFAULT_PREPROCESS,
                        help=f"image preprocessing before extraction (default {DEFAULT_PREPROCESS}; none = as v1)")
    parser.add_argument("--docs", help="batch mode: only these document types, comma-separated (e.g. passbook)")
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR,
                        help="where the scans are read from (default data/files); the estimate counts tokens "
                             "on these images when it isn't the default")
    parser.add_argument("--estimate", action="store_true", help="print the cost estimate and exit")
    parser.add_argument("--yes", action="store_true", help="skip the typed confirmation")
    parser.add_argument("--max-usd", type=Decimal, default=Decimal(10), help="refuse if this run's high estimate is above")
    parser.add_argument("--budget-usd", type=Decimal, default=Decimal(10),
                        help="refuse if eval spend so far plus this run's high estimate is above")
    args = parser.parse_args(argv)
    preprocess = None if args.preprocess == "none" else args.preprocess
    docs = [DocType(d) for d in args.docs.split(",")] if args.docs else None
    if docs and args.mode != "batch":
        parser.error("--docs is for batch runs only")

    file_ids = args.files.split(",") if args.files.startswith("SYN-") else subsets.get(args.files)
    run_name = args.run_name or f"{args.model}_{args.mode}_{args.files if not args.files.startswith('SYN-') else 'custom'}"
    run = RunDir(RESULTS_DIR / run_name)
    todo = [f for f in file_ids if not run.done(f)]

    est = _estimate(args.model, todo, batch=args.mode == "batch", docs=docs, data_dir=args.data_dir,
                    preprocess=preprocess)
    spent = spent_so_far()
    print(f"Run {run_name}: {len(todo)} of {len(file_ids)} files still to do; preprocess {args.preprocess}"
          + (f"; documents {', '.join(d.value for d in docs)} only" if docs else "")
          + (f"; scans from {args.data_dir}" if args.data_dir != DATA_DIR else ""))
    print(f"Estimate: {est.line()}")
    print(f"  basis: {est.basis}")
    print(f"  FX ₹{est.usd_inr} per USD; eval spend so far ${spent:.2f} (from saved results; "
          f"the Anthropic Console is authoritative)")
    if args.estimate or not todo:
        return 0
    if est.high_usd > args.max_usd:
        print(f"refusing: high estimate ${est.high_usd:.2f} > --max-usd {args.max_usd}", file=sys.stderr)
        return 2
    if spent + est.high_usd > args.budget_usd:
        print(f"refusing: spent ${spent:.2f} + high estimate ${est.high_usd:.2f} > --budget-usd {args.budget_usd}",
              file=sys.stderr)
        return 2
    if not args.yes and input("Type yes to spend: ").strip().lower() != "yes":
        print("not confirmed; nothing spent")
        return 1

    load_dotenv()
    prompt = load_prompt()
    state = run.init(model=args.model, mode=args.mode, effort=EFFORT, prompt_version=prompt.version,
                     profile=args.profile, file_ids=file_ids, preprocess=preprocess,
                     docs=[d.value for d in docs] if docs else None,
                     data_dir=_repo_relative(args.data_dir))
    if args.mode == "batch":
        results = run_batch(anthropic.Anthropic(max_retries=4), run, state, model=args.model, prompt=prompt,
                            file_ids=todo, profile=args.profile, preprocess=preprocess, docs=docs,
                            data_dir=args.data_dir)
    else:
        results = asyncio.run(run_live(run, model=args.model, prompt=prompt, file_ids=todo,
                                       concurrency=args.concurrency, profile=args.profile,
                                       preprocess=preprocess, data_dir=args.data_dir))
    cost = sum((r.cost_usd for r in results), Decimal(0))
    left = [f for f in file_ids if not run.done(f)]
    print(f"Done: {len(results)} files this time, ${cost:.4f} (₹{cost * est.usd_inr:.2f}); "
          f"{len(left)} still to do{': rerun to resume' if left else ''}. Results in {run.path}")
    return 0 if not left else 1


if __name__ == "__main__":
    sys.exit(main())
