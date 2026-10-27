"""Stage 4 eval harness: runs, metrics, calibration, failure analysis, report.

Labels are read only here, after a decision is made; they never feed the agent.
"""

from __future__ import annotations

import json
from functools import cache
from pathlib import Path

from agent.orchestrator import RunResult

ROOT = Path(__file__).resolve().parent.parent
EVAL_DIR = ROOT / "eval"
LABELS_DIR = ROOT / "data" / "labels"
RESULTS_DIR = EVAL_DIR / "results"

# Files used to develop and tune the Stage 3 agent. Reported with and without.
DEV_FILES = frozenset({"SYN-F003", "SYN-F011", "SYN-F012", "SYN-F013", "SYN-F023"})


@cache
def label(file_id: str) -> dict:
    return json.loads((LABELS_DIR / f"{file_id}.json").read_text(encoding="utf-8"))


def all_file_ids() -> list[str]:
    return sorted(p.stem for p in LABELS_DIR.glob("SYN-F*.json"))


def load_results(run_dir: Path) -> list[RunResult]:
    """One RunResult per file in an eval run directory, sorted by file ID."""
    return sorted(
        (RunResult.model_validate_json(p.read_text(encoding="utf-8"))
         for p in Path(run_dir).glob("SYN-F*.json")),
        key=lambda r: r.file_id,
    )
