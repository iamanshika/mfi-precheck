"""Plain-language notes for the field officer, in English and Hindi.

Only RETURN flags become notes: those are what a field officer can fix with the
borrower. ESCALATE items go to a senior reviewer through needs_human_because.

The notes are templates filled from the rule results, not model output, so
every sentence is auditable and can't state a reason the rules didn't find.
"""

from __future__ import annotations

import re
from collections.abc import Callable

from agent.schemas import Decision, DocType, Flag, OfficerNote, RuleResult, Severity
from rules.config import PolicyConfig
from rules.policy import inr, pct

DOC_EN = {d: d.value.replace("_", " ") for d in DocType}
DOC_HI = {
    DocType.APPLICATION_FORM: "ऋण आवेदन पत्र",
    DocType.IDENTITY: "पहचान पत्र",
    DocType.ADDRESS_PROOF: "पते का प्रमाण",
    DocType.PASSBOOK: "बैंक पासबुक",
    DocType.INCOME_ASSESSMENT: "परिवार की आय का आकलन",
}

Template = Callable[[Flag, RuleResult | None, PolicyConfig], tuple[str, str]]


def _d1(flag: Flag, _r: RuleResult | None, _c: PolicyConfig) -> tuple[str, str]:
    doc = DocType(flag.evidence[0].source_doc)
    return (
        f"The {DOC_EN[doc]} is missing from the file. Please collect it from the borrower and resubmit.",
        f"फ़ाइल में {DOC_HI[doc]} नहीं है। कृपया उधारकर्ता से लेकर फ़ाइल दोबारा जमा करें।",
    )


def _d9(_f: Flag, _r: RuleResult | None, _c: PolicyConfig) -> tuple[str, str]:
    return (
        "The applicant has not signed or put a thumb impression on the application form. "
        "Please get it signed and resubmit.",
        "आवेदन पत्र पर आवेदक के हस्ताक्षर या अंगूठे का निशान नहीं है। "
        "कृपया हस्ताक्षर करवाकर फ़ाइल दोबारा जमा करें।",
    )


def _r1(_f: Flag, r: RuleResult | None, cfg: PolicyConfig) -> tuple[str, str]:
    cap = inr(cfg.param("R1", "max_annual_income"))
    return (
        f"The household's assessed income is {r.computed} a year, above the {cap} limit for a "
        "microfinance loan. Please recheck the income assessment with the borrower.",
        f"परिवार की आकलित सालाना आय {r.computed} है, जो माइक्रोफाइनेंस ऋण की सीमा {cap} से अधिक है। "
        "कृपया उधारकर्ता के साथ आय का आकलन दोबारा जाँचें।",
    )


def _r2(_f: Flag, r: RuleResult | None, cfg: PolicyConfig) -> tuple[str, str]:
    limit = pct(cfg.param("R2", "max_repayment_ratio"))
    amount, share = re.fullmatch(r"(.+)/month \((.+)\)", r.computed).groups()
    return (
        f"With this loan, repayments on all the household's loans would be {amount} a month, "
        f"{share} of household income. The limit is {limit}. A smaller loan or a longer tenure may fit.",
        f"इस ऋण को मिलाकर परिवार के सभी ऋणों की किस्तें {amount} प्रति माह होंगी, जो परिवार की आय का "
        f"{share} है। सीमा {limit} है। कम राशि या लंबी अवधि का ऋण उपयुक्त हो सकता है।",
    )


def _r3(_f: Flag, r: RuleResult | None, cfg: PolicyConfig) -> tuple[str, str]:
    limit = int(cfg.param("R3", "max_lenders"))
    count = r.computed.split()[0]
    return (
        f"The borrower would have {count} microfinance lenders including us. The limit is {limit}. "
        "An existing loan must be closed first.",
        f"हमें मिलाकर उधारकर्ता के {count} माइक्रोफाइनेंस ऋणदाता हो जाएँगे। सीमा {limit} है। "
        "पहले कोई मौजूदा ऋण बंद होना चाहिए।",
    )


def _r4(_f: Flag, r: RuleResult | None, cfg: PolicyConfig) -> tuple[str, str]:
    cap = inr(cfg.param("R4", "max_indebtedness"))
    return (
        f"Total microfinance and unsecured debt including this loan would be {r.computed}, above the "
        f"{cap} limit. A smaller loan amount may fit.",
        f"इस ऋण को मिलाकर कुल माइक्रोफाइनेंस और असुरक्षित कर्ज़ {r.computed} हो जाएगा, जो {cap} की सीमा से अधिक है। "
        "कम राशि का ऋण उपयुक्त हो सकता है।",
    )


def _p1(_f: Flag, r: RuleResult | None, cfg: PolicyConfig) -> tuple[str, str]:
    lo, hi = int(cfg.param("P1", "min_age")), int(cfg.param("P1", "max_age"))
    age = r.computed.split()[0]
    return (
        f"The borrower is {age} years old on the application date. Our policy lends to ages {lo}–{hi}.",
        f"आवेदन की तारीख़ पर उधारकर्ता की उम्र {age} साल है। हमारी नीति {lo}–{hi} साल की उम्र तक ऋण देती है।",
    )


TEMPLATES: dict[str, Template] = {
    "X-DOCS": _d1, "X-SIGN": _d9, "R1": _r1, "R2": _r2, "R3": _r3, "R4": _r4, "P1": _p1,
}


def officer_notes(decision: Decision, cfg: PolicyConfig) -> list[OfficerNote]:
    results = {r.rule_id: r for r in decision.rule_results}
    notes = []
    for flag in decision.flags:
        if flag.severity is not Severity.RETURN:
            continue
        template = TEMPLATES.get(flag.rule_id)
        if template is None:  # a new RETURN check without a template yet
            en, hi = flag.message, f"कृपया यह बिंदु जाँचें: {flag.message}"
        else:
            en, hi = template(flag, results.get(flag.rule_id), cfg)
        notes.append(OfficerNote(code=flag.code, rule_id=flag.rule_id, en=en, hi=hi))
    return notes
