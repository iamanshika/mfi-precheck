"""eval.failures: one primary cause per wrong decision, and the language × difficulty table."""

from agent.schemas import DocType, Evidence, Flag, Route, Severity
from eval import failures
from rules.config import load_policy_config
from tests import eval_fixtures as ef


def items(r):
    return failures.classify(r, load_policy_config())


def income(value):
    def edit(outputs):
        outputs[DocType.INCOME_ASSESSMENT].household_monthly_income.value = value
    return edit


def test_correct_decisions_produce_no_items():
    for f in ef.CURATED:
        assert items(ef.result(f)) == [], f


def test_misread_on_a_hard_scan_is_ocr_even_when_the_file_is_hindi():
    found = items(ef.result("SYN-F118", edit=income(9_000)))  # hard / hi, D4 needs the true income
    # one misread (₹30,900 read as ₹9,000) hides D4 and raises false D5 (ratio), D8 (vs passbook)
    # and D10 (total no longer equals the members' sum): all traced to the same cause
    assert [(i["kind"], i["code"]) for i in found] == [
        ("wrong_route", "RETURN→ESCALATE"), ("missed_defect", "D4"), ("false_flag", "D5"),
        ("false_flag", "D8"), ("false_flag", "D10")]
    assert {i["cause"] for i in found} == {"ocr_hard_scan"}
    assert "income_assessment.household_monthly_income read '9000'" in found[1]["evidence"]


def test_misread_on_a_hindi_file_that_is_not_hard_is_hindi():
    def same_dob(outputs):  # medium / hi, D3: the form DOB differs from the identity DOB
        outputs[DocType.APPLICATION_FORM].dob.value = outputs[DocType.IDENTITY].dob.value

    found = items(ef.result("SYN-F112", edit=same_dob))
    assert {(i["kind"], i["code"], i["cause"]) for i in found} >= {("missed_defect", "D3", "hindi")}


def test_misread_on_an_easy_english_file_is_an_extraction_miss():
    found = items(ef.result("SYN-F092", edit=income(60_000)))  # easy / en, D5 only breaches at the true income
    assert ("missed_defect", "D5", "extraction_miss") in {(i["kind"], i["code"], i["cause"]) for i in found}


def test_correct_fields_with_a_missing_flag_is_a_rule_edge_case():
    r = ef.with_flags(ef.result("SYN-F099"), lambda f: f.code != "D6")  # D6 comes from bureau data only
    r.decision.route = Route.READY
    found = items(r)
    assert [(i["kind"], i["cause"]) for i in found] == [("wrong_route", "rule_edge_case"),
                                                        ("missed_defect", "rule_edge_case")]


def test_a_flag_on_correctly_read_fields_is_over_flagging():
    r = ef.result("SYN-F013").model_copy(deep=True)
    r.decision.flags.append(Flag(code="D11", rule_id="X-ADDR", severity=Severity.ESCALATE, message="addresses differ",
                                 evidence=[Evidence(source_doc=DocType.APPLICATION_FORM, field="address", value="x")]))
    r.decision.route = Route.ESCALATE
    found = items(r)
    assert {(i["kind"], i["code"], i["cause"]) for i in found} == {
        ("wrong_route", "READY→ESCALATE", "over_flagging"), ("false_flag", "D11", "over_flagging")}


def test_low_confidence_on_a_correct_field_is_over_escalation():
    def unsure(outputs):
        outputs[DocType.IDENTITY].id_number.confidence = 0.4

    found = items(ef.result("SYN-F013", edit=unsure))
    assert len(found) == 1 and found[0]["cause"] == "over_flagging"
    assert "identity.id_number" in found[0]["evidence"]


def test_a_failed_extraction_call_is_an_extraction_miss():
    def lose_form(outputs):
        del outputs[DocType.APPLICATION_FORM]

    found = items(ef.result("SYN-F004", edit=lose_form))  # hard / en, D9 needs the form
    assert ("missed_defect", "D9", "ocr_hard_scan") in {(i["kind"], i["code"], i["cause"]) for i in found}


def test_missed_d10_on_a_field_with_no_system_copy_is_a_missed_observation():
    r = ef.with_flags(ef.result("SYN-F107"), lambda f: f.code != "D10")  # hard / en; income tampered
    found = items(r)
    d10 = next(i for i in found if i["code"] == "D10")
    assert d10["cause"] == "ocr_hard_scan" and "no alteration observation" in d10["evidence"]


def test_analyse_groups_by_cause_and_builds_the_cross_table(tmp_path, capsys):
    results = [ef.result("SYN-F118", edit=income(9_000)), ef.result("SYN-F092", edit=income(60_000)),
               ef.result("SYN-F013"), ef.result("SYN-F003")]
    a = failures.analyse(results)
    assert a["wrong_routes"] == 2
    assert a["by_cause"]["ocr_hard_scan"]["wrong_routes"] == 1
    assert a["by_cause"]["extraction_miss"]["example"]["file_id"] == "SYN-F092"
    assert a["by_cause"]["hindi"]["example"] is None
    hard_hi = a["cross_table"]["hi/hard"]
    assert hard_hi == {**hard_hi, "files": 2, "wrong_routes": 1, "missed_or_false_defects": 4, "misread_fields": 1}
    assert a["cross_table"]["en/easy"]["wrong_routes"] == 1 and a["cross_table"]["en/medium"]["files"] == 0

    run_dir = ef.write(results, tmp_path / "run")
    assert failures.main([str(run_dir), "--all-items"]) == 0
    out = capsys.readouterr().out
    assert "| hi/hard | 2 | 1 | 4 | 1/" in out and "SYN-F118 [hard/hi]" in out
    assert failures.main([str(tmp_path / "empty")]) == 1
