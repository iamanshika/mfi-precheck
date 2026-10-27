"""Everything after extraction, on all 120 labelled files: given a perfect
reading of every page, cross-checks + rules must reproduce the label exactly.
Any miss here is a code bug, not an extraction error."""

import pytest

from agent.orchestrator import decide
from agent.schemas import Route
from tests import oracle

FILE_IDS = oracle.all_file_ids()


def test_dataset_is_present():
    assert len(FILE_IDS) == 120


@pytest.mark.parametrize("file_id", FILE_IDS)
def test_perfect_extraction_reproduces_label(file_id, cfg):
    lbl = oracle.label(file_id)
    decision = decide(oracle.borrower_file(lbl), oracle.extraction(lbl), cfg)

    assert decision.route is Route(lbl["expected_route"])
    assert {f.code for f in decision.flags} == {d["code"] for d in lbl["defects"]}
    assert all(f.evidence for f in decision.flags)
    # Every RETURN flag reaches the field officer in both languages.
    returns = [f for f in decision.flags if f.severity.value == "return"]
    assert [(n.code, n.rule_id) for n in decision.officer_notes] == [(f.code, f.rule_id) for f in returns]
    assert all(n.en and n.hi for n in decision.officer_notes)
