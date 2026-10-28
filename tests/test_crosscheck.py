"""Cross-document checks. The name and address sweeps run over every name and
place the generator can produce; the agent code itself never imports generator/."""

import numpy as np
import pytest

from agent import crosscheck as xc
from agent.extract_models import (
    ApplicationFormOut,
    IncomeAssessmentOut,
    MemberRow,
    Observation,
    PassbookOut,
    PassbookRow,
    to_document_extraction,
)
from agent.schemas import DocType, Extraction, Severity
from generator.names import (
    DEVA,
    GROUPS,
    STATE_DEVA,
    STATES,
    Address,
    PersonName,
    legit_variant,
    material_mismatch,
    variant_kinds,
    village_pin,
)
from tests import oracle

T = 0.75


# --- transliteration ------------------------------------------------------------

@pytest.mark.parametrize("deva, latin", [
    ("राम", "Ram"), ("मौर्य", "Maurya"), ("भंवरी", "Bhanwari"), ("चांदपुर", "Chandpur"),
    ("वर्मा", "Verma"), ("बेगम", "Begum"), ("एतवा", "Etwa"), ("अहिरवार", "Ahirwar"),
    ("फूलमनी", "Phulmani"), ("ख़ान", "Khan"), ("क़ुरैशी", "Qureshi"), ("सिद्दीक़ी", "Siddiqui"),
    ("लक्ष्मी", "Lakshmi"), ("लक्ष्मी", "Laxmi"), ("उरांव", "Oraon"), ("तिर्की", "Tirkey"),
    ("खेड़ा", "Kheda"), ("भीलवाड़ा", "Bhilwara"), ("पथरिया", "Patharia"), ("सायको", "Saiko"),
])
def test_devanagari_word_matches_its_romanisation(deva, latin):
    assert xc.word_keys(deva) & xc.word_keys(latin)


def test_transliterate_for_display():
    assert xc.transliterate("राम ४२") == "rama 42"
    assert xc.transliterate("Ram") == "Ram"


def test_schwa_variants_are_bounded():
    assert len(xc.spellings("कमलनयनपरमसरल")) <= 4 ** xc._MAX_OPTIONAL_SCHWAS * 2


# --- names ---------------------------------------------------------------------------

@pytest.mark.parametrize("a, b", [
    ("Sunita Devi", "Sunita D."), ("K. Selvi", "Selvi K."), ("Bandi Padma", "B. Padma"),
    ("Hetalben Parmar", "Hetal Parmar"), ("Mohammad Rafiq Khan", "Md. Rafik Khan"),
    ("Manjula", "Manjula N."), ("कैलाश गुर्जर", "Kailash G."), ("Smt. Geeta Verma", "Gita Verma"),
    ("Etwa Oraon", "Etwa O."), ("उरांव एतवा", "Etwa Oraon"),
])
def test_legitimate_variants_match(a, b):
    assert xc.names_match(a, b) and xc.names_match(b, a)


@pytest.mark.parametrize("a, b", [
    ("Rakesh Kumar Verma", "Suresh Kumar Verma"), ("Ramesh Mahto", "Umesh Mahto"),
    ("Sabina Bibi", "Shabana Bibi"), ("Manju Meena", "Manoj Meena"), ("K. Selvi", "K. Kavitha"),
    ("Sunita D.", "Sunita K."), ("G. P.", "Gopal Patel"), ("", "Gopal"), ("राम", "Ramu"),
])
def test_different_people_do_not_match(a, b):
    assert not xc.names_match(a, b)


def _all_generator_names():
    for g in GROUPS:
        for givens, patterns in ((g.given_a, g.patterns_a), (g.given_b, g.patterns_b)):
            for given in givens:
                for pattern in patterns:
                    for surname in g.surnames:
                        tokens = tuple(pattern.format(g=given, s=surname).split())
                        gi = next(i for i, t in enumerate(tokens) if t.startswith(given))
                        yield g, PersonName(tokens, gi, g.key)


# The generator's own tables disagree with the matcher in two cases. Neither
# occurs in the 120 labelled files; both are recorded rather than accommodated.
# - "Sabitri" → "Sabita" is listed as a spelling variant, but they are
#   different names (Sabita is not a spelling of Savitri/Sabitri).
# - material_mismatch() on a "-bhai" given name can return the same given name
#   without the suffix ("Jigneshbhai Parmar" → "Jignesh Parmar"): the same person.
GENERATOR_VARIANT_DISAGREEMENTS = {"Sabita"}
GENERATOR_MISMATCH_DISAGREEMENTS = {"Jigneshbhai", "Maheshbhai"}


def test_every_generator_name_variant_and_mismatch():
    variant_misses, mismatch_hits = [], []
    for g, name in _all_generator_names():
        hindi = g.hindi_belt and all(t in DEVA for t in name.tokens)
        forms = [name.latin] + ([name.devanagari()] if hindi else [])
        if hindi:
            assert xc.names_match(name.devanagari(), name.latin), name.latin
        for seed in range(6):
            if variant_kinds(name):
                _, variant = legit_variant(name, np.random.default_rng(seed))
                if not set(variant.split()) & GENERATOR_VARIANT_DISAGREEMENTS:
                    variant_misses += [(f, variant) for f in forms if not xc.names_match(f, variant)]
            other = material_mismatch(name, np.random.default_rng(seed))
            if not set(name.tokens) & GENERATOR_MISMATCH_DISAGREEMENTS:
                mismatch_hits += [(f, other) for f in forms if xc.names_match(f, other)]
    assert variant_misses == []
    assert mismatch_hits == []


def test_no_two_generator_names_collide():
    words = sorted({w for g in GROUPS for w in (*g.given_a, *g.given_b, *g.surnames) if len(w) > 1})
    latin = [(a, b) for i, a in enumerate(words) for b in words[i + 1:] if xc.names_match(a, b)]
    deva = [(a, b) for a in words if a in DEVA for b in words if b != a and xc.names_match(DEVA[a], b)]
    assert latin == [] and deva == []


# --- addresses ----------------------------------------------------------------------

def _hindi_belt_addresses():
    for state in STATES.values():
        if state.name in STATE_DEVA:
            for district in state.districts:
                for village in district.villages:
                    yield Address("H.No. 5, Ward 3", village, district.name, state.name,
                                  village_pin(state.name, district.name, village))


def test_addresses_across_scripts_with_and_without_pin():
    addrs = list(_hindi_belt_addresses())
    for a in addrs:
        assert xc.addresses_match(a.devanagari(), a.latin("bill"))[0]
        assert xc.addresses_match(a.devanagari().replace(a.pin, ""), a.latin("bill").replace(a.pin, ""))[0]
        for b in addrs:
            if b == a:
                continue
            assert not xc.addresses_match(a.devanagari(), b.latin("bill"))[0]
            assert not xc.addresses_match(a.devanagari().replace(a.pin, ""),
                                          b.latin("bill").replace(b.pin, ""))[0]


def test_address_pin_and_fallbacks():
    assert xc.pin_code("ग्राम कुर्सी २२५१८५") == "225185"
    assert xc.pin_code("no pin here") is None
    assert xc.addresses_match("Kursi", "H.No. 4")[0]  # nothing to compare: not a mismatch


@pytest.mark.parametrize("address, pin", [
    ("Belagavi, Karnataka S91035", "591035"),   # S→5 (SYN-F033 in v2)
    ("Gumla, Jharkhand 8350O6", "835006"),      # O→0
    ("Distr. Kursi, UP 2I518l", "215181"),      # I→1 and l→1
    ("Damoh, MP 47019B", "470198"),             # B→8
    ("मकान नं. 23S, जिला दमोह 470197", "470197"),  # the house number is not a PIN: left alone
])
def test_pin_lookalike_letters_are_read_as_digits(address, pin):
    assert xc.pin_code(address) == pin


@pytest.mark.parametrize("address", [
    "Village BIBLIO, Distr. Gaya",        # a word, not a PIN
    "Ward SOIlBS 1234, Gaya",             # digits outside the token don't count towards it
    "Bihar 8OOOO1",                       # only 2 real digits: too unsure to read as a PIN
    "Pune 41100",                         # 5 digits
    "Pune 4110055",                       # 7 digits
    "PINS0I1B5X",                         # part of a longer word
])
def test_only_pin_shaped_tokens_are_normalised(address):
    assert xc.pin_code(address) is None


def test_a_misread_pin_still_matches_the_address_proof():
    same, detail = xc.addresses_match("H.No. 100, Ward 2, Village Raybag, Belagavi, Karnataka S91035",
                                      "Ward 2, Raybag, Belagavi, Karnataka 591035")
    assert same and detail == "PIN 591035 vs 591035"
    assert not xc.addresses_match("Belagavi, Karnataka S91035", "Belagavi, Karnataka 591036")[0]


# --- passbook -----------------------------------------------------------------------

def _passbook(rows, confidence=1.0):
    out = PassbookOut(account_holder=oracle.text("A"), transactions=rows, observations=[])
    doc = to_document_extraction(DocType.PASSBOOK, out)
    doc.fields["transactions"].confidence = confidence
    return doc


def _row(day, deposit=None, withdrawal=None, balance=None, kind="entry", confidence=1.0):
    return PassbookRow(kind=kind, date=day, particulars="X", withdrawal=withdrawal, deposit=deposit,
                       balance=balance, confidence=confidence)


def test_inflows_sum_deposits_per_calendar_month():
    rows = [_row("2026-06-01", balance=100, kind="opening_balance"),
            _row("2026-06-07", deposit=300, balance=400), _row("2026-06-08", withdrawal=50, balance=350),
            _row("2026-06-30", deposit=200, balance=550), _row("2026-07-02", deposit=1000, balance=1550)]
    f = xc.passbook_inflows(_passbook(rows, confidence=0.9))
    assert f.value == [500, 1000]
    assert f.confidence == 0.9
    assert "06/2026: ₹500" in f.source_hint


def test_inflows_unreconciled_balance_escalates():
    rows = [_row("2026-06-01", balance=100, kind="opening_balance"),
            _row("2026-06-07", deposit=300, balance=500)]  # 100 + 300 ≠ 500: a misread row
    f = xc.passbook_inflows(_passbook(rows))
    assert f.confidence == 0.0
    assert "does not reconcile" in f.source_hint


def test_inflows_unreadable_date_or_balance_escalates():
    rows = [_row(None, deposit=300, balance=300), _row("2026-06-09", deposit=1, balance=None)]
    f = xc.passbook_inflows(_passbook(rows))
    assert f.confidence == 0.0
    assert "unreadable date" in f.source_hint and "balance unreadable" in f.source_hint


def test_inflows_without_rows():
    assert xc.passbook_inflows(_passbook([])) is None


# --- checks on one file ----------------------------------------------------------------

def _clean():
    lbl = oracle.label("SYN-F013")
    return oracle.borrower_file(lbl), oracle.outputs(lbl)


def _extraction(outputs) -> Extraction:
    return Extraction(file_id="SYN-F013", model="test", prompt_version="test",
                      documents={d: to_document_extraction(d, o) for d, o in outputs.items()})


def test_clean_file_raises_nothing(cfg):
    file, outs = _clean()
    assert xc.run_crosschecks(file, _extraction(outs), cfg) == []


def test_low_confidence_fields_are_not_compared(cfg):
    """A low-confidence value is already escalated by confidence_flags(); cross-
    checks don't also blame it on a mismatch. (Fields with a system copy are the
    exception: see test_low_confidence_loan_amount_mismatch_is_still_d10.)"""
    file, outs = _clean()
    form: ApplicationFormOut = outs[DocType.APPLICATION_FORM]
    form.applicant_name = oracle.text("Somebody Else", confidence=0.3)
    form.dob = oracle.day("1950-01-01", confidence=0.3)
    assert xc.run_crosschecks(file, _extraction(outs), cfg) == []


def test_low_confidence_loan_amount_mismatch_is_still_d10(cfg):
    """SYN-F012 in Stage 3: the form read ₹63,000 at confidence 0.70 against a
    ₹60,000 system record, and only the low-confidence flag was raised."""
    file, outs = _clean()
    form: ApplicationFormOut = outs[DocType.APPLICATION_FORM]
    form.loan_amount = oracle.amount(int(file.proposed_loan.amount) + 3000, confidence=0.7)
    [f] = xc.run_crosschecks(file, _extraction(outs), cfg)
    assert (f.code, f.rule_id, f.severity) == ("D10", "X-LOAN-AMT", Severity.ESCALATE)
    assert "read at low confidence" in f.message
    assert "model confidence 0.70" in f.evidence[0].detail
    assert f.evidence[1].detail == "lender system record"

    # Same value as the system record at low confidence: nothing from this check.
    form.loan_amount = oracle.amount(int(file.proposed_loan.amount), confidence=0.3)
    assert xc.run_crosschecks(file, _extraction(outs), cfg) == []


def test_name_anchor_falls_back_to_identity():
    file, outs = _clean()
    del outs[DocType.APPLICATION_FORM]
    outs[DocType.PASSBOOK].account_holder = oracle.text("Somebody Else")
    flags = xc.check_names(_extraction(outs), T)
    assert [(f.code, f.evidence[0].source_doc, f.evidence[1].source_doc) for f in flags] == [
        ("D2", DocType.IDENTITY, DocType.PASSBOOK)]


def test_no_name_anchor():
    file, outs = _clean()
    del outs[DocType.APPLICATION_FORM], outs[DocType.IDENTITY]
    assert xc.check_names(_extraction(outs), T) == []


def test_signature_missing_is_return():
    file, outs = _clean()
    outs[DocType.APPLICATION_FORM].signature_present = oracle.flag(False)
    [f] = xc.check_signature(_extraction(outs), T)
    assert (f.code, f.severity) == ("D9", Severity.RETURN)


def test_loan_amount_checked_against_system_record_not_model_impression():
    file, outs = _clean()
    form: ApplicationFormOut = outs[DocType.APPLICATION_FORM]
    # The model reports an overwritten digit on the loan amount, but the amount
    # matches the system record: no flag. The system record decides this field.
    form.observations = [Observation(kind="overwritten_digit", field="loan_amount",
                                     description="thick 5", confidence=0.95)]
    assert xc.check_alterations(file, _extraction(outs), T) == []

    form.loan_amount = oracle.amount(int(file.proposed_loan.amount) + 2000)
    [f] = xc.check_alterations(file, _extraction(outs), T)
    assert (f.code, f.rule_id, f.severity) == ("D10", "X-LOAN-AMT", Severity.ESCALATE)
    assert [e.source_doc for e in f.evidence] == [DocType.APPLICATION_FORM, "proposed_loan"]
    assert "low confidence" not in f.message and "model confidence 1.00" in f.evidence[0].detail


def test_visual_alteration_on_fields_without_a_system_copy():
    file, outs = _clean()
    income: IncomeAssessmentOut = outs[DocType.INCOME_ASSESSMENT]
    income.observations = [
        Observation(kind="font_mismatch", field="household_monthly_income", description="first digit bolder",
                    confidence=0.9),
        Observation(kind="overwritten_digit", field="page", description="smudge", confidence=0.4),  # below threshold
        Observation(kind="other", field="page", description="stain", confidence=0.99),  # not an alteration kind
    ]
    [f] = xc.check_alterations(file, _extraction(outs), T)
    assert (f.code, f.rule_id) == ("D10", "X-VISUAL")
    assert f.evidence[0].value == str(income.household_monthly_income.value)


def test_household_total_must_equal_members_sum():
    file, outs = _clean()
    income: IncomeAssessmentOut = outs[DocType.INCOME_ASSESSMENT]
    income.household_monthly_income = oracle.amount(income.household_monthly_income.value + 30_000)
    [f] = xc.check_alterations(file, _extraction(outs), T)
    assert (f.code, f.rule_id) == ("D10", "X-INC-SUM")

    income.members.append(MemberRow(name="X", relation="Child", age=9, occupation=None,
                                    monthly_income=None, confidence=1.0))
    assert xc.check_alterations(file, _extraction(outs), T) == []  # an unreadable row: can't add up


def test_missing_document_is_return():
    lbl = oracle.label("SYN-F024")  # D1
    [f] = xc.check_completeness(oracle.borrower_file(lbl))
    assert (f.code, f.severity, f.evidence[0].value) == ("D1", Severity.RETURN, "missing")


def test_dob_and_address_mismatch():
    file, outs = _clean()
    outs[DocType.APPLICATION_FORM].dob = oracle.day("1990-02-01")
    outs[DocType.ADDRESS_PROOF].address = oracle.text("Vill- Elsewhere, Dist- Nowhere, Bihar - 800001")
    e = _extraction(outs)
    assert [f.code for f in xc.check_dob(e, T)] == ["D3"]
    assert [f.code for f in xc.check_address(e, T)] == ["D11"]
    del outs[DocType.ADDRESS_PROOF]
    assert xc.check_address(_extraction(outs), T) == []
