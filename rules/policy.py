"""Deterministic policy checks. The model extracts; this module decides.

Each check is a pure function that returns a RuleResult (passed or not), so the
audit trail shows the working for every rule that ran. Thresholds come from
rules/config.yaml through PolicyConfig; nothing here is hardcoded.

Money arithmetic uses Fraction so weekly × 52/12 never rounds and a boundary
like "exactly 50%" is decided exactly.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from pydantic import BaseModel, Field

from agent.schemas import (
    BUREAU_SOURCE,
    PROPOSED_LOAN_SOURCE,
    BureauLoan,
    BureauReport,
    Decision,
    DocType,
    Evidence,
    Extraction,
    Flag,
    Frequency,
    LenderType,
    Money,
    ProposedLoan,
    Route,
    RuleResult,
    Severity,
)
from rules.config import PolicyConfig

# Instalments per month for each repayment frequency.
PER_MONTH: dict[Frequency, Fraction] = {
    Frequency.WEEKLY: Fraction(52, 12),
    Frequency.FORTNIGHTLY: Fraction(26, 12),
    Frequency.MONTHLY: Fraction(1),
}
_PER_MONTH_TEXT = {
    Frequency.WEEKLY: " × 52/12",
    Frequency.FORTNIGHTLY: " × 26/12",
    Frequency.MONTHLY: "",
}

# Defect code and severity raised when a rule is breached.
BREACH: dict[str, tuple[str, Severity]] = {
    "R1": ("D4", Severity.RETURN),
    "R2": ("D5", Severity.RETURN),
    "R3": ("D6", Severity.RETURN),
    "R4": ("D7", Severity.RETURN),
    "P1": ("D3", Severity.RETURN),
    "P2": ("D8", Severity.ESCALATE),
}


class PolicyInputs(BaseModel):
    """What the rules need. Extracted values may be None; their rules are then skipped
    and the missing required field escalates through confidence_flags()."""

    household_monthly_income: Money | None = None
    dob: date | None = None
    application_date: date
    passbook_monthly_inflows: list[Money] = Field(default_factory=list)
    bureau: BureauReport
    proposed_loan: ProposedLoan


# --- formatting -------------------------------------------------------------

def _decimal(value: Decimal | Fraction | int, places: str = "0.01") -> Decimal:
    f = Fraction(value)
    return (Decimal(f.numerator) / Decimal(f.denominator)).quantize(
        Decimal(places), ROUND_HALF_UP
    )


def inr(amount: Decimal | Fraction | int) -> str:
    """₹ with Indian digit grouping (₹3,00,000); paise only when non-zero."""
    value = _decimal(amount)
    whole, paise = divmod(value, 1)
    digits = str(int(whole))
    head, groups = digits[:-3], [digits[-3:]]
    while head:
        groups.insert(0, head[-2:])
        head = head[:-2]
    text = "₹" + ",".join(groups)
    return text if paise == 0 else f"{text}.{int(paise * 100):02d}"


def pct(ratio: Decimal | Fraction) -> str:
    return f"{_decimal(Fraction(ratio) * 100, '0.1')}%"


def _per_month(amount: Decimal, frequency: Frequency) -> str:
    monthly = monthly_equivalent(amount, frequency)
    return f"{inr(amount)} {frequency}{_PER_MONTH_TEXT[frequency]} = {inr(monthly)}/month"


def _norm_lender(name: str) -> str:
    return " ".join(name.split()).casefold()


# --- R1 ---------------------------------------------------------------------

def check_r1(household_monthly_income: Decimal, max_annual_income: Decimal) -> RuleResult:
    """Annual assessed household income ≤ cap. Income comes from the household
    income assessment, not the passbook."""
    annual = household_monthly_income * 12
    return RuleResult(
        rule_id="R1",
        passed=annual <= max_annual_income,
        computed=inr(annual),
        threshold=f"≤ {inr(max_annual_income)} a year",
        message=(
            f"Assessed household income is {inr(annual)} a year; "
            f"the microfinance limit is {inr(max_annual_income)}."
        ),
        evidence=[
            Evidence(
                source_doc=DocType.INCOME_ASSESSMENT,
                field="household_monthly_income",
                value=inr(household_monthly_income),
                detail=f"{inr(household_monthly_income)}/month × 12 = {inr(annual)}/year",
            )
        ],
    )


# --- R2 ---------------------------------------------------------------------

def monthly_equivalent(amount: Decimal, frequency: Frequency) -> Fraction:
    return Fraction(amount) * PER_MONTH[frequency]


def check_r2(
    household_monthly_income: Decimal,
    loans: Sequence[BureauLoan],
    proposed: ProposedLoan,
    max_repayment_ratio: Decimal,
) -> RuleResult:
    """All monthly repayment obligations (every bureau loan, microfinance and
    retail, plus the proposed loan) ≤ ratio × monthly household income."""
    evidence = [
        Evidence(
            source_doc=BUREAU_SOURCE,
            field=f"loans[{i}].instalment",
            value=inr(loan.instalment),
            detail=f"{loan.lender} ({loan.lender_type}): {_per_month(loan.instalment, loan.frequency)}",
        )
        for i, loan in enumerate(loans)
    ]
    evidence.append(
        Evidence(
            source_doc=PROPOSED_LOAN_SOURCE,
            field="instalment",
            value=inr(proposed.instalment),
            detail=f"This loan: {_per_month(proposed.instalment, proposed.frequency)}",
        )
    )
    evidence.append(
        Evidence(
            source_doc=DocType.INCOME_ASSESSMENT,
            field="household_monthly_income",
            value=inr(household_monthly_income),
        )
    )

    total = sum(
        (monthly_equivalent(l.instalment, l.frequency) for l in [*loans, proposed]),
        Fraction(0),
    )
    income = Fraction(household_monthly_income)
    if income:
        share = pct(total / income)
        passed = total <= Fraction(max_repayment_ratio) * income
    else:
        share, passed = "n/a", False

    return RuleResult(
        rule_id="R2",
        passed=passed,
        computed=f"{inr(total)}/month ({share})",
        threshold=f"≤ {pct(max_repayment_ratio)} of household income",
        message=(
            f"Monthly repayments including this loan would be {inr(total)}, "
            f"{share} of household income of {inr(household_monthly_income)}; "
            f"the limit is {pct(max_repayment_ratio)}."
        ),
        evidence=evidence,
    )


# --- R3 ---------------------------------------------------------------------

def check_r3(loans: Sequence[BureauLoan], proposed: ProposedLoan, max_lenders: int) -> RuleResult:
    """Distinct microfinance lenders, including this one, ≤ max. A lender with
    several loans, or one we already lend to, is counted once."""
    lenders: dict[str, str] = {}
    evidence = []
    for i, loan in enumerate(loans):
        if loan.lender_type is LenderType.MICROFINANCE:
            lenders.setdefault(_norm_lender(loan.lender), loan.lender)
            evidence.append(
                Evidence(source_doc=BUREAU_SOURCE, field=f"loans[{i}].lender", value=loan.lender)
            )
    lenders.setdefault(_norm_lender(proposed.lender), proposed.lender)
    evidence.append(
        Evidence(source_doc=PROPOSED_LOAN_SOURCE, field="lender", value=proposed.lender)
    )

    count = len(lenders)
    return RuleResult(
        rule_id="R3",
        passed=count <= max_lenders,
        computed=f"{count} microfinance lenders: {', '.join(lenders.values())}",
        threshold=f"≤ {max_lenders}",
        message=(
            f"The borrower would have {count} microfinance lenders including this one; "
            f"the limit is {max_lenders}."
        ),
        evidence=evidence,
    )


# --- R4 ---------------------------------------------------------------------

def check_r4(
    loans: Sequence[BureauLoan], proposed: ProposedLoan, max_indebtedness: Decimal
) -> RuleResult:
    """Outstanding microfinance + unsecured retail debt, plus this loan, ≤ cap."""
    evidence = [
        Evidence(
            source_doc=BUREAU_SOURCE,
            field=f"loans[{i}].outstanding",
            value=inr(loan.outstanding),
            detail=f"{loan.lender} ({loan.lender_type})",
        )
        for i, loan in enumerate(loans)
        if loan.lender_type is LenderType.MICROFINANCE or not loan.secured
    ]
    evidence.append(
        Evidence(source_doc=PROPOSED_LOAN_SOURCE, field="amount", value=inr(proposed.amount))
    )
    total = sum(
        (l.outstanding for l in loans if l.lender_type is LenderType.MICROFINANCE or not l.secured),
        proposed.amount,
    )
    return RuleResult(
        rule_id="R4",
        passed=total <= max_indebtedness,
        computed=inr(total),
        threshold=f"≤ {inr(max_indebtedness)}",
        message=(
            f"Microfinance and unsecured debt including this loan would be {inr(total)}; "
            f"the limit is {inr(max_indebtedness)}."
        ),
        evidence=evidence,
    )


# --- P1 ---------------------------------------------------------------------

def age_on(dob: date, on: date) -> int:
    """Completed years. A 29 Feb birthday is reached on 1 Mar in non-leap years."""
    return on.year - dob.year - ((on.month, on.day) < (dob.month, dob.day))


def check_p1(dob: date, application_date: date, min_age: int, max_age: int) -> RuleResult:
    """Illustrative lender policy: age on the application date within [min, max]."""
    age = age_on(dob, application_date)
    return RuleResult(
        rule_id="P1",
        passed=min_age <= age <= max_age,
        computed=f"{age} years",
        threshold=f"{min_age}–{max_age} years",
        message=f"The borrower is {age} on the application date; lender policy allows {min_age}–{max_age}.",
        evidence=[
            Evidence(
                source_doc=DocType.IDENTITY,
                field="dob",
                value=dob.isoformat(),
                detail=f"age on {application_date.isoformat()}: {age}",
            )
        ],
    )


# --- P2 ---------------------------------------------------------------------

def check_p2(
    declared_monthly_income: Decimal,
    passbook_monthly_inflows: Sequence[Decimal],
    max_divergence: Decimal,
) -> RuleResult:
    """Illustrative lender policy: |declared − mean monthly passbook inflow| /
    declared ≤ max. A consistency signal only; income for R1/R2 is the declared one."""
    mean = sum(map(Fraction, passbook_monthly_inflows), Fraction(0)) / len(passbook_monthly_inflows)
    declared = Fraction(declared_monthly_income)
    if declared:
        divergence = abs(declared - mean) / declared
        computed, passed = pct(divergence), divergence <= Fraction(max_divergence)
    else:
        computed, passed = "n/a", False

    return RuleResult(
        rule_id="P2",
        passed=passed,
        computed=computed,
        threshold=f"≤ {pct(max_divergence)}",
        message=(
            f"Declared household income is {inr(declared_monthly_income)}/month but passbook "
            f"inflows average {inr(mean)}/month ({computed} apart); lender policy allows "
            f"{pct(max_divergence)}."
        ),
        evidence=[
            Evidence(
                source_doc=DocType.INCOME_ASSESSMENT,
                field="household_monthly_income",
                value=inr(declared_monthly_income),
            ),
            Evidence(
                source_doc=DocType.PASSBOOK,
                field="monthly_inflows",
                value=", ".join(inr(x) for x in passbook_monthly_inflows),
                detail=f"mean {inr(mean)}/month over {len(passbook_monthly_inflows)} months",
            ),
        ],
    )


# --- running the enabled rules ----------------------------------------------

def _r1(i: PolicyInputs, cfg: PolicyConfig) -> RuleResult | None:
    if i.household_monthly_income is None:
        return None
    return check_r1(i.household_monthly_income, cfg.param("R1", "max_annual_income"))


def _r2(i: PolicyInputs, cfg: PolicyConfig) -> RuleResult | None:
    if i.household_monthly_income is None:
        return None
    return check_r2(
        i.household_monthly_income,
        i.bureau.loans,
        i.proposed_loan,
        cfg.param("R2", "max_repayment_ratio"),
    )


def _r3(i: PolicyInputs, cfg: PolicyConfig) -> RuleResult:
    return check_r3(i.bureau.loans, i.proposed_loan, int(cfg.param("R3", "max_lenders")))


def _r4(i: PolicyInputs, cfg: PolicyConfig) -> RuleResult:
    return check_r4(i.bureau.loans, i.proposed_loan, cfg.param("R4", "max_indebtedness"))


def _p1(i: PolicyInputs, cfg: PolicyConfig) -> RuleResult | None:
    if i.dob is None:
        return None
    return check_p1(
        i.dob,
        i.application_date,
        int(cfg.param("P1", "min_age")),
        int(cfg.param("P1", "max_age")),
    )


def _p2(i: PolicyInputs, cfg: PolicyConfig) -> RuleResult | None:
    if i.household_monthly_income is None or not i.passbook_monthly_inflows:
        return None
    return check_p2(
        i.household_monthly_income,
        i.passbook_monthly_inflows,
        cfg.param("P2", "max_divergence"),
    )


_CHECKS: dict[str, Callable[[PolicyInputs, PolicyConfig], RuleResult | None]] = {
    "R1": _r1,
    "R2": _r2,
    "R3": _r3,
    "R4": _r4,
    "P1": _p1,
    "P2": _p2,
}


def evaluate(inputs: PolicyInputs, cfg: PolicyConfig) -> list[RuleResult]:
    """Run every rule the profile enables and whose inputs are present."""
    results = (check(inputs, cfg) for rule_id, check in _CHECKS.items() if cfg.enabled(rule_id))
    return [r for r in results if r is not None]


# --- routing ----------------------------------------------------------------

def confidence_flags(extraction: Extraction, cfg: PolicyConfig) -> list[Flag]:
    """A required field that is missing or below confidence_threshold forces ESCALATE.
    A whole missing document is skipped here: that is D1, a RETURN."""
    flags = []
    threshold = cfg.confidence_threshold
    for doc_type, names in cfg.required_fields.items():
        doc = extraction.documents.get(doc_type)
        if doc is None:
            continue
        for name in names:
            extracted = doc.fields.get(name)
            if extracted is None or extracted.value is None:
                value, problem = "not found", "could not be read"
                detail = "required field not extracted"
            elif extracted.confidence < threshold:
                value, problem = str(extracted.value), "was read with low confidence"
                detail = f"confidence {extracted.confidence:.2f} < threshold {threshold:.2f}"
            else:
                continue
            flags.append(
                Flag(
                    code="LOW_CONF",
                    rule_id="CONF",
                    severity=Severity.ESCALATE,
                    message=f"{name} on the {doc_type.replace('_', ' ')} {problem}; a reviewer should check it.",
                    evidence=[
                        Evidence(source_doc=doc_type, field=name, value=value, detail=detail)
                    ],
                )
            )
    return flags


def _breach_flag(result: RuleResult) -> Flag:
    code, severity = BREACH[result.rule_id]
    return Flag(
        code=code,
        rule_id=result.rule_id,
        severity=severity,
        message=result.message,
        evidence=result.evidence,
    )


def route_decision(
    rule_results: Sequence[RuleResult],
    extraction: Extraction,
    cfg: PolicyConfig,
    extra_flags: Iterable[Flag] = (),
) -> Decision:
    """Collect flags (rule breaches, low confidence, cross-check flags passed in as
    extra_flags) and route by precedence ESCALATE > RETURN > READY.
    Never approves or rejects: every route ends with a human."""
    flags = [_breach_flag(r) for r in rule_results if not r.passed]
    flags += confidence_flags(extraction, cfg)
    flags += extra_flags

    severities = {f.severity for f in flags}
    if Severity.ESCALATE in severities:
        route = Route.ESCALATE
    elif Severity.RETURN in severities:
        route = Route.RETURN
    else:
        route = Route.READY

    return Decision(
        file_id=extraction.file_id,
        route=route,
        profile=cfg.profile,
        flags=flags,
        reasons_for_field_officer=[f.message for f in flags if f.severity is Severity.RETURN],
        needs_human_because=[f.message for f in flags if f.severity is Severity.ESCALATE],
        rule_results=list(rule_results),
    )
