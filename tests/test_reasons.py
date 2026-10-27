from datetime import date

from agent.reasons import TEMPLATES, officer_notes
from agent.schemas import Decision, DocType, Evidence, Flag, Route, Severity
from rules.policy import BREACH, check_p1, check_r1, check_r2, check_r3, check_r4
from tests.factories import loan, proposed


def _decision(flags, results=()):
    return Decision(file_id="F", route=Route.RETURN, profile="rbi_mfin", flags=flags,
                    reasons_for_field_officer=[], needs_human_because=[], rule_results=list(results))


def _flag(rule_id, code, severity=Severity.RETURN, doc=DocType.PASSBOOK):
    return Flag(code=code, rule_id=rule_id, severity=severity, message=f"{code} message",
                evidence=[Evidence(source_doc=doc, field="x", value="v")])


def test_every_return_check_has_a_template():
    returns = {r for r, (_, sev) in BREACH.items() if sev is Severity.RETURN} | {"X-DOCS", "X-SIGN"}
    assert returns <= set(TEMPLATES)


def test_rule_notes_carry_the_numbers(cfg):
    results = [
        check_r1(30_000, cfg.param("R1", "max_annual_income")),
        check_r2(9_200, [loan(1_000)], proposed(1_090, "weekly"), cfg.param("R2", "max_repayment_ratio")),
        check_r3([loan(lender=x) for x in "ABC"], proposed(), 3),
        check_r4([loan(outstanding=190_000)], proposed(amount=50_000), cfg.param("R4", "max_indebtedness")),
        check_p1(date(1960, 1, 1), date(2026, 9, 1), 18, 60),
    ]
    flags = [_flag(r.rule_id, BREACH[r.rule_id][0]) for r in results]
    notes = {n.rule_id: n for n in officer_notes(_decision(flags, results), cfg)}

    assert "₹3,60,000" in notes["R1"].en and "₹3,00,000" in notes["R1"].hi
    assert "₹5,723.33 a month" in notes["R2"].en and "62.2%" in notes["R2"].en
    assert "प्रति माह" in notes["R2"].hi and "50.0%" in notes["R2"].hi
    assert "4 microfinance lenders" in notes["R3"].en and "4 माइक्रोफाइनेंस" in notes["R3"].hi
    assert "₹2,40,000" in notes["R4"].en and "₹2,00,000" in notes["R4"].hi
    assert "66 years" in notes["P1"].en and "18–60" in notes["P1"].hi


def test_document_and_signature_notes(cfg):
    notes = officer_notes(_decision([_flag("X-DOCS", "D1", doc=DocType.PASSBOOK), _flag("X-SIGN", "D9")]), cfg)
    assert "passbook is missing" in notes[0].en and "बैंक पासबुक" in notes[0].hi
    assert "thumb impression" in notes[1].en and "अंगूठे" in notes[1].hi


def test_escalations_are_not_officer_notes_and_unknown_returns_fall_back(cfg):
    flags = [_flag("X-NAME", "D2", Severity.ESCALATE), _flag("X-NEW", "D99")]
    [note] = officer_notes(_decision(flags), cfg)
    assert (note.code, note.en) == ("D99", "D99 message")
    assert note.hi.endswith("D99 message")
