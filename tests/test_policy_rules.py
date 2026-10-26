"""Boundary tests for R1, R3, R4, P1 and P2. R2 has its own file."""

from datetime import date
from decimal import Decimal

import pytest

from agent.schemas import Frequency
from rules.policy import (
    age_on,
    check_p1,
    check_p2,
    check_r1,
    check_r3,
    check_r4,
    evaluate,
    inr,
)
from tests.factories import APPLICATION_DATE, THIS_LENDER, inputs, loan, proposed, retail


# --- formatting -------------------------------------------------------------

@pytest.mark.parametrize(
    ("amount", "text"),
    [
        (Decimal(500), "₹500"),
        (Decimal(1200), "₹1,200"),
        (Decimal(300000), "₹3,00,000"),
        (Decimal(12345678), "₹1,23,45,678"),
        (Decimal("4333.333"), "₹4,333.33"),
    ],
)
def test_inr_uses_indian_grouping(amount, text):
    assert inr(amount) == text


# --- R1: annual household income <= ₹3,00,000 -------------------------------

R1_CAP = Decimal(300_000)


@pytest.mark.parametrize(
    ("monthly", "passed"),
    [
        ("24999.99", True),   # ₹2,99,999.88 a year
        ("25000", True),      # exactly ₹3,00,000
        ("25000.01", False),  # ₹3,00,000.12
    ],
)
def test_r1_boundary(monthly, passed):
    result = check_r1(Decimal(monthly), R1_CAP)
    assert result.rule_id == "R1"
    assert result.passed is passed


def test_r1_evidence_shows_annualisation():
    result = check_r1(Decimal(25_000), R1_CAP)
    assert result.computed == "₹3,00,000"
    assert result.evidence[0].source_doc == "income_assessment"
    assert result.evidence[0].field == "household_monthly_income"
    assert "× 12" in result.evidence[0].detail


# --- R3: microfinance lenders incl. this one <= 3 ---------------------------

def test_r3_two_existing_plus_new_is_three_and_passes():
    loans = [loan(lender="Synthetic MFI A"), loan(lender="Synthetic MFI B")]
    result = check_r3(loans, proposed(), 3)
    assert result.passed
    assert result.computed.startswith("3 ")


def test_r3_three_existing_plus_new_is_four_and_breaches():
    loans = [loan(lender=f"Synthetic MFI {x}") for x in "ABC"]
    result = check_r3(loans, proposed(), 3)
    assert not result.passed
    assert result.computed.startswith("4 ")


def test_r3_counts_a_lender_with_two_loans_once():
    loans = [
        loan(lender="Synthetic MFI A"),
        loan(lender="  synthetic   MFI a "),
        loan(lender="Synthetic MFI B"),
    ]
    assert check_r3(loans, proposed(), 3).passed


def test_r3_ignores_retail_lenders():
    loans = [
        loan(lender="Synthetic MFI A"),
        loan(lender="Synthetic MFI B"),
        retail(lender="Synthetic Retail Bank"),
        retail(lender="Synthetic Consumer Finance"),
    ]
    assert check_r3(loans, proposed(), 3).passed


def test_r3_does_not_double_count_this_lender():
    loans = [
        loan(lender="Synthetic MFI A"),
        loan(lender="Synthetic MFI B"),
        loan(lender=THIS_LENDER),
    ]
    assert check_r3(loans, proposed(), 3).passed


def test_r3_evidence_points_at_bureau_rows():
    loans = [retail(), loan(lender="Synthetic MFI A")]
    evidence = check_r3(loans, proposed(), 3).evidence
    assert evidence[0].source_doc == "bureau.json"
    assert evidence[0].field == "loans[1].lender"
    assert evidence[-1].source_doc == "proposed_loan"


# --- R4: MFI + unsecured retail outstanding + this loan <= ₹2,00,000 --------

R4_CAP = Decimal(200_000)


@pytest.mark.parametrize(("amount", "passed"), [(50_000, True), (50_001, False)])
def test_r4_boundary_includes_new_loan(amount, passed):
    loans = [loan(outstanding=100_000), retail(outstanding=50_000)]
    result = check_r4(loans, proposed(amount=amount), R4_CAP)
    assert result.passed is passed


def test_r4_excludes_secured_retail():
    loans = [loan(outstanding=100_000), retail(outstanding=500_000, secured=True)]
    result = check_r4(loans, proposed(amount=50_000), R4_CAP)
    assert result.passed
    assert result.computed == "₹1,50,000"


def test_r4_includes_unsecured_retail():
    without = check_r4([loan(outstanding=100_000)], proposed(amount=50_000), R4_CAP)
    with_retail = check_r4(
        [loan(outstanding=100_000), retail(outstanding=60_000)],
        proposed(amount=50_000),
        R4_CAP,
    )
    assert without.passed
    assert not with_retail.passed
    assert with_retail.computed == "₹2,10,000"


# --- P1: age 18–60 on the application date ----------------------------------

@pytest.mark.parametrize(
    ("dob", "on", "age"),
    [
        (date(2008, 10, 27), APPLICATION_DATE, 17),
        (date(2008, 10, 26), APPLICATION_DATE, 18),
        (date(2008, 2, 29), date(2026, 2, 28), 17),  # leap-day birthday: not yet 18
        (date(2008, 2, 29), date(2026, 3, 1), 18),
    ],
)
def test_age_on(dob, on, age):
    assert age_on(dob, on) == age


@pytest.mark.parametrize(
    ("dob", "passed"),
    [
        (date(2008, 10, 27), False),  # day before 18th birthday
        (date(2008, 10, 26), True),   # 18th birthday
        (date(1965, 10, 27), True),   # 60, a day before turning 61
        (date(1965, 10, 26), False),  # 61st birthday
    ],
)
def test_p1_boundary(dob, passed):
    result = check_p1(dob, APPLICATION_DATE, 18, 60)
    assert result.passed is passed
    assert result.evidence[0].source_doc == "identity"


# --- P2: |declared − mean passbook inflow| / declared <= 30% ----------------

P2_MAX = Decimal("0.30")


@pytest.mark.parametrize(
    ("inflows", "passed"),
    [
        (["7000", "7000", "7000"], True),     # exactly 30% below
        (["13000", "13000", "13000"], True),  # exactly 30% above
        (["5000", "9000"], True),             # mean of 7000 is what counts
        (["6999", "6999"], False),
        (["13001", "13001"], False),
    ],
)
def test_p2_boundary(inflows, passed):
    result = check_p2(Decimal(10_000), [Decimal(x) for x in inflows], P2_MAX)
    assert result.passed is passed


def test_p2_zero_declared_income_breaches():
    result = check_p2(Decimal(0), [Decimal(5_000)], P2_MAX)
    assert not result.passed
    assert result.computed == "n/a"


# --- evaluate() -------------------------------------------------------------

def test_clean_file_runs_and_passes_every_rule(cfg):
    results = evaluate(inputs(), cfg)
    assert [r.rule_id for r in results] == ["R1", "R2", "R3", "R4", "P1", "P2"]
    assert all(r.passed for r in results)


def test_rules_with_missing_inputs_are_skipped(cfg):
    """Missing required fields escalate through confidence_flags, not here."""
    assert [r.rule_id for r in evaluate(inputs(income=None), cfg)] == ["R3", "R4", "P1"]
    assert "P1" not in [r.rule_id for r in evaluate(inputs(dob=None), cfg)]
    assert "P2" not in [r.rule_id for r in evaluate(inputs(inflows=()), cfg)]


def test_evaluate_uses_configured_thresholds(cfg):
    weekly_heavy = inputs(income=10_000, new=proposed(1_200, Frequency.WEEKLY))
    by_rule = {r.rule_id: r for r in evaluate(weekly_heavy, cfg)}
    assert not by_rule["R2"].passed
    assert by_rule["R2"].threshold == "≤ 50.0% of household income"
