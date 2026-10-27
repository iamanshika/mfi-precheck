"""A perfect extraction built from a ground-truth label: what the model would
return if it read every page exactly. Used to test everything after extraction
(cross-checks, rules, routing) against all 120 labelled files."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

from agent.extract_models import (
    AddressProofOut,
    AmountField,
    ApplicationFormOut,
    DateField,
    FlagField,
    IdentityOut,
    IncomeAssessmentOut,
    MemberRow,
    PassbookOut,
    PassbookRow,
    TextField,
    to_document_extraction,
)
from agent.schemas import BorrowerFile, BureauReport, DocType, Extraction, ProposedLoan

LABELS_DIR = Path(__file__).resolve().parent.parent / "data" / "labels"
FILES_DIR = LABELS_DIR.parent / "files"
OPENING_BALANCE = 1_000


def label(file_id: str) -> dict:
    return json.loads((LABELS_DIR / f"{file_id}.json").read_text(encoding="utf-8"))


def all_file_ids() -> list[str]:
    return sorted(p.stem for p in LABELS_DIR.glob("SYN-F*.json"))


def text(value, confidence: float = 1.0) -> TextField:
    return TextField(value=value, raw_text=str(value), confidence=confidence, source_hint="test")


def amount(value, confidence: float = 1.0) -> AmountField:
    return AmountField(value=value, raw_text=str(value), confidence=confidence, source_hint="test")


def day(value: str | None, confidence: float = 1.0) -> DateField:
    return DateField(value=value, raw_text=str(value), confidence=confidence, source_hint="test")


def flag(value: bool | None, confidence: float = 1.0) -> FlagField:
    return FlagField(value=value, raw_text=str(value), confidence=confidence, source_hint="test")


def passbook_rows(inflows: list[int], start: date = date(2026, 6, 1)) -> list[PassbookRow]:
    """One deposit per month, so deposits per calendar month equal `inflows`."""
    rows = [PassbookRow(kind="opening_balance", date=start.isoformat(), particulars="B/F",
                        withdrawal=None, deposit=None, balance=OPENING_BALANCE, confidence=1.0)]
    balance = OPENING_BALANCE
    for i, inflow in enumerate(inflows):
        month = start.month + i
        on = date(start.year + (month - 1) // 12, (month - 1) % 12 + 1, 10)
        balance += inflow
        rows.append(PassbookRow(kind="entry", date=on.isoformat(), particulars="BY CASH",
                                withdrawal=None, deposit=inflow, balance=balance, confidence=1.0))
    return rows


def outputs(lbl: dict) -> dict[DocType, object]:
    t = lbl["true_fields"]
    out: dict[DocType, object] = {}
    if f := t.get("application_form"):
        out[DocType.APPLICATION_FORM] = ApplicationFormOut(
            applicant_name=text(f["applicant_name"]), dob=day(f["dob"]), address=text(f["address"]),
            loan_amount=amount(f["loan_amount"]), signature_present=flag(f["signature_present"]),
            observations=[],
        )
    if f := t.get("identity"):
        out[DocType.IDENTITY] = IdentityOut(name=text(f["name"]), dob=day(f["dob"]),
                                            id_number=text(f["id_number"]), observations=[])
    if f := t.get("address_proof"):
        out[DocType.ADDRESS_PROOF] = AddressProofOut(name=text(f["name"]), address=text(f["address"]),
                                                     observations=[])
    if f := t.get("passbook"):
        out[DocType.PASSBOOK] = PassbookOut(account_holder=text(f["account_holder"]),
                                            transactions=passbook_rows(f["monthly_inflows"]),
                                            observations=[])
    if f := t.get("income_assessment"):
        out[DocType.INCOME_ASSESSMENT] = IncomeAssessmentOut(
            household_monthly_income=amount(f["household_monthly_income"]),
            members=[MemberRow(**m, confidence=1.0) for m in f["members"]],
            observations=[],
        )
    return {d: o for d, o in out.items() if d.value in lbl["documents_present"]}


def borrower_file(lbl: dict) -> BorrowerFile:
    """From bureau.json and file.json (committed), with documents as labelled:
    scans are gitignored for most files, so their presence on disk can't be used."""
    folder = FILES_DIR / lbl["file_id"]
    meta = json.loads((folder / "file.json").read_text(encoding="utf-8"))
    return BorrowerFile(
        file_id=lbl["file_id"],
        document_paths={DocType(d): folder / f"{d}.png" for d in lbl["documents_present"]},
        bureau=BureauReport.model_validate_json((folder / "bureau.json").read_text(encoding="utf-8")),
        proposed_loan=ProposedLoan.model_validate(meta["proposed_loan"]),
        application_date=meta["application_date"],
    )


def extraction(lbl: dict) -> Extraction:
    return Extraction(
        file_id=lbl["file_id"],
        documents={d: to_document_extraction(d, o) for d, o in outputs(lbl).items()},
        model="oracle",
        prompt_version="oracle",
    )
