"""Pydantic schemas shared by the agent, the rules engine and the eval.

Money is Decimal everywhere: rupee amounts are never floats.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Any, Generic, Literal, TypeVar

from pydantic import BaseModel, Field

Money = Annotated[Decimal, Field(ge=0)]
Confidence = Annotated[float, Field(ge=0, le=1)]

# Evidence that comes from structured inputs rather than a scanned document.
BUREAU_SOURCE = "bureau.json"
PROPOSED_LOAN_SOURCE = "proposed_loan"


class Frequency(StrEnum):
    WEEKLY = "weekly"
    FORTNIGHTLY = "fortnightly"
    MONTHLY = "monthly"


class LenderType(StrEnum):
    MICROFINANCE = "microfinance"
    RETAIL = "retail"


class DocType(StrEnum):
    APPLICATION_FORM = "application_form"
    IDENTITY = "identity"
    ADDRESS_PROOF = "address_proof"
    PASSBOOK = "passbook"
    INCOME_ASSESSMENT = "income_assessment"


class Route(StrEnum):
    READY = "READY_FOR_REVIEW"
    RETURN = "RETURN_WITH_REASONS"
    ESCALATE = "ESCALATE"


class Severity(StrEnum):
    ESCALATE = "escalate"
    RETURN = "return"
    INFO = "info"


# --- extraction (what the model returns) ------------------------------------

T = TypeVar("T")


class ExtractedField(BaseModel, Generic[T]):
    value: T | None = None
    confidence: Confidence
    source_doc: DocType
    source_hint: str = ""  # where on the page, e.g. "income table, row 3"
    raw_text: str = ""  # as printed, before normalising (Devanagari kept as is)


class ObservationKind(StrEnum):
    OVERWRITTEN_DIGIT = "overwritten_digit"
    FONT_MISMATCH = "font_mismatch"
    SIGNATURE_MISSING = "signature_missing"
    OTHER = "other"


class IntegrityObservation(BaseModel):
    """Something the model saw that may need a human look. Code decides what it means."""

    kind: ObservationKind
    field: str
    description: str
    confidence: Confidence


class DocumentExtraction(BaseModel):
    doc_type: DocType
    fields: dict[str, ExtractedField[Any]] = Field(default_factory=dict)
    observations: list[IntegrityObservation] = Field(default_factory=list)
    error: str | None = None  # set when the extraction call failed


class Extraction(BaseModel):
    file_id: str
    documents: dict[DocType, DocumentExtraction] = Field(default_factory=dict)
    model: str
    prompt_version: str


# --- structured inputs (read directly, never extracted) ---------------------

class BureauLoan(BaseModel):
    lender: str
    lender_type: LenderType
    outstanding: Money
    instalment: Money
    frequency: Frequency
    secured: bool = False  # R4 counts only unsecured retail loans


class BureauReport(BaseModel):
    loans: list[BureauLoan] = Field(default_factory=list)
    pulled_on: date


class ProposedLoan(BaseModel):
    lender: str
    amount: Money
    instalment: Money
    frequency: Frequency


class BorrowerFile(BaseModel):
    file_id: str
    document_paths: dict[DocType, Path]  # a missing key means the document is missing
    bureau: BureauReport
    proposed_loan: ProposedLoan
    application_date: date


# --- decisions ---------------------------------------------------------------

class Evidence(BaseModel):
    source_doc: DocType | Literal["bureau.json", "proposed_loan"]
    field: str  # e.g. "dob" or "loans[2].instalment"
    value: str  # as displayed to a reviewer
    detail: str = ""  # the working, e.g. "₹1,200 weekly × 52/12 = ₹5,200/month"


class RuleResult(BaseModel):
    """Outcome of one rule, kept for the audit trail whether it passed or not."""

    rule_id: str
    passed: bool
    computed: str
    threshold: str
    message: str
    evidence: list[Evidence]


class Flag(BaseModel):
    code: str  # defect code from the taxonomy (D1–D11) or LOW_CONF
    rule_id: str  # R1–R4, P1–P2, CONF, or a cross-check id
    severity: Severity
    message: str
    evidence: list[Evidence] = Field(min_length=1)


class OfficerNote(BaseModel):
    """One RETURN reason in plain language for the field officer."""

    code: str
    rule_id: str
    en: str
    hi: str


class Decision(BaseModel):
    file_id: str
    route: Route
    profile: str
    flags: list[Flag]
    reasons_for_field_officer: list[str]
    needs_human_because: list[str]
    rule_results: list[RuleResult]
    officer_notes: list[OfficerNote] = Field(default_factory=list)
