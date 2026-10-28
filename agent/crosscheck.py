"""Deterministic cross-document and integrity checks. The model extracts; this
module compares. Nothing here calls a model or reads ground truth.

Checks (each returns Flags with evidence):
- D1  a required document is missing                       → RETURN
- D2  the applicant's name differs materially across documents → ESCALATE
      (spelling, transliteration and initial variants are tolerated: D2v)
- D3  the form DOB differs from the identity document DOB  → ESCALATE
- D9  the applicant's signature / thumb impression is missing → RETURN
- D10 possible alteration                                  → ESCALATE
      - a field the lender also holds in its own system (the loan amount) is
        compared with that record at any confidence; the model's visual
        impression isn't used
      - other fields: the model's overwritten-digit / font-mismatch observation,
        and household total ≠ sum of the members' incomes
- D11 the address proof is for a different address         → ESCALATE

Income vs passbook (P2) is decided in rules/; this module only turns passbook
rows into monthly inflows for it.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal
from itertools import product
from typing import Any

from agent.extract_models import parse_date
from agent.schemas import (
    PROPOSED_LOAN_SOURCE,
    BorrowerFile,
    DocType,
    DocumentExtraction,
    Evidence,
    ExtractedField,
    Extraction,
    Flag,
    ObservationKind,
    Severity,
)
from rules.config import PolicyConfig
from rules.policy import inr

DOC_LABEL = {d: d.value.replace("_", " ") for d in DocType}

# --- Devanagari → Latin -------------------------------------------------------
# A plain phonetic transliteration, enough to compare names and places across
# scripts. Precision isn't needed: matching goes through phonetic keys.

_VOWELS = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri",
           "ए": "e", "ऐ": "ai", "ओ": "o", "औ": "au", "ऑ": "o"}
_MATRAS = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e",
           "ै": "ai", "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e"}
_CONSONANTS = {"क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh",
               "ज": "j", "झ": "jh", "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh",
               "ण": "n", "त": "t", "थ": "th", "द": "d", "ध": "dh", "न": "n", "प": "p",
               "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r", "ल": "l",
               "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h", "ळ": "l"}
# ड़ / ढ़ are romanised both ways: Bagdi, Kheda but Bhilwara. "|" separates spellings.
_NUKTA_FORMS = {"क": "q", "ख": "kh", "ग": "g", "ज": "z", "ड": "r|d", "ढ": "rh|dh", "फ": "f"}
_NASALS = {"ं": "n", "ँ": "n"}
_VIRAMA, _NUKTA, _VISARGA = "्", "़", "ः"
DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

# Token kinds while transliterating: consonant, vowel, inherent vowel (schwa),
# nasal, and anything else (spaces, punctuation, Latin text).
_C, _V, _I, _N, _O = "C", "V", "I", "N", "O"
_MAX_OPTIONAL_SCHWAS = 5
_SCHWA_SPELLINGS = ("a", "e", "u", "")
_FINAL_SCHWA_SPELLINGS = ("a", "")


def _devanagari_tokens(text: str) -> list[tuple[str, str]]:
    # NFD splits precomposed nukta letters (e.g. U+095B) into consonant + nukta.
    chars = unicodedata.normalize("NFD", text.translate(DEVANAGARI_DIGITS))
    out: list[tuple[str, str]] = []
    i = 0
    while i < len(chars):
        c = chars[i]
        if c in _CONSONANTS:
            sound = _CONSONANTS[c]
            if i + 1 < len(chars) and chars[i + 1] == _NUKTA:
                sound = _NUKTA_FORMS.get(c, sound)
                i += 1
            out.append((_C, sound))
            nxt = chars[i + 1] if i + 1 < len(chars) else ""
            if nxt in _MATRAS:
                out.append((_V, _MATRAS[nxt]))
                i += 1
            elif nxt == _VIRAMA:
                i += 1
            else:
                out.append((_I, "a"))
        elif c in _VOWELS:
            out.append((_V, _VOWELS[c]))
        elif c in _NASALS:
            out.append((_N, _NASALS[c]))
        elif c not in (_NUKTA, _VISARGA, _VIRAMA):
            out.append((_O, c))
        i += 1
    return out


def spellings(word: str) -> set[str]:
    """Every plausible Latin spelling of one word. Latin text passes through.

    Hindi often doesn't pronounce a consonant's inherent vowel, and
    romanisations are inconsistent about it: भंवरी is "Bhanwari" but चांदपुर
    is "Chandpur", राम is "Ram", वर्मा is "Verma" and बेगम is "Begum". So each
    inherent vowel may be written a, e, u or not at all (word-finally only a or
    not at all), and a word yields a small set of candidates. Vowels written as
    matras are never changed."""
    tokens = _devanagari_tokens(word)
    schwas = [j for j, (kind, _) in enumerate(tokens) if kind == _I][:_MAX_OPTIONAL_SCHWAS]
    last = len(tokens) - 1
    options = []
    for j, (kind, sound) in enumerate(tokens):
        if j in schwas:
            options.append(_FINAL_SCHWA_SPELLINGS if j == last else _SCHWA_SPELLINGS)
        else:
            options.append(tuple(sound.split("|")) if kind == _C else (sound,))
    return {"".join(choice) for choice in product(*options)}


def transliterate(text: str) -> str:
    """One readable Latin form (every inherent vowel kept, first spelling), for display."""
    return "".join(s.split("|")[0] for _, s in _devanagari_tokens(text))


# --- phonetic keys --------------------------------------------------------------

_SPELLING_RULES = [  # applied in order to a lower-case Latin word
    ("ksh", "x"), ("chh", "c"), ("ch", "c"), ("kh", "k"), ("gh", "g"), ("jh", "j"),
    ("th", "t"), ("dh", "d"), ("ph", "f"), ("bh", "b"), ("sh", "s"), ("rh", "r"),
    ("qui", "ki"), ("q", "k"), ("z", "j"), ("w", "v"), ("iya", "ia"),
    ("ee", "i"), ("oo", "u"), ("aa", "a"), ("ai", "e"), ("ei", "e"), ("au", "o"), ("ou", "o"),
]

# Romanisations no spelling rule can derive, keyed by phonetic key. A lender
# would grow this from reviewer feedback on false D2 flags.
KNOWN_SPELLINGS = {"uranv": "oraon"}  # उरांव / Oraon


def phonetic_key(latin: str) -> str:
    """Collapse spelling differences that don't change a name: aspirates,
    vowel length, q/k, z/j, w/v, ksh/x, doubled letters. Vowel *quality* is
    kept, so Rakesh / Ramesh and Sabina / Shabana stay different."""
    key = re.sub(r"[^a-z]", "", latin.lower())
    key = re.sub(r"ay(?=[^aeiou]|$)", "ai", key)  # Saiko / सायको "sayko"
    for old, new in _SPELLING_RULES:
        key = key.replace(old, new)
    if len(key) > 2:
        key = re.sub(r"ey$|y$", "i", key)  # Tirkey / तिर्की
    key = re.sub(r"(.)\1+", r"\1", key)
    return KNOWN_SPELLINGS.get(key, key)


def word_keys(word: str, strip: Callable[[str], str] = lambda w: w) -> frozenset[str]:
    keys = {phonetic_key(strip(s)) for s in spellings(word)}
    return frozenset(k for k in keys if k)


# --- names ------------------------------------------------------------------------

ABBREVIATIONS = {"md": "mohammad", "mohd": "mohammad", "mohammed": "mohammad", "muhammad": "mohammad"}
HONORIFICS = {"smt", "shri", "sri", "shrimati", "mr", "mrs", "ms"}
HONORIFIC_SUFFIXES = ("ben", "bhai")


def _strip_honorific_suffix(word: str) -> str:
    """Hetalben → Hetal, Jigneshbhai → Jignesh."""
    for suffix in HONORIFIC_SUFFIXES:
        if word.lower().endswith(suffix) and len(word) > len(suffix) + 2:
            return word[: -len(suffix)]
    return word


@dataclass(frozen=True)
class NameToken:
    keys: frozenset[str]
    first: str  # first letter as written (transliterated), for matching initials
    initial: bool  # "G." or a lone letter


def name_tokens(name: str) -> list[NameToken]:
    tokens = []
    for raw in re.split(r"[\s,]+", name):
        latin = re.sub(r"[^a-z]", "", transliterate(raw).lower())
        if not latin or latin in HONORIFICS:
            continue
        word = ABBREVIATIONS.get(latin, raw)
        keys = word_keys(word, _strip_honorific_suffix)
        if keys:
            tokens.append(NameToken(keys, first=latin[0], initial=len(latin) == 1))
    return tokens


_VOWEL_LETTERS = set("aeiou")


def _tokens_match(a: NameToken, b: NameToken) -> bool:
    if a.initial or b.initial:
        # Same letter, same sound (q/k, w/v ...), or two vowels: an initial
        # vowel is spelled freely across scripts (Oraon / उरांव "uranv").
        return (
            a.first == b.first
            or bool({k[0] for k in a.keys} & {k[0] for k in b.keys})
            or {a.first, b.first} <= _VOWEL_LETTERS
        )
    return bool(a.keys & b.keys)


def names_match(a: str, b: str) -> bool:
    """Same person? Every token of the shorter name must pair with a distinct
    token of the longer one (initials pair with any token sharing the letter),
    and at least one pair must be two full words."""
    ta, tb = name_tokens(a), name_tokens(b)
    if not ta or not tb:
        return False
    short, long = (ta, tb) if len(ta) <= len(tb) else (tb, ta)
    unused = list(range(len(long)))
    full_pair = False
    # Full words first so an initial can't take the token a full word needs.
    for tok in sorted(short, key=lambda t: t.initial):
        candidates = [j for j in unused if _tokens_match(tok, long[j])]
        if not candidates:
            return False
        j = next((j for j in candidates if not long[j].initial), candidates[0])
        full_pair = full_pair or not (tok.initial or long[j].initial)
        unused.remove(j)
    return full_pair


# --- addresses ----------------------------------------------------------------------

_PIN = re.compile(r"(?<!\d)(\d{6})(?!\d)")
# A 6-character token of digits and look-alike letters, with at least 4 real digits:
# a PIN code with a misread digit ("S91035"). Found on eval data (v2, SYN-F033 et al.).
_PIN_LOOKALIKE = re.compile(r"(?<![0-9A-Za-z])(?=(?:[SOIlB]*[0-9]){4})([0-9SOIlB]{6})(?![0-9A-Za-z])")
_PIN_DIGITS = str.maketrans("SOIlB", "50118")
_ADDRESS_WORDS = frozenset().union(*(word_keys(w) for w in (
    "h", "no", "house", "ward", "vill", "village", "dist", "district", "po", "ps",
    "मकान", "नं", "वार्ड", "ग्राम", "जिला", "गांव",
)))


def pin_code(address: str) -> str | None:
    """The last 6-digit PIN in the address. Look-alike letters inside a PIN-shaped
    token are read as the digits they resemble (S→5, O→0, I/l→1, B→8); nothing
    else in the address is normalised."""
    text = _PIN_LOOKALIKE.sub(lambda m: m.group(1).translate(_PIN_DIGITS), address.translate(DEVANAGARI_DIGITS))
    pins = _PIN.findall(text)
    return pins[-1] if pins else None


def place_words(address: str) -> list[frozenset[str]]:
    """Key sets for the place-name words of an address (no numbers or labels)."""
    words = [w for w in re.split(r"[\s,.\-/:]+", address.translate(DEVANAGARI_DIGITS))
             if w and not any(ch.isdigit() for ch in w)]
    return [k for k in (word_keys(w) for w in words) if k and not k & _ADDRESS_WORDS]


def addresses_match(a: str, b: str) -> tuple[bool, str]:
    """PIN codes decide when both are printed. Otherwise every place name on the
    shorter address (village, district, state) must appear on the other."""
    pa, pb = pin_code(a), pin_code(b)
    if pa and pb:
        return pa == pb, f"PIN {pa} vs {pb}"
    wa, wb = place_words(a), place_words(b)
    if not wa or not wb:
        return True, "no PIN or place names to compare"
    short, long = sorted((wa, wb), key=len)
    missing = [w for w in short if not any(w & other for other in long)]
    if missing:
        return False, f"no PIN on both; {len(missing)} place name(s) not found on the other address"
    return True, "no PIN on both; all place names match"


# --- passbook -----------------------------------------------------------------------

def passbook_inflows(doc: DocumentExtraction) -> ExtractedField[Any] | None:
    """Deposits summed per calendar month, oldest first. The running balance is
    re-added row by row; if it doesn't reconcile, or a deposit can't be placed
    in a month, a row was probably misread, so the series gets confidence 0 and
    escalates rather than feeding P2 silently."""
    txns = doc.fields.get("transactions")
    if txns is None or not txns.value:
        return None
    rows = txns.value
    by_month: dict[tuple[int, int], int] = defaultdict(int)
    problems = []
    balance = None
    for i, row in enumerate(rows):
        if row["kind"] == "opening_balance":
            balance = row["balance"]
            continue
        deposit, withdrawal = row.get("deposit") or 0, row.get("withdrawal") or 0
        on = parse_date(row.get("date"))
        if on is None:
            if deposit:
                problems.append(f"row {i + 1}: deposit with an unreadable date")
        else:
            by_month[(on.year, on.month)] += deposit
        if balance is not None and row.get("balance") is not None:
            if balance + deposit - withdrawal != row["balance"]:
                problems.append(
                    f"row {i + 1}: balance {inr(balance)} + {inr(deposit)} − {inr(withdrawal)} "
                    f"≠ {inr(row['balance'])}"
                )
        elif row.get("balance") is None:
            problems.append(f"row {i + 1}: balance unreadable")
        balance = row.get("balance")

    months = sorted(by_month)
    summary = "; ".join(f"{m:02d}/{y}: {inr(by_month[(y, m)])}" for y, m in months)
    hint = f"deposits summed per calendar month ({summary})"
    if problems:
        hint += "; running balance does not reconcile: " + "; ".join(problems[:3])
    return ExtractedField(
        value=[by_month[m] for m in months] or None,
        confidence=0.0 if problems or not months else txns.confidence,
        source_doc=DocType.PASSBOOK,
        source_hint=hint,
    )


# --- the checks -----------------------------------------------------------------------

def _reliable(extraction: Extraction, doc: DocType, name: str, threshold: float) -> ExtractedField | None:
    """A field we can compare: present and at or above the confidence threshold.
    Anything less is already escalated by rules.policy.confidence_flags()."""
    d = extraction.documents.get(doc)
    f = d.fields.get(name) if d else None
    if f is None or f.value is None or f.confidence < threshold:
        return None
    return f


def _ev(f: ExtractedField, field: str, value: str | None = None) -> Evidence:
    return Evidence(source_doc=f.source_doc, field=field, value=value or str(f.value),
                    detail=f.source_hint)


def check_completeness(file: BorrowerFile) -> list[Flag]:
    return [
        Flag(
            code="D1", rule_id="X-DOCS", severity=Severity.RETURN,
            message=f"The {DOC_LABEL[d]} is missing from the file.",
            evidence=[Evidence(source_doc=d, field="document", value="missing")],
        )
        for d in DocType if d not in file.document_paths
    ]


NAME_FIELDS = {
    DocType.APPLICATION_FORM: "applicant_name",
    DocType.IDENTITY: "name",
    DocType.ADDRESS_PROOF: "name",
    DocType.PASSBOOK: "account_holder",
}


def check_names(extraction: Extraction, threshold: float) -> list[Flag]:
    """Each document's name against the application form (the applicant's own
    declaration), or the identity card when the form is missing or unreadable."""
    names = {d: f for d, n in NAME_FIELDS.items() if (f := _reliable(extraction, d, n, threshold))}
    anchor = next((d for d in (DocType.APPLICATION_FORM, DocType.IDENTITY) if d in names), None)
    if anchor is None:
        return []
    flags = []
    for doc, f in names.items():
        if doc is anchor or names_match(str(names[anchor].value), str(f.value)):
            continue
        flags.append(Flag(
            code="D2", rule_id="X-NAME", severity=Severity.ESCALATE,
            message=(f"The name on the {DOC_LABEL[doc]} (\"{f.value}\") does not match the "
                     f"{DOC_LABEL[anchor]} (\"{names[anchor].value}\"), beyond a spelling or initial variant."),
            evidence=[_ev(names[anchor], NAME_FIELDS[anchor]), _ev(f, NAME_FIELDS[doc])],
        ))
    return flags


def check_dob(extraction: Extraction, threshold: float) -> list[Flag]:
    form = _reliable(extraction, DocType.APPLICATION_FORM, "dob", threshold)
    ident = _reliable(extraction, DocType.IDENTITY, "dob", threshold)
    if form is None or ident is None or form.value == ident.value:
        return []
    return [Flag(
        code="D3", rule_id="X-DOB", severity=Severity.ESCALATE,
        message=f"Date of birth on the application form ({form.value}) differs from the identity document ({ident.value}).",
        evidence=[_ev(form, "dob"), _ev(ident, "dob")],
    )]


def check_address(extraction: Extraction, threshold: float) -> list[Flag]:
    form = _reliable(extraction, DocType.APPLICATION_FORM, "address", threshold)
    proof = _reliable(extraction, DocType.ADDRESS_PROOF, "address", threshold)
    if form is None or proof is None:
        return []
    same, detail = addresses_match(str(form.value), str(proof.value))
    if same:
        return []
    return [Flag(
        code="D11", rule_id="X-ADDR", severity=Severity.ESCALATE,
        message="The address proof is for a different address from the application form.",
        evidence=[
            Evidence(source_doc=DocType.APPLICATION_FORM, field="address", value=str(form.value), detail=detail),
            Evidence(source_doc=DocType.ADDRESS_PROOF, field="address", value=str(proof.value), detail=detail),
        ],
    )]


def check_signature(extraction: Extraction, threshold: float) -> list[Flag]:
    sig = _reliable(extraction, DocType.APPLICATION_FORM, "signature_present", threshold)
    if sig is None or sig.value is not False:
        return []
    return [Flag(
        code="D9", rule_id="X-SIGN", severity=Severity.RETURN,
        message="The applicant's signature or thumb impression is missing on the application form.",
        evidence=[_ev(sig, "signature_present", sig.raw_text or "empty")],
    )]


# Fields the lender also holds in its own system. A difference from the system
# record is checked here in code; the model's visual impression isn't used for them.
SYSTEM_COPIES: dict[tuple[DocType, str], tuple[str, Callable[[BorrowerFile], Decimal]]] = {
    (DocType.APPLICATION_FORM, "loan_amount"): ("amount", lambda f: f.proposed_loan.amount),
}
VISUAL_KINDS = {ObservationKind.OVERWRITTEN_DIGIT, ObservationKind.FONT_MISMATCH}


def check_alterations(file: BorrowerFile, extraction: Extraction, threshold: float) -> list[Flag]:
    flags = []
    for (doc, name), (system_field, system_value) in SYSTEM_COPIES.items():
        # Compared at any confidence: a difference from the system record is a D10
        # signal whether or not the read was confident (low confidence is escalated
        # separately by confidence_flags(), but that flag alone hides the mismatch).
        d = extraction.documents.get(doc)
        f = d.fields.get(name) if d else None
        if f is None or f.value is None or Decimal(f.value) == system_value(file):
            continue
        read = "" if f.confidence >= threshold else " (read at low confidence)"
        detail = "; ".join(filter(None, [f.source_hint, f"model confidence {f.confidence:.2f}"]))
        flags.append(Flag(
            code="D10", rule_id="X-LOAN-AMT", severity=Severity.ESCALATE,
            message=(f"The {name.replace('_', ' ')} on the {DOC_LABEL[doc]} ({inr(Decimal(f.value))}{read}) differs "
                     f"from the lender's system record ({inr(system_value(file))}); check for alteration."),
            evidence=[
                Evidence(source_doc=f.source_doc, field=name, value=inr(Decimal(f.value)), detail=detail),
                Evidence(source_doc=PROPOSED_LOAN_SOURCE, field=system_field, value=inr(system_value(file)),
                         detail="lender system record"),
            ],
        ))

    for doc, d in extraction.documents.items():
        for o in d.observations:
            if o.kind not in VISUAL_KINDS or o.confidence < threshold or (doc, o.field) in SYSTEM_COPIES:
                continue
            f = d.fields.get(o.field)
            flags.append(Flag(
                code="D10", rule_id="X-VISUAL", severity=Severity.ESCALATE,
                message=f"Possible alteration on the {DOC_LABEL[doc]} ({o.field}): {o.description}",
                evidence=[Evidence(
                    source_doc=doc, field=o.field,
                    value=str(f.value) if f is not None and f.value is not None else "",
                    detail=f"{o.kind.value}, model confidence {o.confidence:.2f}",
                )],
            ))

    total = _reliable(extraction, DocType.INCOME_ASSESSMENT, "household_monthly_income", threshold)
    members = _reliable(extraction, DocType.INCOME_ASSESSMENT, "members", threshold)
    if total is not None and members is not None:
        incomes = [m.get("monthly_income") for m in members.value]
        if None not in incomes and sum(incomes) != total.value:
            flags.append(Flag(
                code="D10", rule_id="X-INC-SUM", severity=Severity.ESCALATE,
                message=(f"The household income total ({inr(total.value)}) does not equal the sum of the "
                         f"members' incomes ({inr(sum(incomes))}); check for alteration."),
                evidence=[
                    _ev(total, "household_monthly_income", inr(total.value)),
                    _ev(members, "members[].monthly_income", " + ".join(inr(x) for x in incomes)),
                ],
            ))
    return flags


def run_crosschecks(file: BorrowerFile, extraction: Extraction, cfg: PolicyConfig) -> list[Flag]:
    t = cfg.confidence_threshold
    return [
        *check_completeness(file),
        *check_names(extraction, t),
        *check_dob(extraction, t),
        *check_address(extraction, t),
        *check_signature(extraction, t),
        *check_alterations(file, extraction, t),
    ]
