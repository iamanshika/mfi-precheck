"""Builders for test inputs. Every lender, person and value here is synthetic."""

from datetime import date
from decimal import Decimal

from agent.schemas import (
    BureauLoan,
    BureauReport,
    DocType,
    DocumentExtraction,
    ExtractedField,
    Extraction,
    Frequency,
    LenderType,
    ProposedLoan,
)
from rules.config import PolicyConfig
from rules.policy import PolicyInputs

THIS_LENDER = "Precheck Demo Lender"
APPLICATION_DATE = date(2026, 10, 26)


def loan(
    instalment: int | str = 0,
    frequency: Frequency = Frequency.MONTHLY,
    *,
    lender: str = "Synthetic MFI A",
    lender_type: LenderType = LenderType.MICROFINANCE,
    outstanding: int | str = 0,
    secured: bool = False,
) -> BureauLoan:
    return BureauLoan(
        lender=lender,
        lender_type=lender_type,
        outstanding=Decimal(outstanding),
        instalment=Decimal(instalment),
        frequency=frequency,
        secured=secured,
    )


def retail(
    instalment: int | str = 0,
    frequency: Frequency = Frequency.MONTHLY,
    *,
    lender: str = "Synthetic Retail Bank",
    outstanding: int | str = 0,
    secured: bool = False,
) -> BureauLoan:
    return loan(
        instalment,
        frequency,
        lender=lender,
        lender_type=LenderType.RETAIL,
        outstanding=outstanding,
        secured=secured,
    )


def proposed(
    instalment: int | str = 0,
    frequency: Frequency = Frequency.MONTHLY,
    *,
    amount: int | str = 50_000,
    lender: str = THIS_LENDER,
) -> ProposedLoan:
    return ProposedLoan(
        lender=lender,
        amount=Decimal(amount),
        instalment=Decimal(instalment),
        frequency=frequency,
    )


def inputs(
    *,
    income: int | str | None = 20_000,
    dob: date | None = date(1990, 1, 1),
    inflows: tuple[int | str, ...] = (20_000, 20_000, 20_000),
    loans: tuple[BureauLoan, ...] = (),
    new: ProposedLoan | None = None,
) -> PolicyInputs:
    """Defaults describe a clean file: every rule passes."""
    return PolicyInputs(
        household_monthly_income=None if income is None else Decimal(income),
        dob=dob,
        application_date=APPLICATION_DATE,
        passbook_monthly_inflows=[Decimal(x) for x in inflows],
        bureau=BureauReport(loans=list(loans), pulled_on=APPLICATION_DATE),
        proposed_loan=new or proposed(2_000),
    )


def field(value, confidence: float, doc: DocType) -> ExtractedField:
    return ExtractedField(
        value=value, confidence=confidence, source_doc=doc, source_hint="test"
    )


def extraction(
    cfg: PolicyConfig,
    *,
    confidence: float = 0.95,
    fields: dict[tuple[DocType, str], ExtractedField | None] | None = None,
    drop_docs: tuple[DocType, ...] = (),
) -> Extraction:
    """Every required field present at `confidence`; `fields` overrides or (None) removes one."""
    docs = {
        doc_type: DocumentExtraction(
            doc_type=doc_type,
            fields={name: field("synthetic", confidence, doc_type) for name in names},
        )
        for doc_type, names in cfg.required_fields.items()
        if doc_type not in drop_docs
    }
    for (doc_type, name), value in (fields or {}).items():
        if value is None:
            del docs[doc_type].fields[name]
        else:
            docs[doc_type].fields[name] = value
    return Extraction(
        file_id="SYN-TEST-001", documents=docs, model="test", prompt_version="test"
    )
