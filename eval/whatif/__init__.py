"""Offline what-ifs for the v2 passbook decision: no API calls, stored extractions only.

- balance: (a) derive deposits from balance changes, amount columns as a cross-check
- realign: (d) re-pair dates with amounts when the particulars show rows one off
- hybrid:  (c) Sonnet reads the passbook, Haiku the rest, with and without (d)

Each script prints its numbers and, with --json, records them in
eval/whatif/options.json, which report.py reads. These are estimates made by
re-running the decision code on extractions the model already returned; none of
the options was shipped in v2 (see report.md, "Options evaluated, not shipped").
"""

from __future__ import annotations

import json
from pathlib import Path

from agent.schemas import Route
from eval.metrics import expected_route

OPTIONS_PATH = Path(__file__).with_name("options.json")


def route_stats(routes: dict[str, Route]) -> dict:
    n = len(routes)
    return {"files": n,
            "route_correct": sum(r is expected_route(f) for f, r in routes.items()),
            "escalated": sum(r is Route.ESCALATE for r in routes.values())}


def record(key: str, data: dict, path: Path = OPTIONS_PATH) -> None:
    """Merge one option's numbers into options.json."""
    options = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    options[key] = data
    path.write_text(json.dumps(options, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def load_options(path: Path = OPTIONS_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
