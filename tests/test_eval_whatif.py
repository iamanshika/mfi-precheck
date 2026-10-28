from agent.schemas import DocType, DocumentExtraction, ExtractedField
from eval.whatif import realign


def passbook(rows):
    def f(value, confidence=0.6):
        return ExtractedField(value=value, confidence=confidence, source_doc=DocType.PASSBOOK, source_hint="")
    return DocumentExtraction(doc_type=DocType.PASSBOOK, fields={"transactions": f(rows)})


ROWS = [  # (date, particulars, deposit, withdrawal) as printed; balances follow from them
    ("2026-07-05", "BY CASH", 5000, None),
    ("2026-07-12", "ATM WDL", None, 1000),
    ("2026-08-03", "UPI/CR SALE", 7000, None),
    ("2026-08-20", "CASH WDL", None, 2000),
    ("2026-09-02", "BY CASH", 4000, None),
    ("2026-09-15", "UPI/DR SHOP", None, 500),
]


def table(shift=0):
    """Rows as read: the amounts of row i paired with the date and particulars of row i - shift."""
    out = [{"kind": "opening_balance", "date": "2026-07-01", "particulars": "B/F", "deposit": None,
            "withdrawal": None, "balance": 1000}]
    bal = 1000
    for i, (_, _, dep, wdl) in enumerate(ROWS):
        j = i - shift
        date, part = (ROWS[j][0], ROWS[j][1]) if 0 <= j < len(ROWS) else (None, None)
        bal += (dep or 0) - (wdl or 0)
        out.append({"kind": "entry", "date": date, "particulars": part, "deposit": dep,
                    "withdrawal": wdl, "balance": bal})
    return out


def test_rows_read_in_line_are_verified_not_changed():
    got = realign.realigned(passbook(table()))
    assert got.value == [5000, 7000, 4000]
    assert got.confidence == realign.VERIFIED


def test_amounts_one_row_off_are_re_paired_with_their_dates():
    rows = table(shift=1)
    assert realign.production_inflows(passbook(rows)).value != [5000, 7000, 4000]
    got = realign.realigned(passbook(rows))
    assert got.value == [5000, 7000, 4000]
    assert "realigned dates by -1 row" in got.source_hint  # dates taken from the next row


def test_without_verification_the_models_confidence_is_kept():
    assert realign.realigned(passbook(table()), verify=False).confidence == 0.6
