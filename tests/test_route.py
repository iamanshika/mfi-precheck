"""route_decision(): precedence ESCALATE > RETURN > READY, and low-confidence escalation."""

from agent.schemas import DocType, Evidence, Flag, Frequency, Route, Severity
from rules.policy import evaluate, route_decision
from tests.factories import extraction, field, inputs, loan, proposed

APP = DocType.APPLICATION_FORM
INCOME = DocType.INCOME_ASSESSMENT


def decide(cfg, policy_inputs=None, ext=None, extra_flags=()):
    return route_decision(
        evaluate(policy_inputs or inputs(), cfg),
        ext or extraction(cfg),
        cfg,
        extra_flags,
    )


def tamper_flag() -> Flag:
    return Flag(
        code="D10",
        rule_id="INTEGRITY",
        severity=Severity.ESCALATE,
        message="Loan amount digits look overwritten.",
        evidence=[
            Evidence(
                source_doc=APP,
                field="loan_amount",
                value="₹58,000",
                detail="second digit differs in stroke weight",
            )
        ],
    )


# --- precedence -------------------------------------------------------------

def test_clean_file_is_ready(cfg):
    decision = decide(cfg)
    assert decision.route is Route.READY
    assert decision.flags == []
    assert decision.reasons_for_field_officer == []
    assert decision.needs_human_because == []
    assert decision.file_id == "SYN-TEST-001"
    assert decision.profile == "rbi_mfin"
    assert len(decision.rule_results) == 6


def test_hard_rule_breach_returns(cfg):
    breach = inputs(income=10_000, inflows=(10_000,), new=proposed(1_200, Frequency.WEEKLY))
    decision = decide(cfg, breach)
    assert decision.route is Route.RETURN
    assert [(f.code, f.rule_id) for f in decision.flags] == [("D5", "R2")]
    assert decision.reasons_for_field_officer == [decision.flags[0].message]
    assert decision.needs_human_because == []
    assert decision.flags[0].evidence  # every flag carries evidence


def test_escalate_beats_return_and_keeps_both_flags(cfg):
    # R2 breach (RETURN) and passbook inflows far from declared income (P2, ESCALATE).
    both = inputs(
        income=10_000, inflows=(2_000, 2_000), new=proposed(1_200, Frequency.WEEKLY)
    )
    decision = decide(cfg, both)
    assert decision.route is Route.ESCALATE
    assert {f.code for f in decision.flags} == {"D5", "D8"}
    assert len(decision.reasons_for_field_officer) == 1
    assert len(decision.needs_human_because) == 1


def test_extra_flags_from_cross_checks_take_part_in_precedence(cfg):
    over_indebted = inputs(loans=(loan(outstanding=180_000),))
    decision = decide(cfg, over_indebted, extra_flags=[tamper_flag()])
    assert decision.route is Route.ESCALATE
    assert {f.code for f in decision.flags} == {"D7", "D10"}


def test_info_flags_do_not_change_the_route(cfg):
    note = tamper_flag().model_copy(update={"code": "NOTE", "severity": Severity.INFO})
    decision = decide(cfg, extra_flags=[note])
    assert decision.route is Route.READY
    assert decision.flags == [note]


# --- low-confidence escalation ----------------------------------------------

def test_confidence_exactly_at_threshold_is_not_low(cfg):
    assert cfg.confidence_threshold == 0.75
    decision = decide(cfg, ext=extraction(cfg, confidence=0.75))
    assert decision.route is Route.READY


def test_required_field_below_threshold_escalates(cfg):
    ext = extraction(cfg, fields={(INCOME, "household_monthly_income"): field("12000", 0.7499, INCOME)})
    decision = decide(cfg, ext=ext)
    assert decision.route is Route.ESCALATE
    [flag] = decision.flags
    assert (flag.code, flag.rule_id, flag.severity) == ("LOW_CONF", "CONF", Severity.ESCALATE)
    assert flag.evidence[0].source_doc == INCOME
    assert flag.evidence[0].field == "household_monthly_income"
    assert flag.evidence[0].value == "12000"
    assert "0.75" in flag.evidence[0].detail
    assert decision.needs_human_because == [flag.message]


def test_low_confidence_on_optional_field_is_ignored(cfg):
    ext = extraction(cfg, fields={(APP, "officer_remarks"): field("ok", 0.2, APP)})
    assert decide(cfg, ext=ext).route is Route.READY


def test_required_field_not_found_escalates(cfg):
    ext = extraction(cfg, fields={(APP, "dob"): None})
    decision = decide(cfg, ext=ext)
    assert decision.route is Route.ESCALATE
    assert decision.flags[0].evidence[0].value == "not found"


def test_required_field_with_null_value_escalates(cfg):
    ext = extraction(cfg, fields={(APP, "dob"): field(None, 0.9, APP)})
    assert decide(cfg, ext=ext).route is Route.ESCALATE


def test_missing_document_is_left_to_the_completeness_check(cfg):
    """A whole missing document is D1 (RETURN), raised by the Stage 3 cross-checks, not LOW_CONF."""
    decision = decide(cfg, ext=extraction(cfg, drop_docs=(DocType.PASSBOOK,)))
    assert decision.route is Route.READY


def test_low_confidence_escalates_even_with_a_return_breach(cfg):
    ext = extraction(cfg, fields={(APP, "dob"): field("1990-01-01", 0.5, APP)})
    over_cap = inputs(income=30_000, inflows=(30_000,))  # R1 breach: ₹3,60,000/year
    decision = decide(cfg, over_cap, ext=ext)
    assert decision.route is Route.ESCALATE
    assert {f.code for f in decision.flags} == {"D4", "LOW_CONF"}
