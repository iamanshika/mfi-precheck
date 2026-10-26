"""R2: all monthly repayment obligations (incl. this loan) <= 50% of monthly household income.

Microfinance loans mostly repay weekly or fortnightly. A naive check multiplies
weekly by 4 and fortnightly by 2, which understates the monthly burden by ~8%.
These tests pin the exact normalisation: weekly × 52/12, fortnightly × 26/12.
"""

from decimal import Decimal
from fractions import Fraction

import pytest

from agent.schemas import Frequency
from rules.policy import check_r2, monthly_equivalent
from tests.factories import loan, proposed, retail

HALF = Decimal("0.50")
W, F, M = Frequency.WEEKLY, Frequency.FORTNIGHTLY, Frequency.MONTHLY


@pytest.mark.parametrize(
    ("amount", "frequency", "monthly"),
    [
        (1200, W, Fraction(5200)),
        (1200, F, Fraction(2600)),
        (1200, M, Fraction(1200)),
        (1000, W, Fraction(13000, 3)),  # 4,333.33…, kept exact
    ],
)
def test_monthly_equivalent(amount, frequency, monthly):
    assert monthly_equivalent(Decimal(amount), frequency) == monthly


# --- boundary at exactly 50% ------------------------------------------------

@pytest.mark.parametrize(("new_instalment", "passed"), [(4_000, True), (4_001, False)])
def test_monthly_boundary(new_instalment, passed):
    result = check_r2(Decimal(20_000), [loan(6_000)], proposed(new_instalment), HALF)
    assert result.passed is passed


@pytest.mark.parametrize(("income", "passed"), [(10_400, True), (10_399, False)])
def test_weekly_boundary_is_exact(income, passed):
    # ₹1,200 weekly = ₹5,200/month exactly; 50% of ₹10,400 = ₹5,200.
    result = check_r2(Decimal(income), [], proposed(1_200, W), HALF)
    assert result.passed is passed


@pytest.mark.parametrize(("income", "passed"), [(5_200, True), (5_199, False)])
def test_fortnightly_boundary_is_exact(income, passed):
    # ₹1,200 fortnightly = ₹2,600/month exactly.
    result = check_r2(Decimal(income), [], proposed(1_200, F), HALF)
    assert result.passed is passed


# --- single frequencies -----------------------------------------------------

def test_weekly_only():
    result = check_r2(Decimal(20_000), [loan(1_000, W)], proposed(1_000, W), HALF)
    assert result.passed
    assert result.computed == "₹8,666.67/month (43.3%)"


def test_fortnightly_only():
    result = check_r2(Decimal(20_000), [loan(2_000, F)], proposed(2_000, F), HALF)
    assert result.passed
    assert result.computed == "₹8,666.67/month (43.3%)"


def test_monthly_only():
    result = check_r2(Decimal(20_000), [loan(5_000)], proposed(4_000), HALF)
    assert result.passed
    assert result.computed == "₹9,000/month (45.0%)"


# --- breaches that only appear after normalising ----------------------------

def test_weekly_breach_only_after_normalising():
    # ₹1,200/week in total. Naive ×4 = ₹4,800 (48%): would pass.
    # Correct ×52/12 = ₹5,200 (52%): breaches.
    assert 1_200 * 4 <= 10_000 * 0.5
    result = check_r2(Decimal(10_000), [loan(600, W)], proposed(600, W), HALF)
    assert not result.passed
    assert result.computed == "₹5,200/month (52.0%)"


def test_fortnightly_breach_only_after_normalising():
    # ₹2,400/fortnight. Naive ×2 = ₹4,800 (48%); correct ×26/12 = ₹5,200 (52%).
    assert 2_400 * 2 <= 10_000 * 0.5
    result = check_r2(Decimal(10_000), [loan(1_200, F)], proposed(1_200, F), HALF)
    assert not result.passed


# --- mixed frequencies across MFI and retail --------------------------------

MIXED_LOANS = [
    loan(500, W, lender="Synthetic MFI A"),       # 2,166.67/month
    loan(1_000, F, lender="Synthetic MFI B"),     # 2,166.67/month
    retail(3_000, M),                             # 3,000/month
]
MIXED_NEW = proposed(1_500, W)                    # 6,500/month → total 13,833.33


def test_mixed_frequencies_pass():
    result = check_r2(Decimal(30_000), MIXED_LOANS, MIXED_NEW, HALF)
    assert result.passed
    assert result.computed == "₹13,833.33/month (46.1%)"


def test_mixed_frequencies_breach_only_after_normalising():
    # Naive total: 2,000 + 2,000 + 3,000 + 6,000 = 13,000 ≤ 13,500 would pass.
    result = check_r2(Decimal(27_000), MIXED_LOANS, MIXED_NEW, HALF)
    assert not result.passed


# --- scope: retail loans count too ------------------------------------------

def test_retail_loan_pushes_household_over_the_limit():
    mfi_only = check_r2(Decimal(20_000), [loan(5_000)], proposed(4_000), HALF)
    with_retail = check_r2(
        Decimal(20_000), [loan(5_000), retail(2_000)], proposed(4_000), HALF
    )
    assert mfi_only.passed
    assert not with_retail.passed


def test_zero_income_breaches():
    result = check_r2(Decimal(0), [], proposed(1_000), HALF)
    assert not result.passed
    assert result.computed.endswith("(n/a)")


def test_evidence_shows_each_obligation_and_its_normalisation():
    result = check_r2(Decimal(30_000), MIXED_LOANS, MIXED_NEW, HALF)
    by_field = {(e.source_doc, e.field): e for e in result.evidence}
    assert set(by_field) == {
        ("bureau.json", "loans[0].instalment"),
        ("bureau.json", "loans[1].instalment"),
        ("bureau.json", "loans[2].instalment"),
        ("proposed_loan", "instalment"),
        ("income_assessment", "household_monthly_income"),
    }
    assert "₹500 weekly × 52/12 = ₹2,166.67/month" in by_field[
        ("bureau.json", "loans[0].instalment")
    ].detail
    assert "× 26/12" in by_field[("bureau.json", "loans[1].instalment")].detail
    assert "₹3,000 monthly = ₹3,000/month" in by_field[
        ("bureau.json", "loans[2].instalment")
    ].detail
