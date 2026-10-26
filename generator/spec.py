"""FileSpec: everything true about one synthetic borrower file, before rendering.

Money is whole rupees (int) inside the generator; it becomes Decimal only at the
boundary with agent.schemas. `shown` holds, per document, each required field
exactly as it is printed on that page; it is what a perfect reader extracts and
becomes `true_fields` in the label.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date
from typing import Any, Literal

from pydantic import BaseModel, Field

from agent.schemas import BureauReport, DocType, ProposedLoan

Difficulty = Literal["easy", "medium", "hard"]
Language = Literal["en", "hi"]


class Member(BaseModel):
    name: str
    relation: str  # Self / Spouse / Child / Parent / Parent-in-law / Sibling: never a gender
    age: int
    occupation: str | None
    monthly_income: int


class Txn(BaseModel):
    on: date
    description: str
    debit: int | None = None
    credit: int | None = None
    balance: int


class Passbook(BaseModel):
    bank: str
    branch: str
    account_no: str
    ifsc: str
    opening_balance: int
    txns: list[Txn]

    def monthly_inflows(self) -> list[int]:
        """Sum of credits per calendar month, oldest first."""
        by_month: dict[tuple[int, int], int] = defaultdict(int)
        for t in self.txns:
            by_month[(t.on.year, t.on.month)] += t.credit or 0
        return [by_month[k] for k in sorted(by_month)]


class Tamper(BaseModel):
    """D10: one digit of a printed amount overwritten with another."""

    doc: DocType
    field: str
    digit_index: int  # index into the formatted amount string
    original_digit: str
    new_digit: str
    original_value: int
    shown_value: int


class FileSpec(BaseModel):
    file_id: str
    index: int
    difficulty: Difficulty
    language: Language
    application_date: date

    name: str          # canonical Latin name
    name_deva: str | None = None
    dob: date
    address: dict[str, str]  # house, village, district, state, pin
    id_number: str
    mobile: str
    nominee: str

    members: list[Member]
    proposed_loan: ProposedLoan
    tenure_months: int
    purpose: str
    bureau: BureauReport
    passbook: Passbook
    bill: dict[str, Any]

    signature: Literal["sign", "thumb", "none"]
    tamper: Tamper | None = None
    included: list[DocType] = Field(default_factory=lambda: list(DocType))
    shown: dict[DocType, dict[str, Any]] = Field(default_factory=dict)

    # Generator bookkeeping (sampling parameters); never written to a label.
    meta: dict[str, Any] = Field(default_factory=dict)

    @property
    def household_monthly_income(self) -> int:
        return sum(m.monthly_income for m in self.members)
