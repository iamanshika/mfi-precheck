from agent.schemas import DocType
from eval import compare
from eval.calibration import doc_accuracy, score_fields
from rules.config import load_policy_config
from tests import eval_fixtures as ef
from tests.test_eval_metrics import break_passbook, soften_id

IDS = ["SYN-F004", "SYN-F013", "SYN-F063"]


def misread_name(outputs):
    outputs[DocType.IDENTITY].name.value = "Someone Else"


def test_doc_accuracy_groups_fields_by_document_type():
    scores = [s for f in IDS for s in score_fields(ef.result(f, edit=misread_name), load_policy_config())]
    acc = doc_accuracy(scores)
    assert acc["identity"]["fields"]["name"] == {"n": 3, "correct": 0, "accuracy": 0.0}
    assert acc["income_assessment"]["accuracy"] == 1.0


def test_a_field_that_flips_right_to_wrong_flags_its_document_type():
    v1 = [ef.result(f) for f in IDS]
    v2 = [ef.result("SYN-F004", edit=break_passbook), ef.result("SYN-F013", edit=misread_name), ef.result("SYN-F063")]
    c = compare.compare(v1, v2)
    by_doc = c["fields"]["by_doc"]
    assert by_doc["identity"]["worse"] and by_doc["identity"]["right_to_wrong"] == 1
    assert by_doc["passbook"]["worse"]
    assert not by_doc["income_assessment"]["worse"]
    lost = {(w["file_id"], w["doc"], w["field"]) for w in c["fields"]["right_to_wrong"]}
    assert ("SYN-F013", "identity", "name") in lost and ("SYN-F004", "passbook", "monthly_inflows") in lost
    assert c["fields"]["wrong_to_right"] == []

    back = compare.compare(v2, v1)["fields"]  # the other way round, the same fields improve
    assert {(w["file_id"], w["doc"], w["field"]) for w in back["wrong_to_right"]} == lost


def test_a_file_wrong_in_both_runs_is_explained_per_run():
    v1 = [ef.result("SYN-F013", edit=break_passbook), ef.result("SYN-F063")]
    v2 = [ef.result("SYN-F013", edit=soften_id), ef.result("SYN-F063")]
    (p,) = compare.persistent_failures(v1, v2)
    assert p["file_id"] == "SYN-F013" and p["v1"]["route"] == p["v2"]["route"] == "ESCALATE"
    assert [w["trigger"] for w in p["v1"]["why"]] == ["passbook.monthly_inflows"]
    assert p["v2"]["why"][0] | {"trigger": "identity.id_number", "value_wrong": False} == p["v2"]["why"][0]
    text = compare.render_persistent([p])
    assert "the value was wrong" in text and "the value was right" in text and "Different causes" in text
    assert compare.render_persistent([]) == "No file is routed wrong in both v1 and v2."


def test_compare_renders_every_headline_row_and_the_document_table():
    v = [ef.result(f) for f in IDS]
    text = compare.render(compare.compare(v, v))
    for row in ("Route accuracy", "Escalation rate", "Low-confidence-only escalations", "Defect recall",
                "Return precision", "false flags", "₹ per file", "| identity |"):
        assert row in text
    assert "right → wrong in v2" not in text  # nothing regressed
