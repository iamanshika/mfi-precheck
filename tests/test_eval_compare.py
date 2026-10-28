from agent.schemas import DocType
from eval import compare
from eval.calibration import doc_accuracy, score_fields
from rules.config import load_policy_config
from tests import eval_fixtures as ef
from tests.test_eval_metrics import break_passbook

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


def test_compare_renders_every_headline_row_and_the_document_table():
    v = [ef.result(f) for f in IDS]
    text = compare.render(compare.compare(v, v))
    for row in ("Route accuracy", "Escalation rate", "Low-confidence-only escalations", "Defect recall",
                "Return precision", "false flags", "₹ per file", "| identity |"):
        assert row in text
    assert "right → wrong in v2" not in text  # nothing regressed
