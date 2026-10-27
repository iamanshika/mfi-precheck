"""RunResults built from ground-truth labels, for testing eval/ without the API.

Only curated files have their scans committed (see .gitignore), so these are
the files eval tests use: load_file() and batch requests need the images.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from agent.client import DocCall, load_prompt
from agent.cost import TokenUsage, load_pricing
from agent.orchestrator import RunResult, assemble
from agent.schemas import DocType
from rules.config import load_policy_config
from tests import oracle

CURATED = ("SYN-F003", "SYN-F004", "SYN-F012", "SYN-F013", "SYN-F027", "SYN-F030", "SYN-F040", "SYN-F063",
           "SYN-F070", "SYN-F084", "SYN-F092", "SYN-F099", "SYN-F107", "SYN-F112", "SYN-F118")
USAGE = TokenUsage(input_tokens=5_000, output_tokens=1_000)


def result(
    file_id: str,
    *,
    model: str = "claude-haiku-5-5",
    batch: bool = True,
    latency_s: float = 0.0,
    edit: Callable[[dict[DocType, object]], None] | None = None,
) -> RunResult:
    """A file as if the model returned `oracle.outputs` (optionally edited), put
    together by the real orchestrator.assemble(), then round-tripped through JSON
    like a saved result."""
    lb = oracle.label(file_id)
    outputs = oracle.outputs(lb)
    if edit:
        edit(outputs)
    calls = [DocCall(doc, out, usage=USAGE) for doc, out in outputs.items()]
    r = assemble(oracle.borrower_file(lb), calls, model=model, effort="medium", prompt=load_prompt(),
                 cfg=load_policy_config(), pricing=load_pricing(), started=datetime(2026, 10, 27, tzinfo=UTC),
                 latency_s=latency_s, batch=batch, batch_id="msgbatch_test" if batch else None, runs_dir=None)
    return RunResult.model_validate_json(r.model_dump_json())


def write(results: list[RunResult], run_dir: Path) -> Path:
    run_dir.mkdir(parents=True, exist_ok=True)
    for r in results:
        (run_dir / f"{r.file_id}.json").write_text(r.model_dump_json(), encoding="utf-8")
    return run_dir


def with_flags(r: RunResult, keep: Callable) -> RunResult:
    """A copy with only the flags `keep` accepts."""
    r = r.model_copy(deep=True)
    r.decision.flags = [f for f in r.decision.flags if keep(f)]
    return r

