"""What the model returns for each document type, and the conversion to the
shared DocumentExtraction schema the rules read.

These models are the structured-output schema sent to the API, so they carry no
numeric bounds; confidence is clamped to [0, 1] on conversion instead.
"""

from __future__ import annotations

from datetime import date
from typing import Any, Literal

from pydantic import BaseModel

from agent.schemas import (
    DocType,
    DocumentExtraction,
    ExtractedField,
    IntegrityObservation,
    ObservationKind,
)


class _Field(BaseModel):
    raw_text: str
    confidence: float
    source_hint: str


class TextField(_Field):
    value: str | None


class AmountField(_Field):
    value: int | None


class DateField(_Field):
    value: str | None  # YYYY-MM-DD; parsed on conversion


class FlagField(_Field):
    value: bool | None


class Observation(BaseModel):
    kind: Literal["overwritten_digit", "font_mismatch", "signature_missing", "other"]
    field: str
    description: str
    confidence: float


class _Page(BaseModel):
    observations: list[Observation]


class ApplicationFormOut(_Page):
    applicant_name: TextField
    dob: DateField
    address: TextField
    loan_amount: AmountField
    signature_present: FlagField


class IdentityOut(_Page):
    name: TextField
    dob: DateField
    id_number: TextField


class AddressProofOut(_Page):
    name: TextField
    address: TextField


class PassbookRow(BaseModel):
    kind: Literal["opening_balance", "entry"]
    date: str | None
    particulars: str
    withdrawal: int | None
    deposit: int | None
    balance: int | None
    confidence: float


class PassbookOut(_Page):
    account_holder: TextField
    transactions: list[PassbookRow]


class MemberRow(BaseModel):
    name: str | None
    relation: str | None
    age: int | None
    occupation: str | None
    monthly_income: int | None
    confidence: float


class IncomeAssessmentOut(_Page):
    household_monthly_income: AmountField
    members: list[MemberRow]


OUTPUT_MODELS: dict[DocType, type[_Page]] = {
    DocType.APPLICATION_FORM: ApplicationFormOut,
    DocType.IDENTITY: IdentityOut,
    DocType.ADDRESS_PROOF: AddressProofOut,
    DocType.PASSBOOK: PassbookOut,
    DocType.INCOME_ASSESSMENT: IncomeAssessmentOut,
}


# --- conversion ---------------------------------------------------------------

def clamp(confidence: float) -> float:
    return min(max(float(confidence), 0.0), 1.0)


def parse_date(text: str | None) -> date | None:
    if not text:
        return None
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        return None


def _field(doc_type: DocType, f: _Field) -> ExtractedField[Any]:
    value = f.value  # type: ignore[attr-defined]
    confidence = clamp(f.confidence)
    if isinstance(f, DateField):
        parsed = parse_date(value)
        if value and parsed is None:  # unparseable date: unreadable, not a guess
            confidence = 0.0
        value = parsed
    if value is None:
        confidence = 0.0
    return ExtractedField(
        value=value,
        confidence=confidence,
        source_doc=doc_type,
        source_hint=f.source_hint,
        raw_text=f.raw_text,
    )


def _rows_field(doc_type: DocType, rows: list[BaseModel], hint: str) -> ExtractedField[Any]:
    """A table as one field: its confidence is that of the least certain row."""
    data = [r.model_dump(exclude={"confidence"}) for r in rows]
    confidence = min((clamp(r.confidence) for r in rows), default=0.0)  # type: ignore[attr-defined]
    return ExtractedField(
        value=data or None,
        confidence=confidence if data else 0.0,
        source_doc=doc_type,
        source_hint=hint,
    )


def to_document_extraction(doc_type: DocType, out: _Page) -> DocumentExtraction:
    fields: dict[str, ExtractedField[Any]] = {}
    for name, value in out:
        if isinstance(value, _Field):
            fields[name] = _field(doc_type, value)
    if isinstance(out, PassbookOut):
        # Rows keep their own confidence; crosscheck.passbook_inflows() reads them.
        fields["transactions"] = ExtractedField(
            value=[r.model_dump() for r in out.transactions] or None,
            confidence=min((clamp(r.confidence) for r in out.transactions), default=0.0),
            source_doc=doc_type,
            source_hint="transaction table",
        )
    if isinstance(out, IncomeAssessmentOut):
        fields["members"] = _rows_field(doc_type, out.members, "members table")
    return DocumentExtraction(
        doc_type=doc_type,
        fields=fields,
        observations=[
            IntegrityObservation(
                kind=ObservationKind(o.kind),
                field=o.field,
                description=o.description,
                confidence=clamp(o.confidence),
            )
            for o in out.observations
        ],
    )
