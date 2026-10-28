"""run_file(): one borrower file from scans to a routed Decision.

1. load file.json and bureau.json directly (structured data never goes through the model)
2. extract every scanned document in parallel, one Claude call each
3. cross-check the documents in code
4. apply the rules and route (rules.policy)
5. write plain-language notes for the field officer
6. log tokens, latency, ₹ cost, model and prompt version to runs/
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import anthropic
from pydantic import BaseModel

from agent import crosscheck, reasons
from agent.client import DocCall, Prompt, extract_document, load_prompt
from agent.preprocess import PREPROCESS_VERSION
from agent.cost import TokenUsage, load_pricing, request_cost_usd, to_inr
from agent.extract_models import to_document_extraction
from agent.schemas import (
    BorrowerFile,
    BureauReport,
    Decision,
    DocType,
    DocumentExtraction,
    Extraction,
    ProposedLoan,
)
from rules.config import PolicyConfig, load_policy_config
from rules.policy import PolicyInputs, evaluate, route_decision

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data" / "files"
RUNS_DIR = ROOT / "runs"
DEFAULT_MODEL = "claude-haiku-5-5"
DEFAULT_EFFORT = "medium"
DEFAULT_PREPROCESS = PREPROCESS_VERSION  # v2: deskew every page before extraction


class DocRun(BaseModel):
    doc_type: DocType
    latency_s: float
    usage: TokenUsage
    cost_inr: Decimal
    request_id: str | None
    stop_reason: str | None
    error: str | None
    deskew_deg: float | None = None  # None: not preprocessed (v1 results)


class RunResult(BaseModel):
    run_id: str
    file_id: str
    model: str
    effort: str
    prompt_version: str
    profile: str
    started_at: datetime
    latency_s: float  # wall clock for the whole file; 0 for batch runs (queue time is not latency)
    usage: TokenUsage
    cost_usd: Decimal
    cost_inr: Decimal
    documents: list[DocRun]
    extraction: Extraction
    decision: Decision
    batch: bool = False  # Message Batches run: batch_discount applied to cost
    batch_id: str | None = None
    preprocess: str | None = None  # None for v1 results, which sent the scans as they are
    log_path: str | None = None


def load_file(file_id: str, data_dir: Path = DATA_DIR) -> BorrowerFile:
    folder = data_dir / file_id
    meta = json.loads((folder / "file.json").read_text(encoding="utf-8"))
    bureau = BureauReport.model_validate_json((folder / "bureau.json").read_text(encoding="utf-8"))
    return BorrowerFile(
        file_id=meta["file_id"],
        document_paths={d: folder / f"{d.value}.png" for d in DocType if (folder / f"{d.value}.png").exists()},
        bureau=bureau,
        proposed_loan=ProposedLoan.model_validate(meta["proposed_loan"]),
        application_date=meta["application_date"],
    )


def _document(call: DocCall) -> DocumentExtraction:
    if call.output is None:
        # No fields: every required field on this page escalates as unread.
        return DocumentExtraction(doc_type=call.doc_type, error=call.error)
    return to_document_extraction(call.doc_type, call.output)


def _value(extraction: Extraction, doc: DocType, name: str):
    d = extraction.documents.get(doc)
    f = d.fields.get(name) if d else None
    return f.value if f is not None else None


def policy_inputs(file: BorrowerFile, extraction: Extraction, inflows: list[int] | None) -> PolicyInputs:
    """Income from the income assessment (never the passbook); DOB from the
    identity document, or the form if the identity document is missing."""
    income = _value(extraction, DocType.INCOME_ASSESSMENT, "household_monthly_income")
    dob = _value(extraction, DocType.IDENTITY, "dob") or _value(extraction, DocType.APPLICATION_FORM, "dob")
    return PolicyInputs(
        household_monthly_income=Decimal(income) if income is not None else None,
        dob=dob,
        application_date=file.application_date,
        passbook_monthly_inflows=[Decimal(x) for x in inflows or []],
        bureau=file.bureau,
        proposed_loan=file.proposed_loan,
    )


def decide(file: BorrowerFile, extraction: Extraction, cfg: PolicyConfig) -> Decision:
    """Everything after extraction. Pure code: no model calls."""
    passbook = extraction.documents.get(DocType.PASSBOOK)
    inflows = crosscheck.passbook_inflows(passbook) if passbook else None
    if inflows is not None:
        passbook.fields["monthly_inflows"] = inflows
    flags = crosscheck.run_crosschecks(file, extraction, cfg)
    rule_results = evaluate(policy_inputs(file, extraction, inflows.value if inflows else None), cfg)
    decision = route_decision(rule_results, extraction, cfg, extra_flags=flags)
    decision.officer_notes = reasons.officer_notes(decision, cfg)
    return decision


async def run_file_async(
    file_id: str,
    model: str = DEFAULT_MODEL,
    *,
    profile: str | None = None,
    effort: str = DEFAULT_EFFORT,
    prompt: Prompt | None = None,
    client: anthropic.AsyncAnthropic | None = None,
    data_dir: Path = DATA_DIR,
    runs_dir: Path | None = RUNS_DIR,
    preprocess: str | None = DEFAULT_PREPROCESS,
) -> RunResult:
    cfg = load_policy_config(profile=profile)
    prompt = prompt or load_prompt()
    pricing = load_pricing()
    file = load_file(file_id, data_dir)
    started = datetime.now(UTC)
    t0 = time.perf_counter()

    own_client = client is None
    client = client or anthropic.AsyncAnthropic()
    try:
        calls = await asyncio.gather(*(
            extract_document(client, model, doc, path, prompt, effort, preprocess)
            for doc, path in file.document_paths.items()
        ))
    finally:
        if own_client:
            await client.close()

    return assemble(file, list(calls), model=model, effort=effort, prompt=prompt, cfg=cfg,
                    pricing=pricing, started=started, latency_s=time.perf_counter() - t0,
                    runs_dir=runs_dir, preprocess=preprocess)


def assemble(
    file: BorrowerFile,
    calls: list[DocCall],
    *,
    model: str,
    effort: str,
    prompt: Prompt,
    cfg: PolicyConfig,
    pricing: dict,
    started: datetime,
    latency_s: float,
    batch: bool = False,
    batch_id: str | None = None,
    runs_dir: Path | None = RUNS_DIR,
    preprocess: str | None = None,
) -> RunResult:
    """Steps 3-6 for one file, from its extraction calls (live or batch)."""
    extraction = Extraction(
        file_id=file.file_id,
        documents={c.doc_type: _document(c) for c in calls},
        model=model,
        prompt_version=prompt.version,
    )
    decision = decide(file, extraction, cfg)

    docs = []
    usd = Decimal(0)
    for c in calls:
        cost = request_cost_usd(c.usage, model, pricing, batch=batch)
        usd += cost
        docs.append(DocRun(doc_type=c.doc_type, latency_s=round(c.latency_s, 3), usage=c.usage,
                           cost_inr=round(to_inr(cost, pricing), 4), request_id=c.request_id,
                           stop_reason=c.stop_reason, error=c.error, deskew_deg=c.deskew_deg))

    result = RunResult(
        run_id=f"{started:%Y%m%dT%H%M%S%fZ}_{file.file_id}_{model}",
        file_id=file.file_id,
        model=model,
        effort=effort,
        prompt_version=prompt.version,
        profile=cfg.profile,
        started_at=started,
        latency_s=round(latency_s, 3),
        usage=sum((c.usage for c in calls), TokenUsage()),
        cost_usd=round(usd, 6),
        cost_inr=round(to_inr(usd, pricing), 4),
        documents=docs,
        extraction=extraction,
        decision=decision,
        batch=batch,
        batch_id=batch_id,
        preprocess=preprocess,
    )
    if runs_dir is not None:
        runs_dir.mkdir(parents=True, exist_ok=True)
        path = runs_dir / f"{result.run_id}.json"
        result.log_path = str(path)
        path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
    return result


def run_file(file_id: str, model: str = DEFAULT_MODEL, **kwargs) -> RunResult:
    return asyncio.run(run_file_async(file_id, model, **kwargs))
