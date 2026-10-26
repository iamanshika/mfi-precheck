"""Sample realistic synthetic borrower households and their base (clean-intent) file.

Everything is drawn from generator/calibration.yaml with a seeded numpy RNG.
`python -m generator.profiles --report` prints what the generator produces next
to the published reference values.
"""

from __future__ import annotations

import argparse
import calendar
from datetime import date, timedelta
from decimal import Decimal
from fractions import Fraction
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np
import yaml

from agent.schemas import BureauLoan, BureauReport, DocType, Frequency, LenderType, ProposedLoan
from generator.names import DEVA, GROUPS, Address, PersonName, make_name, sample_address
from generator.spec import Difficulty, FileSpec, Member, Passbook, Txn

CALIBRATION_PATH = Path(__file__).with_name("calibration.yaml")
THIS_LENDER = "Precheck Demo Lender"
MFI_LENDERS = tuple(f"Synthetic MFI {c}" for c in "ABCDEFGHJK")
RETAIL_UNSECURED = ("Synthetic Bank Personal Loan", "Synthetic NBFC Consumer Loan")
RETAIL_SECURED = ("Synthetic Gold Loan Co",)
PERIODS_PER_YEAR = {Frequency.WEEKLY: 52, Frequency.FORTNIGHTLY: 26, Frequency.MONTHLY: 12}

OCCUPATION_HI = {
    "dairy farming": "दुग्ध पालन", "tailoring": "सिलाई", "kirana shop": "किराना दुकान",
    "daily wage labour": "दिहाड़ी मज़दूरी", "agricultural labour": "खेतिहर मज़दूरी",
    "vegetable vending": "सब्ज़ी बिक्री", "auto-rickshaw driving": "ऑटो रिक्शा चालक",
    "goat rearing": "बकरी पालन", "tea stall": "चाय की दुकान", "beauty parlour": "ब्यूटी पार्लर",
    "construction work": "निर्माण कार्य", "small farming": "छोटी खेती",
}
RELATION_HI = {"Self": "स्वयं", "Spouse": "जीवनसाथी", "Child": "संतान",
               "Parent": "माता-पिता", "Parent-in-law": "सास-ससुर", "Sibling": "भाई-बहन"}
PURPOSE = {
    "dairy farming": "Purchase of milch animal", "tailoring": "Sewing machine and cloth stock",
    "kirana shop": "Shop stock", "daily wage labour": "Household enterprise start-up",
    "agricultural labour": "Seeds and fertiliser", "vegetable vending": "Hand cart and stock",
    "auto-rickshaw driving": "Vehicle repair", "goat rearing": "Purchase of goats",
    "tea stall": "Stall equipment", "beauty parlour": "Parlour equipment",
    "construction work": "Tools", "small farming": "Irrigation pump",
}
PURPOSE_HI = {
    "Purchase of milch animal": "दुधारू पशु की ख़रीद", "Sewing machine and cloth stock": "सिलाई मशीन और कपड़ा",
    "Shop stock": "दुकान का सामान", "Household enterprise start-up": "घरेलू व्यवसाय की शुरुआत",
    "Seeds and fertiliser": "बीज और खाद", "Hand cart and stock": "ठेला और सामान",
    "Vehicle repair": "वाहन मरम्मत", "Purchase of goats": "बकरियों की ख़रीद",
    "Stall equipment": "दुकान का सामान", "Parlour equipment": "पार्लर का सामान",
    "Tools": "औज़ार", "Irrigation pump": "सिंचाई पंप",
}


@cache
def calibration() -> dict[str, Any]:
    return yaml.safe_load(CALIBRATION_PATH.read_text(encoding="utf-8"))


def to_deva(latin: str) -> str:
    return " ".join(DEVA[t] for t in latin.split())


def _pick(rng: np.random.Generator, weights: dict) -> Any:
    keys = list(weights)
    p = np.array([float(weights[k]) for k in keys])
    return keys[int(rng.choice(len(keys), p=p / p.sum()))]


def _round(x: float, step: int) -> int:
    return int(round(x / step) * step)


# --- loans -------------------------------------------------------------------

def instalment(principal: int, apr: float, tenure_months: int, freq: Frequency) -> int:
    """Level instalment on a reducing balance, rounded to ₹10."""
    p = PERIODS_PER_YEAR[freq]
    r = apr / p
    n = round(tenure_months * p / 12)
    return _round(principal * r / (1 - (1 + r) ** -n), 10)


def outstanding_after(principal: int, apr: float, emi: int, freq: Frequency, periods: int) -> int:
    r = apr / PERIODS_PER_YEAR[freq]
    g = (1 + r) ** periods
    return max(_round(principal * g - emi * (g - 1) / r, 10), 0)


def sample_ticket(rng: np.random.Generator) -> int:
    t = calibration()["ticket_size"]
    buckets = t["buckets"]
    i = int(rng.choice(len(buckets), p=np.array([b[2] for b in buckets]) / sum(b[2] for b in buckets)))
    lo, hi, _ = buckets[i]
    return max(_round(rng.uniform(lo, hi), t["round_to"]), lo)


def sample_terms(rng: np.random.Generator) -> tuple[int, float]:
    lt = calibration()["loan_terms"]
    w = np.array(lt["tenure_weights"], dtype=float)
    tenure = int(rng.choice(lt["tenure_months"], p=w / w.sum()))
    apr = float(rng.uniform(*lt["apr_range"]))
    return tenure, apr


def sample_existing_mfi_loan(lender: str, rng: np.random.Generator) -> BureauLoan:
    freq = Frequency(_pick(rng, calibration()["repayment_frequency"]["microfinance"]))
    principal = sample_ticket(rng)
    tenure, apr = sample_terms(rng)
    emi = instalment(principal, apr, tenure, freq)
    n = round(tenure * PERIODS_PER_YEAR[freq] / 12)
    paid = int(rng.uniform(0.1, 0.85) * n)
    return BureauLoan(
        lender=lender, lender_type=LenderType.MICROFINANCE,
        outstanding=Decimal(outstanding_after(principal, apr, emi, freq, paid)),
        instalment=Decimal(emi), frequency=freq, secured=False,
    )


def sample_retail_loan(rng: np.random.Generator, secured: bool | None = None) -> BureauLoan:
    cal = calibration()["retail_loans"]
    if secured is None:
        secured = bool(rng.random() < cal["share_secured"])
    if secured:  # gold loan: interest-only monthly servicing
        out = _round(rng.uniform(20000, 80000), 1000)
        return BureauLoan(lender=str(rng.choice(RETAIL_SECURED)), lender_type=LenderType.RETAIL,
                          outstanding=Decimal(out), instalment=Decimal(_round(out * 0.012, 10)),
                          frequency=Frequency.MONTHLY, secured=True)
    principal = _round(rng.uniform(15000, 60000), 1000)
    tenure = int(rng.choice([12, 18, 24]))
    apr = float(rng.uniform(0.18, 0.28))
    emi = instalment(principal, apr, tenure, Frequency.MONTHLY)
    paid = int(rng.uniform(0.1, 0.8) * tenure)
    return BureauLoan(lender=str(rng.choice(RETAIL_UNSECURED)), lender_type=LenderType.RETAIL,
                      outstanding=Decimal(outstanding_after(principal, apr, emi, Frequency.MONTHLY, paid)),
                      instalment=Decimal(emi), frequency=Frequency.MONTHLY, secured=False)


def sample_bureau(rng: np.random.Generator, on: date) -> BureauReport:
    cal = calibration()["lender_count"]
    loans: list[BureauLoan] = []
    if rng.random() < cal["share_with_any_mfi_loan"]:
        k = int(_pick(rng, cal["existing_mfi_lenders"]))
        for lender in rng.choice(MFI_LENDERS, size=k, replace=False):
            loans.append(sample_existing_mfi_loan(str(lender), rng))
            if rng.random() < cal["second_loan_same_lender"]:
                loans.append(sample_existing_mfi_loan(str(lender), rng))
    if rng.random() < calibration()["retail_loans"]["share_with_retail_loan"]:
        loans.append(sample_retail_loan(rng))
    return BureauReport(loans=loans, pulled_on=on)


def sample_proposed(rng: np.random.Generator) -> tuple[ProposedLoan, int]:
    freq = Frequency(_pick(rng, calibration()["repayment_frequency"]["proposed"]))
    amount = sample_ticket(rng)
    tenure, apr = sample_terms(rng)
    return ProposedLoan(lender=THIS_LENDER, amount=Decimal(amount),
                        instalment=Decimal(instalment(amount, apr, tenure, freq)),
                        frequency=freq), tenure


def size_to_capacity(proposed: ProposedLoan, tenure: int, bureau: BureauReport,
                     income: int) -> tuple[ProposedLoan, int]:
    """Step the ticket down (24-month tenure) until all obligations fit the
    target share of income, as a field officer would, or the floor is reached."""
    lt = calibration()["loan_terms"]
    per_month = {f: Fraction(p, 12) for f, p in PERIODS_PER_YEAR.items()}
    existing = sum((Fraction(l.instalment) * per_month[l.frequency] for l in bureau.loans), Fraction(0))
    cap = Fraction(str(lt["officer_sizing_target"])) * income
    amount, apr = int(proposed.amount), 0.24

    def fits(amount: int, tenure: int) -> bool:
        emi = instalment(amount, apr, tenure, proposed.frequency)
        return existing + emi * per_month[proposed.frequency] <= cap

    if fits(amount, tenure):
        return proposed, tenure
    tenure = 24
    while amount > lt["officer_sizing_floor"] and not fits(amount, tenure):
        amount -= lt["officer_sizing_step"]
    return proposed.model_copy(update={
        "amount": Decimal(amount),
        "instalment": Decimal(instalment(amount, apr, tenure, proposed.frequency)),
    }), tenure


# --- household ---------------------------------------------------------------

def sample_income(rng: np.random.Generator) -> int:
    c = calibration()["household_income"]
    sigma = c["sigma"]
    mu = np.log(c["mean_monthly"]) - sigma**2 / 2  # lognormal with that mean
    return max(_round(rng.lognormal(mu, sigma), 100), c["floor_monthly"])


def split_income(total: int, earners: int, rng: np.random.Generator) -> list[int]:
    w = rng.dirichlet(np.full(earners, 2.0))
    parts = [_round(total * x, 100) for x in w[:-1]]
    parts = [max(p, 500) for p in parts]
    parts.append(total - sum(parts))
    if parts[-1] < 500:  # fall back to an even split
        base = _round(total / earners, 100)
        parts = [base] * (earners - 1) + [total - base * (earners - 1)]
    return parts


def unique_name(group, pool: str, rng: np.random.Generator, surname: str | None,
                members: list[Member], strict_pool: bool = False) -> PersonName | None:
    """A household member's name that no one else in the household has, by full
    name or by given name, so members are never confused with the applicant.
    With strict_pool the name must come from `pool` (None if it is used up)."""
    taken_full = {m.name for m in members}
    taken_given = {tok for m in members for tok in m.name.split()}
    for attempt in range(50):
        p = pool if strict_pool or attempt < 25 else ("b" if pool == "a" else "a")
        name = make_name(group, p, rng, surname=surname)
        if name.latin not in taken_full and name.given not in taken_given:
            return name
    if strict_pool:
        return None
    raise RuntimeError(f"no unique household name left in {group.key}")


def _elder_pair(rng: np.random.Generator, group, surname: str | None, relation: str, child_age: int,
                count: int, members: list[Member]) -> None:
    """Add one or two elders (parents or parents-in-law). A pair is always one
    name from each pool, i.e. one mother and one father; pools are sampling only."""
    first_pool = "a" if rng.random() < 0.5 else "b"
    base = int(np.clip(child_age + rng.integers(20, 33), 40, 85))
    for k, pool in enumerate([first_pool, "b" if first_pool == "a" else "a"][:count]):
        name = unique_name(group, pool, rng, surname, members, strict_pool=True)
        if name is None:
            continue
        a = base if k == 0 else int(np.clip(base + rng.integers(-8, 9), child_age + 18, 85))
        members.append(Member(name=name.latin, relation=relation, age=a, occupation=None, monthly_income=0))


def sample_members(rng: np.random.Generator, group, person: PersonName, pool: str, age: int,
                   total_income: int) -> list[Member]:
    hh = calibration()["household"]
    occupations = hh["occupations"]
    size = int(rng.integers(hh["size_range"][0], hh["size_range"][1] + 1))
    surname = person.family_surname()
    members = [Member(name=person.latin, relation="Self", age=age, occupation=None, monthly_income=0)]

    spouse: PersonName | None = None
    other = "b" if pool == "a" else "a"
    spouse_pool = other if rng.random() < 0.97 else pool  # sampling only; never stored
    if size >= 2 and rng.random() < 0.85:
        spouse = unique_name(group, spouse_pool, rng, surname, members)
        spouse_age = int(np.clip(age + rng.integers(-6, 8), 19, 70))
        members.append(Member(name=spouse.latin, relation="Spouse", age=spouse_age,
                              occupation=None, monthly_income=0))
    household_surname = surname or (spouse.family_surname() if spouse else None)

    # Elders first, while every name pool still has room for a proper pair.
    room = size - len(members)
    if room > 0 and rng.random() < 0.35:
        n = min(room, 2 if rng.random() < 0.6 else 1)
        _elder_pair(rng, group, surname, "Parent", age, n, members)
    room = size - len(members)
    if spouse is not None and room > 0 and rng.random() < 0.3:
        n = min(room, 2 if rng.random() < 0.6 else 1)
        _elder_pair(rng, group, spouse.family_surname(), "Parent-in-law", spouse_age, n, members)

    children = 0
    while len(members) < size:
        if age >= 22 and children < 4 and rng.random() < 0.8:
            rel, a = "Child", int(rng.integers(1, max(2, age - 19)))
            children += 1
        else:
            rel, a = "Sibling", int(np.clip(age + rng.integers(-8, 8), 14, 70))
        member_pool = "a" if rng.random() < 0.5 else "b"
        name = unique_name(group, member_pool, rng, household_surname, members)
        members.append(Member(name=name.latin, relation=rel, age=a, occupation=None, monthly_income=0))

    adults = [m for m in members if 18 <= m.age <= 70]
    lo, hi = hh["earners_range"]
    n_earners = min(int(rng.integers(lo, hi + 1)), len(adults))
    earners = [members[0]] + [m for m in adults if m is not members[0]][: n_earners - 1]
    for m, inc in zip(earners, split_income(total_income, len(earners), rng)):
        m.occupation = str(rng.choice(occupations))
        m.monthly_income = inc
    return members


def rebalance_income(spec: FileSpec, total: int, rng: np.random.Generator) -> None:
    """Re-split a new household income over the existing earners."""
    earners = [m for m in spec.members if m.occupation]
    for m, inc in zip(earners, split_income(total, len(earners), rng)):
        m.monthly_income = inc


# --- passbook ----------------------------------------------------------------

CREDIT_TEXT = {
    "dairy farming": ["DAIRY COOP SOC CR", "BY CASH"], "tailoring": ["BY CASH", "UPI/CR"],
    "kirana shop": ["UPI/CR", "BY CASH DEP"], "daily wage labour": ["BY CASH", "NEFT/CR WAGES"],
    "agricultural labour": ["BY CASH", "NEFT/CR WAGES"], "vegetable vending": ["UPI/CR", "BY CASH"],
    "auto-rickshaw driving": ["UPI/CR", "BY CASH"], "goat rearing": ["BY CASH"],
    "tea stall": ["UPI/CR", "BY CASH"], "beauty parlour": ["UPI/CR", "BY CASH"],
    "construction work": ["BY CASH", "NEFT/CR"], "small farming": ["BY CASH", "NEFT/CR MANDI"],
}


def _months_before(d: date, k: int) -> list[tuple[int, int]]:
    y, m = d.year, d.month
    out = []
    for _ in range(k):
        m -= 1
        if m == 0:
            y, m = y - 1, 12
        out.append((y, m))
    return sorted(out)


def make_passbook(spec: FileSpec, ratio: float, rng: np.random.Generator) -> Passbook:
    """3–6 whole months of entries whose credits average `ratio` × declared income."""
    pc = calibration()["passbook"]
    k = int(rng.integers(pc["months_range"][0], pc["months_range"][1] + 1))
    income = spec.household_monthly_income
    occupations = [m.occupation for m in spec.members if m.occupation] or ["daily wage labour"]
    noise = rng.normal(0, pc["monthly_noise"], size=k)
    noise -= noise.mean()  # keep the mean exactly at `ratio`
    balance = _round(rng.uniform(800, 6000), 10)
    opening = balance
    txns: list[Txn] = []
    for (y, m), e in zip(_months_before(spec.application_date, k), noise):
        target = _round(income * ratio * (1 + e), 10)
        n_cr = int(rng.integers(2, 6))
        w = rng.dirichlet(np.full(n_cr, 3.0))
        credits = [_round(target * x, 10) for x in w[:-1]]
        credits.append(target - sum(credits))
        last = calendar.monthrange(y, m)[1]
        entries: list[tuple[date, str, int]] = []
        for c in credits:
            text = str(rng.choice(CREDIT_TEXT[str(rng.choice(occupations))]))
            entries.append((date(y, m, int(rng.integers(1, last + 1))), text, c))
        spend = target * rng.uniform(0.82, 1.0)
        n_dr = int(rng.integers(2, 5))
        for x in rng.dirichlet(np.full(n_dr, 2.0)):
            text = str(rng.choice(["ATM WDL", "CASH WDL", "UPI/DR", "UPI/DR"]))
            entries.append((date(y, m, int(rng.integers(1, last + 1))), text, -_round(spend * x, 10)))
        if rng.random() < 0.3:
            entries.append((date(y, m, last), "SMS CHGS", -_round(rng.uniform(10, 25), 1)))
        entries.sort(key=lambda e: (e[0], -e[2]))
        for on, text, amt in entries:
            if amt < 0 and balance + amt < 100:  # never overdraw: shrink the debit
                amt = -max(balance - 100 - (balance - 100) % 10, 0)
                if amt == 0:
                    continue
            balance += amt
            txns.append(Txn(on=on, description=text, debit=-amt if amt < 0 else None,
                            credit=amt if amt > 0 else None, balance=balance))
    return Passbook(
        bank="Synthetic Gramin Bank", branch=f"{spec.address['village']} Branch",
        account_no=f"SYN{int(rng.integers(10**10, 10**11))}",
        ifsc=f"SYNB0{int(rng.integers(10**5, 10**6))}", opening_balance=opening, txns=txns,
    )


def refresh_passbook(spec: FileSpec, rng: np.random.Generator, ratio: float | None = None) -> None:
    if ratio is None:
        lo, hi = calibration()["passbook"]["inflow_ratio_range"]
        ratio = float(rng.uniform(lo, hi))
    spec.meta["passbook_ratio"] = ratio
    spec.passbook = make_passbook(spec, ratio, rng)


# --- the whole base file -------------------------------------------------------

def sample_application_date(rng: np.random.Generator) -> date:
    d = date(2026, 9, 1) + timedelta(days=int(rng.integers(0, 52)))
    return d if d.weekday() < 6 else d - timedelta(days=1)


def sample_dob(app: date, age: int, rng: np.random.Generator) -> date:
    """A DOB at which the borrower is exactly `age` on the application date."""
    latest = date(app.year - age, app.month, min(app.day, 28))
    return latest - timedelta(days=int(rng.integers(0, 360)))


def build_base_spec(index: int, difficulty: Difficulty, rng: np.random.Generator) -> FileSpec:
    cal = calibration()
    group = GROUPS[int(rng.integers(len(GROUPS)))]
    pool = _pick(rng, cal["borrower"]["name_pool_mix"])
    person = make_name(group, pool, rng)
    language = "hi" if group.hindi_belt and rng.random() < cal["forms"]["hindi_share_in_hindi_belt"] else "en"
    app = sample_application_date(rng)
    lo, hi = cal["borrower"]["age_range"]
    age = int(rng.integers(lo, hi + 1))
    dob = sample_dob(app, age, rng)
    addr: Address = sample_address(group.state, rng)
    income = sample_income(rng)
    members = sample_members(rng, group, person, pool, age, income)
    proposed, tenure = sample_proposed(rng)
    requested = int(proposed.amount)
    bureau = sample_bureau(rng, app)
    if rng.random() < cal["loan_terms"]["officer_sizing_share"]:
        proposed, tenure = size_to_capacity(proposed, tenure, bureau, income)
    primary = next(m.occupation for m in members if m.occupation)
    purpose = PURPOSE[primary]
    nominee = next((m.name for m in members[1:] if m.age >= 18), make_name(group, "a", rng).latin)
    signature = "thumb" if rng.random() < cal["forms"]["signature_thumb_share"] else "sign"

    spec = FileSpec(
        file_id=f"SYN-F{index + 1:03d}", index=index, difficulty=difficulty, language=language,
        application_date=app, name=person.latin,
        name_deva=to_deva(person.latin) if language == "hi" else None,
        dob=dob, address=addr.__dict__.copy(),
        id_number=f"SYN-{int(rng.integers(10**7, 10**8)):08d}",
        mobile=f"XXXXXX{int(rng.integers(1000, 10000))}", nominee=nominee,
        members=members, proposed_loan=proposed, tenure_months=tenure, purpose=purpose,
        bureau=bureau,
        passbook=Passbook(bank="", branch="", account_no="", ifsc="", opening_balance=0, txns=[]),
        bill={}, signature=signature,
        meta={"group": group.key, "given_index": person.given_index, "requested_amount": requested},
    )
    refresh_passbook(spec, rng)
    spec.bill = sample_bill(app, rng)
    return spec


def sample_bill(app: date, rng: np.random.Generator) -> dict[str, Any]:
    """A monthly electricity bill: issued on the 3rd–10th for the whole previous
    calendar month, always before the application date."""
    bill_month = app.replace(day=1)
    bill_on = bill_month.replace(day=int(rng.integers(3, 11)))
    if bill_on >= app:  # this month's bill isn't out yet: use last month's
        bill_month = (bill_month - timedelta(days=1)).replace(day=1)
        bill_on = bill_month.replace(day=bill_on.day)
    period_end = bill_month - timedelta(days=1)
    period_start = period_end.replace(day=1)
    paid_on = bill_on + timedelta(days=int(rng.integers(2, 11)))
    units = int(rng.integers(40, 160))
    return {
        "consumer_no": f"SYN-C{int(rng.integers(10**6, 10**7))}",
        "bill_date": bill_on, "due_date": bill_on + timedelta(days=15),
        "period_start": period_start, "period_end": period_end,
        "paid_on": paid_on if paid_on < app else None,
        "units": units, "amount": _round(units * rng.uniform(4.5, 7.0) + 60, 1),
        "meter_no": f"M{int(rng.integers(10**6, 10**7))}",
    }


# --- what each document shows (defaults; inject.py may override) --------------

def default_shown(spec: FileSpec) -> dict[DocType, dict[str, Any]]:
    hi = spec.language == "hi"
    addr = Address(**spec.address)
    members = [
        {
            "name": to_deva(m.name) if hi else m.name,
            "relation": RELATION_HI[m.relation] if hi else m.relation,
            "age": m.age,
            "occupation": (OCCUPATION_HI[m.occupation] if hi else m.occupation) if m.occupation else None,
            "monthly_income": m.monthly_income,
        }
        for m in spec.members
    ]
    return {
        DocType.APPLICATION_FORM: {
            "applicant_name": spec.name_deva if hi else spec.name,
            "dob": spec.dob.isoformat(),
            "address": addr.devanagari() if hi else addr.latin("form"),
            "loan_amount": int(spec.proposed_loan.amount),
            "signature_present": spec.signature != "none",
        },
        DocType.IDENTITY: {"name": spec.name, "dob": spec.dob.isoformat(), "id_number": spec.id_number},
        DocType.ADDRESS_PROOF: {"name": spec.name, "address": addr.latin("bill")},
        DocType.PASSBOOK: {"account_holder": spec.name, "monthly_inflows": spec.passbook.monthly_inflows()},
        DocType.INCOME_ASSESSMENT: {
            "household_monthly_income": spec.household_monthly_income,
            "members": members,
        },
    }


# --- report ------------------------------------------------------------------

def _pct(x: float) -> str:
    return f"{100 * x:5.1f}%"


def distribution_rows(specs: list[FileSpec]) -> list[tuple[str, str, str]]:
    cal = calibration()
    incomes = np.array([s.household_monthly_income for s in specs])
    tickets = np.array([int(s.proposed_loan.amount) for s in specs])
    mfi_lenders, mfi_loans, freqs = [], [], []
    for s in specs:
        mfi = [l for l in s.bureau.loans if l.lender_type is LenderType.MICROFINANCE]
        if mfi:
            mfi_lenders.append(len({l.lender for l in mfi}))
            mfi_loans.append(len(mfi))
        freqs += [l.frequency.value for l in mfi]
    mfi_lenders_a = np.array(mfi_lenders)
    ref_t = cal["ticket_size"]["reference"]
    ref_l = cal["lender_count"]["reference"]
    rows = [
        ("Household income, mean ₹/month", f"{incomes.mean():,.0f}",
         f"{cal['household_income']['reference']['mean_monthly']:,} (NABARD NAFIS 2021-22)"),
        ("Household income, median ₹/month", f"{np.median(incomes):,.0f}", "n/a (lognormal, σ assumed)"),
        ("Household income, p10 / p90", f"{np.percentile(incomes, 10):,.0f} / {np.percentile(incomes, 90):,.0f}", "n/a"),
        ("Share of households over R1 cap (₹25k/mo)", _pct((incomes > 25000).mean()), "rare (CLAUDE.md)"),
        ("Ticket requested, mean ₹ (before officer sizing)",
         f"{np.mean([s.meta['requested_amount'] for s in specs]):,.0f}", f"{ref_t['mean']:,} (CRIF Q3 FY26)"),
        ("Ticket proposed, mean ₹ (after sizing)", f"{tickets.mean():,.0f}",
         f"{ref_t['mean']:,} (CRIF Q3 FY26) / {ref_t['mean_sadhan']:,} (Sa-Dhan Q1 FY26)"),
        ("Ticket share ₹50k–80k", _pct(((tickets >= 50000) & (tickets <= 80000)).mean()),
         f"{_pct(ref_t['share_50k_80k'])} (CRIF Q3 FY26)"),
        ("Existing MFI borrowers with ≤2 lenders", _pct((mfi_lenders_a <= 2).mean()) if len(mfi_lenders_a) else "n/a",
         f"{_pct(ref_l['share_up_to_2_lenders'])} (CRIF Q3 FY26)"),
        ("MFI loans per existing borrower", f"{np.mean(mfi_loans):.2f}" if mfi_loans else "n/a",
         f"{ref_l['loans_per_borrower']:.2f} (CRIF Q3 FY26)"),
        ("Existing MFI loans weekly / fortnightly / monthly",
         " / ".join(_pct(freqs.count(f) / max(len(freqs), 1)) for f in ("weekly", "fortnightly", "monthly")),
         "mostly weekly/fortnightly (assumption)"),
        ("Hindi forms", _pct(np.mean([s.language == "hi" for s in specs])), "assumption"),
    ]
    return rows


def print_table(rows: list[tuple[str, ...]], headers: tuple[str, ...]) -> None:
    widths = [max(len(str(r[i])) for r in [headers, *rows]) for i in range(len(headers))]
    line = "  ".join(h.ljust(w) for h, w in zip(headers, widths))
    print(line)
    print("-" * len(line))
    for r in rows:
        print("  ".join(str(c).ljust(w) for c, w in zip(r, widths)))


def population(n: int, seed: int) -> list[FileSpec]:
    """Natural draws, before any rejection sampling or defect injection."""
    return [build_base_spec(i, "easy", np.random.default_rng([seed, 10_000 + i])) for i in range(n)]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--report", action="store_true", help="print distributions vs references")
    ap.add_argument("--n", type=int, default=5000)
    ap.add_argument("--seed", type=int, default=calibration()["seed"])
    args = ap.parse_args()
    if not args.report:
        ap.print_help()
        return
    from generator.inject import natural_breaches  # local import: inject imports profiles
    specs = population(args.n, args.seed)
    print(f"\nPopulation: {args.n} natural draws (before rejection sampling or defects)\n")
    print_table(distribution_rows(specs), ("Metric", "Generated", "Reference"))
    print("\nNatural rule-breach rates in the population (clean files are resampled until none):\n")
    rates = natural_breaches(specs)
    print_table([(k, _pct(v)) for k, v in rates.items()], ("Rule", "Breach rate"))
    try:
        from generator.build import build_dataset
        files = build_dataset(args.seed)
        print(f"\nDataset: {len(files)} files after rejection sampling and defect injection\n")
        print_table(distribution_rows([f.spec for f in files]), ("Metric", "Generated", "Reference"))
        clean = [f.spec for f in files if not f.label["defects"]]
        print(f"\nClean files only ({len(clean)}): these must pass every rule, so they are a selected subset\n")
        print_table(distribution_rows(clean), ("Metric", "Generated", "Reference"))
        print(
            "\nWhy the dataset differs from the population: only draws that pass the rules\n"
            "(or breach exactly the injected one) are kept, which shifts income, ticket size\n"
            "and repayment mix, and always removes borrowers with 3+ existing microfinance\n"
            "lenders from clean files (R3). The CRIF lender mix is matched by the population,\n"
            "not by the clean files."
        )
    except ImportError:
        pass


if __name__ == "__main__":
    main()
