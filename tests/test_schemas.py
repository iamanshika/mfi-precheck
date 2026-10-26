from decimal import Decimal

import pytest
from pydantic import ValidationError

from agent.schemas import Decision, DocType, ExtractedField
from rules.policy import evaluate, route_decision
from tests.factories import extraction, inputs, loan


@pytest.mark.parametrize("confidence", [-0.01, 1.01])
def test_confidence_must_be_between_0_and_1(confidence):
    with pytest.raises(ValidationError):
        ExtractedField(value="x", confidence=confidence, source_doc=DocType.IDENTITY)


def test_money_cannot_be_negative():
    with pytest.raises(ValidationError):
        loan(outstanding=-1)


def test_decision_round_trips_through_json(cfg):
    decision = route_decision(
        evaluate(inputs(loans=(loan(outstanding=190_000),)), cfg), extraction(cfg), cfg
    )
    assert decision.flags  # non-trivial: carries a flag with evidence
    assert Decision.model_validate_json(decision.model_dump_json()) == decision


def test_policy_inputs_keep_money_as_decimal():
    assert isinstance(inputs().household_monthly_income, Decimal)
