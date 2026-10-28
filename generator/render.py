"""HTML -> PNG with Playwright.

Each document is a Jinja2 template filled from a FileSpec. Values a person
writes by hand use the Kalam font; printed values use Noto Sans. Fonts load from
generator/fonts, so rendering never touches the network.
"""

from __future__ import annotations

import tempfile
from collections.abc import Iterable
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from jinja2 import Environment, FileSystemLoader, StrictUndefined
from markupsafe import Markup

from agent.schemas import DocType, Frequency
from generator.inject import format_amount
from generator.names import PLACE_DEVA, Address
from generator.profiles import OCCUPATION_HI, PURPOSE_HI, THIS_LENDER, to_deva
from generator.spec import FileSpec

HERE = Path(__file__).parent
FONT_DIR = (HERE / "fonts").resolve()
MAX_LONG_EDGE = 1568  # the standard Claude vision tier's long edge; the dataset is rendered at this
HIRES_LONG_EDGE = 2576  # the high-resolution tier (Haiku 5.5 and Sonnet 5.5 among others); used by build --hires

PAGE_SIZE: dict[DocType, tuple[int, int]] = {
    DocType.APPLICATION_FORM: (794, 1123),
    DocType.INCOME_ASSESSMENT: (794, 1123),
    DocType.ADDRESS_PROOF: (794, 1000),
    DocType.PASSBOOK: (760, 1080),
    DocType.IDENTITY: (760, 520),
}

# (English, Hindi). Hindi pages print the Hindi label with the English beneath.
TEXT: dict[str, tuple[str, str]] = {
    "app_title": ("Microfinance Loan Application Form", "माइक्रोफाइनेंस ऋण आवेदन पत्र"),
    "app_sub": ("Individual loan · To be filled in by the applicant with the field officer",
                "व्यक्तिगत ऋण · आवेदक द्वारा क्षेत्र अधिकारी के साथ भरा जाए"),
    "branch": ("Branch", "शाखा"), "form_no": ("Form no.", "फ़ॉर्म सं."), "date": ("Date", "दिनांक"),
    "sec_applicant": ("1. Applicant details", "1. आवेदक का विवरण"),
    "name": ("Applicant name", "आवेदक का नाम"), "dob": ("Date of birth", "जन्म तिथि"),
    "address": ("Residential address", "निवास का पता"), "mobile": ("Mobile no.", "मोबाइल नं."),
    "occupation": ("Occupation", "व्यवसाय"), "id_type": ("ID document", "पहचान पत्र"),
    "id_no": ("ID number", "पहचान पत्र संख्या"), "nominee": ("Nominee name", "नामित व्यक्ति का नाम"),
    "sec_loan": ("2. Loan requested", "2. ऋण का विवरण"),
    "amount": ("Loan amount (₹)", "ऋण राशि (₹)"), "tenure": ("Tenure", "अवधि"),
    "frequency": ("Repayment frequency", "किस्त की आवृत्ति"), "purpose": ("Purpose of loan", "ऋण का उद्देश्य"),
    "sec_bank": ("3. Bank account and household", "3. बैंक खाता और परिवार"),
    "bank": ("Bank and branch", "बैंक और शाखा"), "account_no": ("Savings account no.", "बचत खाता संख्या"),
    "hh_size": ("Household members", "परिवार के सदस्य"), "earners": ("Earning members", "कमाने वाले सदस्य"),
    "sec_decl": ("4. Declaration", "4. घोषणा"),
    "decl_text": (
        "I declare that the information given above is true. I consent to the lender obtaining my credit "
        "report from a credit information company. I understand the loan terms explained to me.",
        "मैं घोषणा करता/करती हूँ कि ऊपर दी गई जानकारी सही है। मैं ऋणदाता को क्रेडिट सूचना कंपनी से मेरी "
        "क्रेडिट रिपोर्ट प्राप्त करने की सहमति देता/देती हूँ। मुझे ऋण की शर्तें समझा दी गई हैं।"),
    "sig_applicant": ("Signature / thumb impression of applicant", "आवेदक के हस्ताक्षर / अंगूठे का निशान"),
    "sig_officer": ("Field officer signature", "क्षेत्र अधिकारी के हस्ताक्षर"),
    "office_use": ("For office use: KYC verified ☐  Bureau pulled ☐  Checked by ________",
                   "कार्यालय उपयोग हेतु: KYC सत्यापित ☐  ब्यूरो रिपोर्ट ☐  जाँचकर्ता ________"),
    "ia_title": ("Household Income Assessment", "पारिवारिक आय आकलन"),
    "ia_sub": ("Filled in with the field officer at the household visit",
               "घर पर भेंट के समय क्षेत्र अधिकारी के साथ भरा गया"),
    "village": ("Village", "ग्राम"),
    "m_name": ("Member name", "सदस्य का नाम"), "m_rel": ("Relation", "संबंध"), "m_age": ("Age", "आयु"),
    "m_occ": ("Occupation", "व्यवसाय"), "m_income": ("Monthly income (₹)", "मासिक आय (₹)"),
    "total_income": ("Total household monthly income", "कुल पारिवारिक मासिक आय"),
    "ia_note": (
        "Income assessed for all household members following the lender's household income methodology "
        "(RBI Master Direction 2022, Annex I indicative methodology).",
        "परिवार के सभी सदस्यों की आय का आकलन ऋणदाता की पारिवारिक आय पद्धति के अनुसार किया गया "
        "(आरबीआई मास्टर डायरेक्शन 2022, अनुलग्नक I)।"),
    "officer": ("Field officer", "क्षेत्र अधिकारी"),
}
FREQ_TEXT = {Frequency.WEEKLY: ("Weekly", "साप्ताहिक"), Frequency.FORTNIGHTLY: ("Fortnightly", "पाक्षिक"),
             Frequency.MONTHLY: ("Monthly", "मासिक")}
OFFICERS = ("Ravi Shankar", "Priya Nair", "Anil Kumar", "Deepa Rao", "Farhan Ali", "Meera Joshi")


def _env() -> Environment:
    return Environment(loader=FileSystemLoader(HERE / "templates"), autoescape=True,
                       undefined=StrictUndefined, trim_blocks=True, lstrip_blocks=True)


ENV = _env()


def _dmy(iso_or_date: str | date) -> str:
    d = date.fromisoformat(iso_or_date) if isinstance(iso_or_date, str) else iso_or_date
    return d.strftime("%d/%m/%Y")


def _translator(lang: str):
    def t(key: str) -> Markup:
        en, hi = TEXT[key]
        if lang == "hi":
            return Markup('<span class="deva">{}</span> <small>{}</small>').format(hi, en)
        return Markup("{}").format(en)
    return t


def _sign_style(rng: np.random.Generator):
    """A signature sits crooked and stretched, never like a typed field."""
    def sign_style() -> str:
        return (f"display:inline-block; transform: rotate({rng.uniform(-9, 4):.1f}deg) "
                f"skewX({rng.uniform(-22, -8):.1f}deg) scaleX({rng.uniform(0.85, 1.25):.2f}) "
                f"translate({rng.normal(0, 6):.1f}px, {rng.normal(0, 4):.1f}px)")
    return sign_style


def _jitter(rng: np.random.Generator):
    def jitter(scale: float = 1.0) -> str:
        rot = rng.normal(0, 0.9 * scale)
        dx, dy = rng.normal(0, 1.5 * scale), rng.normal(0, 1.2 * scale)
        return f"transform: translate({dx:.1f}px, {dy:.1f}px) rotate({rot:.2f}deg)"
    return jitter


def _tamper_ctx(spec: FileSpec, doc: DocType) -> dict | None:
    t = spec.tamper
    if t is None or t.doc is not doc:
        return None
    return {"key": t.field, "digit_index": t.digit_index, "original_digit": t.original_digit,
            "new_digit": t.new_digit}


def context(spec: FileSpec, doc: DocType, rng: np.random.Generator) -> dict[str, Any]:
    hi = spec.language == "hi" and doc in (DocType.APPLICATION_FORM, DocType.INCOME_ASSESSMENT)
    lang = "hi" if hi else "en"
    w, h = PAGE_SIZE[doc]
    shown = spec.shown[doc]
    addr = Address(**spec.address)
    sign_mode = spec.signature if spec.signature != "none" else spec.meta.get("signature_was", "sign")
    given = spec.name.split()[spec.meta["given_index"]]
    officer = OFFICERS[spec.index % len(OFFICERS)]
    base: dict[str, Any] = {
        "lang": lang, "page_w": w, "page_h": h, "font_dir": FONT_DIR.as_uri(),
        "t": _translator(lang), "jitter": _jitter(rng), "tamper": _tamper_ctx(spec, doc),
        "lender": THIS_LENDER, "form_no": f"APP-{spec.file_id}",
        "app_date": _dmy(spec.application_date), "officer_sign": f"{officer[0]}. {officer.split()[-1]}",
        "officer_name": officer,
        "sign_text": to_deva(given) if hi else given,
        "sign_class": "deva" if hi else "", "sign_style": _sign_style(rng),
        # One faint diagonal watermark low on the page, sometimes a second higher up.
        "wm_low": round(float(rng.uniform(62, 76)), 1), "wm_high": round(float(rng.uniform(24, 36)), 1),
        "wm_second": bool(rng.random() < 0.5),
    }
    if doc is DocType.APPLICATION_FORM:
        primary = next(m.occupation for m in spec.members if m.occupation)
        freq_en, freq_hi = FREQ_TEXT[spec.proposed_loan.frequency]
        return base | {
            "branch": PLACE_DEVA[addr.district] if hi else addr.district,
            "applicant_name": shown["applicant_name"], "dob": _dmy(shown["dob"]),
            "address": shown["address"], "mobile": spec.mobile,
            "occupation": OCCUPATION_HI[primary] if hi else primary.capitalize(),
            "id_type": "Synthetic Identity Card", "id_number": spec.id_number,
            "nominee": to_deva(spec.nominee) if hi else spec.nominee,
            "loan_amount": format_amount(shown["loan_amount"]),
            "tenure": f"{spec.tenure_months} {'माह' if hi else 'months'}",
            "frequency": freq_hi if hi else freq_en,
            "purpose": PURPOSE_HI[spec.purpose] if hi else spec.purpose,
            "signature": spec.signature,
            "bank": f"{spec.passbook.bank}, {spec.passbook.branch.removesuffix(' Branch')}",
            "account_no": spec.passbook.account_no,
            "hh_size": len(spec.members), "earners": sum(1 for m in spec.members if m.occupation),
        }
    if doc is DocType.INCOME_ASSESSMENT:
        members = [m | {"income_text": format_amount(m["monthly_income"]) if m["monthly_income"] else "—"}
                   for m in shown["members"]]
        return base | {
            "applicant_name": spec.shown[DocType.APPLICATION_FORM]["applicant_name"],
            "village": PLACE_DEVA[addr.village] if hi else addr.village,
            "members": members, "total_income": format_amount(shown["household_monthly_income"]),
            "signature": sign_mode,
        }
    if doc is DocType.IDENTITY:
        return base | {"name": shown["name"], "dob": _dmy(shown["dob"]), "id_number": shown["id_number"],
                       "address": addr.latin("form"),
                       "issued": _dmy(date(spec.application_date.year - int(rng.integers(2, 9)), 6, 1))}
    if doc is DocType.ADDRESS_PROOF:
        bill = spec.bill
        bill_addr = Address(**spec.meta.get("bill_address", spec.address))
        energy = round(bill["amount"] * 0.78)
        fixed = round(bill["amount"] * 0.15)
        bd: date = bill["bill_date"]
        return base | {
            "name": shown["name"], "address": shown["address"], "district": bill_addr.district,
            "consumer_no": bill["consumer_no"], "meter_no": bill["meter_no"], "units": bill["units"],
            "energy": f"{energy:,}", "fixed": f"{fixed:,}", "duty": f"{bill['amount'] - energy - fixed:,}",
            "total": f"{bill['amount']:,}", "bill_date": _dmy(bd), "due_date": _dmy(bill["due_date"]),
            "period": f"{bill['period_start'].strftime('%d %b %Y')} – {bill['period_end'].strftime('%d %b %Y')}",
            "paid_on": _dmy(bill["paid_on"]) if bill["paid_on"] else None,
        }
    # passbook
    pb = spec.passbook
    rows = [{"date": t.on.strftime("%d-%m-%y"), "desc": t.description,
             "debit": format_amount(t.debit) + ".00" if t.debit else "",
             "credit": format_amount(t.credit) + ".00" if t.credit else "",
             "balance": format_amount(t.balance) + ".00"} for t in pb.txns]
    first, last = pb.txns[0].on, pb.txns[-1].on
    n = len(rows)
    return base | {
        "holder": shown["account_holder"], "branch": pb.branch, "ifsc": pb.ifsc,
        "account_no": pb.account_no, "customer_id": f"C{pb.account_no[-7:]}",
        "period": f"{first.replace(day=1).strftime('%d %b %Y')} – {last.strftime('%d %b %Y')}",
        "opening_date": first.replace(day=1).strftime("%d-%m-%y"),
        "opening": format_amount(pb.opening_balance) + ".00", "rows": rows,
        "row_font": 11 if n <= 40 else 10, "row_pad": 4 if n <= 32 else (2 if n <= 48 else 1),
    }


def render_html(spec: FileSpec, doc: DocType, rng: np.random.Generator) -> str:
    return ENV.get_template(f"{doc.value}.html").render(**context(spec, doc, rng))


def scale_for(doc: DocType, long_edge: int = MAX_LONG_EDGE) -> float:
    w, h = PAGE_SIZE[doc]
    return long_edge / max(w, h)


def render_pngs(jobs: Iterable[tuple[str, DocType, Path]], long_edge: int = MAX_LONG_EDGE) -> None:
    """Render (html, doc, out_path) jobs with one Chromium instance."""
    from playwright.sync_api import sync_playwright

    with sync_playwright() as p, tempfile.TemporaryDirectory() as tmp:
        browser = p.chromium.launch()
        contexts: dict[float, Any] = {}
        for i, (html, doc, out) in enumerate(jobs):
            scale = scale_for(doc, long_edge)
            if scale not in contexts:
                contexts[scale] = browser.new_context(device_scale_factor=scale, viewport={"width": 900, "height": 1200})
            page = contexts[scale].new_page()
            src = Path(tmp) / f"{i}.html"
            src.write_text(html, encoding="utf-8")
            page.goto(src.as_uri())
            page.evaluate("document.fonts.ready")
            out.parent.mkdir(parents=True, exist_ok=True)
            page.locator(".page").screenshot(path=str(out))
            page.close()
        browser.close()
