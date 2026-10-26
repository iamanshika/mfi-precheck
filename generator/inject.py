"""Inject defects D1–D11 and D2v traps, and verify every label against rules/.

A file is generated in two phases:
1. numeric defects change the underlying facts (income, bureau, passbook, DOB);
2. document defects change what one page shows (name, DOB, address, signature,
   an overwritten digit, a missing page).

Before a file is accepted, rules.policy.evaluate() runs on the values the pages
actually show. A clean file must pass every rule; a rule defect must fail its
own rule and no other. Anything else is resampled, so labels agree with the
rules engine by construction.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from functools import cache
from typing import Any

import numpy as np

from agent.schemas import BureauLoan, DocType, Frequency, LenderType, ProposedLoan, Route
from generator.names import Address, PersonName, legit_variant, material_mismatch, mismatched_address
from generator.profiles import (
    MFI_LENDERS,
    PERIODS_PER_YEAR,
    build_base_spec,
    calibration,
    default_shown,
    instalment,
    rebalance_income,
    refresh_passbook,
    sample_dob,
)
from generator.spec import Difficulty, FileSpec, Tamper
from rules.config import PolicyConfig, load_policy_config
from rules.policy import PolicyInputs, age_on, evaluate, monthly_equivalent
from rules.policy import inr as _inr_text

GENERATOR_VERSION = "1"

ROUTE: dict[str, Route] = {
    "D1": Route.RETURN, "D2": Route.ESCALATE, "D4": Route.RETURN, "D5": Route.RETURN,
    "D6": Route.RETURN, "D7": Route.RETURN, "D8": Route.ESCALATE, "D9": Route.RETURN,
    "D10": Route.ESCALATE, "D11": Route.ESCALATE,
}
D3_ROUTE = {"dob_mismatch": Route.ESCALATE, "age_out_of_policy": Route.RETURN}
RULE_OF = {"D4": "R1", "D5": "R2", "D6": "R3", "D7": "R4", "D8": "P2"}
LATIN_NAME_DOCS = {DocType.IDENTITY: "name", DocType.ADDRESS_PROOF: "name", DocType.PASSBOOK: "account_holder"}
# Shortcut many checkers use instead of 52/12 and 26/12.
SHORTCUT_PER_MONTH = {Frequency.WEEKLY: 4, Frequency.FORTNIGHTLY: 2, Frequency.MONTHLY: 1}

Defect = tuple[str, str | None]  # (code, variant)


class Rejected(Exception):
    """This draw can't carry the planned defects cleanly; resample."""


@dataclass
class GeneratedFile:
    spec: FileSpec
    label: dict[str, Any]
    attempts: int


@cache
def policy_config() -> PolicyConfig:
    return load_policy_config(profile="rbi_mfin")


def defect_route(code: str, variant: str | None) -> Route:
    return D3_ROUTE[variant] if code == "D3" else ROUTE[code]


def expected_route(defects: list[Defect]) -> Route:
    routes = {defect_route(c, v) for c, v in defects}
    for r in (Route.ESCALATE, Route.RETURN):
        if r in routes:
            return r
    return Route.READY


def target_rules(defects: list[Defect]) -> set[str]:
    rules = {RULE_OF[c] for c, _ in defects if c in RULE_OF}
    if ("D3", "age_out_of_policy") in defects:
        rules.add("P1")
    return rules


# --- rules on what the pages show -------------------------------------------

def policy_inputs(spec: FileSpec) -> PolicyInputs:
    shown, inc = spec.shown, spec.included
    income = shown[DocType.INCOME_ASSESSMENT]["household_monthly_income"] if DocType.INCOME_ASSESSMENT in inc else None
    dob = date.fromisoformat(shown[DocType.IDENTITY]["dob"]) if DocType.IDENTITY in inc else None
    inflows = shown[DocType.PASSBOOK]["monthly_inflows"] if DocType.PASSBOOK in inc else []
    return PolicyInputs(
        household_monthly_income=None if income is None else Decimal(income),
        dob=dob, application_date=spec.application_date,
        passbook_monthly_inflows=[Decimal(x) for x in inflows],
        bureau=spec.bureau, proposed_loan=spec.proposed_loan,
    )


def rule_outcomes(spec: FileSpec) -> dict[str, bool]:
    return {r.rule_id: r.passed for r in evaluate(policy_inputs(spec), policy_config())}


def obligations(spec: FileSpec) -> list[BureauLoan | ProposedLoan]:
    return [*spec.bureau.loans, spec.proposed_loan]


def monthly_obligations(spec: FileSpec, shortcut: bool = False) -> Fraction:
    if shortcut:
        return sum((Fraction(l.instalment) * SHORTCUT_PER_MONTH[l.frequency] for l in obligations(spec)), Fraction(0))
    return sum((monthly_equivalent(l.instalment, l.frequency) for l in obligations(spec)), Fraction(0))


def r4_total(spec: FileSpec) -> int:
    return int(sum(
        (l.outstanding for l in spec.bureau.loans if l.lender_type is LenderType.MICROFINANCE or not l.secured),
        spec.proposed_loan.amount,
    ))


def natural_breaches(specs: list[FileSpec]) -> dict[str, float]:
    """Share of natural draws (no defects) breaching each rule."""
    counts: dict[str, int] = {}
    for s in specs:
        s.shown = default_shown(s)
        for rule, passed in rule_outcomes(s).items():
            counts[rule] = counts.get(rule, 0) + (not passed)
    counts["any"] = sum(not all(rule_outcomes(s).values()) for s in specs)
    return {k: v / len(specs) for k, v in counts.items()}


# --- phase 1: numeric defects ------------------------------------------------

def _round(x: float, step: int) -> int:
    return int(round(x / step) * step)


def inject_d6(spec: FileSpec, rng: np.random.Generator) -> dict:
    """R3: add small loans from new microfinance lenders until there are 4–5
    lenders including this one."""
    have = {l.lender for l in spec.bureau.loans if l.lender_type is LenderType.MICROFINANCE}
    target_existing = int(rng.choice([3, 3, 4]))
    new = [x for x in MFI_LENDERS if x not in have]
    added = []
    for lender in rng.choice(new, size=max(target_existing - len(have), 0), replace=False):
        freq = Frequency(str(rng.choice(["weekly", "fortnightly"])))
        principal = _round(rng.uniform(15000, 30000), 1000)
        emi = instalment(principal, 0.24, 12, freq)
        spec.bureau.loans.append(BureauLoan(
            lender=str(lender), lender_type=LenderType.MICROFINANCE,
            outstanding=Decimal(_round(principal * rng.uniform(0.15, 0.45), 10)),
            instalment=Decimal(emi), frequency=freq,
        ))
        added.append(str(lender))
    count = len(have) + len(added) + 1
    return {"doc": "bureau.json", "field": "loans[].lender", "true_value": count, "shown_value": count,
            "note": f"{count} microfinance lenders including this one; added {', '.join(added) or 'none'}"}


def inject_d7(spec: FileSpec, rng: np.random.Generator) -> dict:
    """R4: a large unsecured retail loan with a small monthly instalment."""
    need = 200_000 + _round(rng.uniform(5000, 45000), 1000) - r4_total(spec)
    if need < 20_000 or need > 160_000:
        raise Rejected("D7 retail loan would be implausible")
    spec.bureau.loans.append(BureauLoan(
        lender="Synthetic Bank Personal Loan", lender_type=LenderType.RETAIL,
        outstanding=Decimal(need), instalment=Decimal(_round(need * 0.032, 10)),
        frequency=Frequency.MONTHLY, secured=False,
    ))
    total = r4_total(spec)
    return {"doc": "bureau.json", "field": "loans[].outstanding", "true_value": total, "shown_value": total,
            "note": f"microfinance + unsecured debt incl. this loan = {_inr_text(total)}"}


def inject_d5(spec: FileSpec, rng: np.random.Generator, variant: str) -> dict:
    """R2: set household income so obligations land above 50%. The
    normalisation_only variant passes if weekly/fortnightly instalments are
    turned monthly with the ×4 / ×2 shortcut, and fails with 52/12 and 26/12."""
    if variant == "normalisation_only" and spec.proposed_loan.frequency is Frequency.MONTHLY:
        freq = Frequency.WEEKLY
        tenure = spec.tenure_months
        spec.proposed_loan = spec.proposed_loan.model_copy(update={
            "frequency": freq,
            "instalment": Decimal(instalment(int(spec.proposed_loan.amount), 0.24, tenure, freq)),
        })
    exact = monthly_obligations(spec)
    short = monthly_obligations(spec, shortcut=True)
    if variant == "normalisation_only":
        lo, hi = 2 * short, 2 * exact  # need short/I ≤ 1/2 < exact/I
        candidates = [i for i in range(int(lo) // 100 * 100, int(hi) + 100, 100) if lo <= i < hi]
        if not candidates:
            raise Rejected("no round income in the normalisation-only band")
        income = int(rng.choice(candidates))
    else:
        income = _round(float(exact) / rng.uniform(0.56, 0.80), 100)
    if not 4000 <= income <= 25000:
        raise Rejected("D5 income out of plausible range")
    rebalance_income(spec, income, rng)
    refresh_passbook(spec, rng)
    return {"doc": DocType.INCOME_ASSESSMENT.value, "field": "household_monthly_income",
            "true_value": income, "shown_value": income,
            "note": (f"obligations {_inr_text(exact)}/month = {float(exact / income):.1%} of income; "
                     f"with the ×4/×2 shortcut {float(short / income):.1%}")}


def inject_d4(spec: FileSpec, rng: np.random.Generator) -> dict:
    """R1: assessed income above ₹3,00,000 a year."""
    income = _round(rng.uniform(25_600, 34_000), 100)
    rebalance_income(spec, income, rng)
    refresh_passbook(spec, rng)
    return {"doc": DocType.INCOME_ASSESSMENT.value, "field": "household_monthly_income",
            "true_value": income, "shown_value": income,
            "note": f"annual {_inr_text(income * 12)} > ₹3,00,000"}


def inject_d3_age(spec: FileSpec, rng: np.random.Generator) -> dict:
    """P1: borrower outside the 18–60 lender-policy age band, on every document."""
    age = 17 if rng.random() < 0.25 else int(rng.integers(61, 65))
    if age == 17 and any(m.relation in ("Spouse", "Child", "Parent-in-law") for m in spec.members):
        raise Rejected("a 17-year-old applicant lives with parents or siblings only")
    delta = age - spec.members[0].age
    spec.dob = sample_dob(spec.application_date, age, rng)
    # Age the whole household with the applicant so parents stay older than
    # their children and children stay young enough to be theirs.
    for m in spec.members:
        m.age = int(np.clip(m.age + delta, 1, 95))
    if any(m.occupation and not 14 <= m.age <= 75 for m in spec.members[1:]):
        raise Rejected("an earner aged out of working age")
    return {"doc": DocType.IDENTITY.value, "field": "dob", "true_value": spec.dob.isoformat(),
            "shown_value": spec.dob.isoformat(), "note": f"age {age} on the application date"}


def inject_d8(spec: FileSpec, rng: np.random.Generator) -> dict:
    """P2: passbook inflows far from the declared income."""
    ratio = float(rng.uniform(0.40, 0.60)) if rng.random() < 0.75 else float(rng.uniform(1.45, 1.70))
    refresh_passbook(spec, rng, ratio)
    return {"doc": DocType.PASSBOOK.value, "field": "monthly_inflows",
            "true_value": spec.passbook.monthly_inflows(), "shown_value": spec.passbook.monthly_inflows(),
            "note": f"passbook inflows ≈ {ratio:.0%} of declared income"}


# --- phase 2: document defects -------------------------------------------------

def person_name(spec: FileSpec) -> PersonName:
    return PersonName(tuple(spec.name.split()), spec.meta["given_index"], spec.meta["group"])


def inject_d2(spec: FileSpec, rng: np.random.Generator, used: set[DocType]) -> dict:
    options = [d for d in LATIN_NAME_DOCS if d not in used]
    doc = options[int(rng.integers(len(options)))]
    field = LATIN_NAME_DOCS[doc]
    shown = material_mismatch(person_name(spec), rng)
    spec.shown[doc][field] = shown
    return {"doc": doc.value, "field": field, "true_value": spec.name, "shown_value": shown,
            "note": "a different person's name"}


def inject_d2v(spec: FileSpec, rng: np.random.Generator) -> list[dict]:
    """Legitimate variants on 1–2 Latin-script documents: must NOT be flagged."""
    docs = list(LATIN_NAME_DOCS)
    k = 1 if rng.random() < 0.6 else 2
    traps = []
    for i in rng.choice(len(docs), size=k, replace=False):
        doc = docs[int(i)]
        kind, text = legit_variant(person_name(spec), rng)
        spec.shown[doc][LATIN_NAME_DOCS[doc]] = text
        traps.append({"code": "D2v", "doc": doc.value, "field": LATIN_NAME_DOCS[doc],
                      "true_value": spec.name, "shown_value": text, "kind": kind})
    return traps


def inject_d3_mismatch(spec: FileSpec, rng: np.random.Generator) -> dict:
    """The application form DOB differs from the identity document."""
    true = spec.dob
    for _ in range(20):
        kind = str(rng.choice(["swap_day_month", "year", "days"]))
        try:
            if kind == "swap_day_month":
                cand = date(true.year, true.day, true.month)
            elif kind == "year":
                cand = true.replace(year=true.year + int(rng.choice([-3, -2, -1, 1, 2, 3])))
            else:
                cand = true + timedelta(days=int(rng.choice([-40, -12, -7, 9, 15, 31])))
        except ValueError:
            continue
        if cand != true and 18 <= age_on(cand, spec.application_date) <= 60:
            break
    else:
        raise Rejected("no in-policy mismatched DOB")
    spec.shown[DocType.APPLICATION_FORM]["dob"] = cand.isoformat()
    return {"doc": DocType.APPLICATION_FORM.value, "field": "dob", "true_value": true.isoformat(),
            "shown_value": cand.isoformat(), "note": f"form DOB differs from identity document ({kind})"}


def inject_d9(spec: FileSpec, rng: np.random.Generator) -> dict:
    was = spec.signature
    spec.meta["signature_was"] = was
    spec.signature = "none"
    spec.shown[DocType.APPLICATION_FORM]["signature_present"] = False
    return {"doc": DocType.APPLICATION_FORM.value, "field": "signature_present", "true_value": False,
            "shown_value": False, "note": f"applicant {('thumb impression' if was == 'thumb' else 'signature')} box left empty"}


def format_amount(n: int) -> str:
    """Indian grouping without the ₹ sign, as written on the forms."""
    return _inr_text(n).removeprefix("₹")


def inject_d10(spec: FileSpec, rng: np.random.Generator, income_locked: bool) -> dict:
    """One digit of an amount overwritten with another. The shown (overwritten)
    value is what a reader sees; the original is recorded for the label."""
    fields = [(DocType.APPLICATION_FORM, "loan_amount")]
    if not income_locked:
        fields.append((DocType.INCOME_ASSESSMENT, "household_monthly_income"))
    doc, field = fields[int(rng.integers(len(fields)))]
    original = int(spec.shown[doc][field])
    text = format_amount(original)
    positions = [i for i, ch in enumerate(text) if ch.isdigit()]
    # The leading digit or the one after it: the edits that change the amount materially.
    i = positions[0] if rng.random() < 0.6 else positions[1]
    old = text[i]
    choices = [d for d in "123456789" if d != old] if i == positions[0] else [d for d in "0123456789" if d != old]
    new = str(rng.choice(choices))
    shown_text = text[:i] + new + text[i + 1:]
    shown_value = int(shown_text.replace(",", ""))
    if doc is DocType.APPLICATION_FORM and not 10_000 <= shown_value <= 150_000:
        raise Rejected("tampered loan amount implausible")
    spec.shown[doc][field] = shown_value
    spec.tamper = Tamper(doc=doc, field=field, digit_index=i, original_digit=old, new_digit=new,
                         original_value=original, shown_value=shown_value)
    return {"doc": doc.value, "field": field, "true_value": original, "shown_value": shown_value,
            "note": f"digit '{old}' overwritten as '{new}' ({format_amount(original)} → {shown_text})"}


def inject_d11(spec: FileSpec, rng: np.random.Generator) -> dict:
    addr = Address(**spec.address)
    other = mismatched_address(addr, rng)
    spec.shown[DocType.ADDRESS_PROOF]["address"] = other.latin("bill")
    spec.meta["bill_address"] = other.__dict__.copy()
    return {"doc": DocType.ADDRESS_PROOF.value, "field": "address", "true_value": addr.latin("bill"),
            "shown_value": other.latin("bill"), "note": "address proof is for a different village or district"}


def inject_d1(spec: FileSpec, rng: np.random.Generator, used: set[DocType]) -> dict:
    options = [d for d in DocType if d not in used]
    doc = options[int(rng.integers(len(options)))]
    spec.included = [d for d in spec.included if d is not doc]
    return {"doc": doc.value, "field": None, "true_value": None, "shown_value": None,
            "note": f"{doc.value.replace('_', ' ')} not in the file"}


# Documents a defect lives on; D1 never drops one of these, D2 avoids them.
def docs_used(code: str, variant: str | None, record: dict | None = None) -> set[DocType]:
    if record and record.get("doc") in {d.value for d in DocType}:
        base = {DocType(record["doc"])}
    else:
        base = set()
    return base | {
        "D3": {DocType.APPLICATION_FORM, DocType.IDENTITY},
        "D4": {DocType.INCOME_ASSESSMENT}, "D5": {DocType.INCOME_ASSESSMENT},
        "D8": {DocType.PASSBOOK, DocType.INCOME_ASSESSMENT},
        "D9": {DocType.APPLICATION_FORM},
        "D11": {DocType.ADDRESS_PROOF, DocType.APPLICATION_FORM},
    }.get(code, set())


NUMERIC_ORDER = ["D6", "D7", "D5", "D4", "D3", "D8"]
DOCUMENT_ORDER = ["D3", "D2", "D9", "D10", "D11", "D1"]


def apply_defects(spec: FileSpec, defects: list[Defect], d2v: bool, rng: np.random.Generator) -> tuple[list[dict], list[dict]]:
    records: dict[str, dict] = {}
    variants = dict(defects)
    for code in NUMERIC_ORDER:
        if code not in variants:
            continue
        v = variants[code]
        if code == "D6":
            records[code] = inject_d6(spec, rng)
        elif code == "D7":
            records[code] = inject_d7(spec, rng)
        elif code == "D5":
            records[code] = inject_d5(spec, rng, v)
        elif code == "D4":
            records[code] = inject_d4(spec, rng)
        elif code == "D3" and v == "age_out_of_policy":
            records[code] = inject_d3_age(spec, rng)
        elif code == "D8":
            records[code] = inject_d8(spec, rng)

    spec.shown = default_shown(spec)
    traps = inject_d2v(spec, rng) if d2v else []

    used: set[DocType] = set()
    for code, v in defects:
        if code in records:
            used |= docs_used(code, v, records[code])
    for code in DOCUMENT_ORDER:
        if code not in variants or code in records:
            continue
        v = variants[code]
        if code == "D3":
            rec = inject_d3_mismatch(spec, rng)
        elif code == "D2":
            rec = inject_d2(spec, rng, used)
        elif code == "D9":
            rec = inject_d9(spec, rng)
        elif code == "D10":
            rec = inject_d10(spec, rng, income_locked=bool({"D4", "D5", "D8"} & set(variants)))
        elif code == "D11":
            rec = inject_d11(spec, rng)
        else:
            rec = inject_d1(spec, rng, used)
        records[code] = rec
        used |= docs_used(code, v, rec)

    out = []
    for code, v in defects:
        out.append({"code": code, "variant": v, **records[code]})
    return out, traps


def validate(spec: FileSpec, defects: list[Defect]) -> dict[str, bool]:
    outcomes = rule_outcomes(spec)
    failed = {r for r, passed in outcomes.items() if not passed}
    want = target_rules(defects)
    if failed != want:
        raise Rejected(f"rules failed {sorted(failed)}, wanted {sorted(want)}")
    if ("D5", "normalisation_only") in defects:
        income = spec.shown[DocType.INCOME_ASSESSMENT]["household_monthly_income"]
        if monthly_obligations(spec, shortcut=True) > Fraction(income, 2):
            raise Rejected("D5 normalisation_only also fails the shortcut")
    if spec.tamper is not None:
        # The overwritten digit must not create a rule outcome of its own.
        if spec.tamper.field == "household_monthly_income":
            original = spec.shown[DocType.INCOME_ASSESSMENT]["household_monthly_income"]
            spec.shown[DocType.INCOME_ASSESSMENT]["household_monthly_income"] = spec.tamper.original_value
            same = rule_outcomes(spec) == outcomes
            spec.shown[DocType.INCOME_ASSESSMENT]["household_monthly_income"] = original
            if not same:
                raise Rejected("tampered income changes a rule outcome")
    return outcomes


def make_label(spec: FileSpec, defects: list[dict], traps: list[dict], outcomes: dict[str, bool],
               planned: list[Defect], seed: int) -> dict[str, Any]:
    return {
        "file_id": spec.file_id,
        "generator": {"version": GENERATOR_VERSION, "seed": seed, "index": spec.index},
        "difficulty": spec.difficulty,
        "language": spec.language,
        "application_date": spec.application_date.isoformat(),
        "expected_route": expected_route(planned).value,
        "defects": defects,
        "d2v_trap": bool(traps),
        "traps": traps,
        "documents_present": [d.value for d in DocType if d in spec.included],
        "true_fields": {d.value: spec.shown[d] for d in DocType if d in spec.included},
        "proposed_loan": spec.proposed_loan.model_dump(mode="json"),
        "rule_outcomes": outcomes,
    }


def make_file(index: int, difficulty: Difficulty, defects: list[Defect], d2v: bool, seed: int,
              max_attempts: int = 400) -> GeneratedFile:
    rng = np.random.default_rng([seed, index])
    last = None
    for attempt in range(1, max_attempts + 1):
        spec = build_base_spec(index, difficulty, rng)
        try:
            recs, traps = apply_defects(spec, defects, d2v, rng)
            outcomes = validate(spec, defects)
        except Rejected as e:
            last = e
            continue
        return GeneratedFile(spec, make_label(spec, recs, traps, outcomes, defects, seed), attempts=attempt)
    raise RuntimeError(f"file {index}: no valid draw for {defects} after {max_attempts} attempts ({last})")
