"""eval.calibration: field matching, buckets, threshold choice, offline re-routing."""

import shutil

import pytest

from agent.schemas import DocType, Route
from eval import calibration as cal
from rules.config import load_policy_config
from tests import eval_fixtures as ef


@pytest.mark.parametrize("name,got,true,ok", [
    ("applicant_name", "Kailash G", "Kailash G.", True),
    ("applicant_name", "  KAILASH  GURJAR ", "Kailash Gurjar", True),
    ("applicant_name", "कैलाश गुर्जर", "कैलाश गुर्जर", True),
    ("applicant_name", "कैलाश गूजर", "कैलाश गुर्जर", False),
    ("applicant_name", "Rahul Shinde", "Santosh Shinde", False),
    ("id_number", "SYN-23249807", "SYN 23249807", True),
    ("id_number", "SYN-23249801", "SYN-23249807", False),
    ("dob", "1970-04-27", "1970-04-27", True),
    ("dob", "1970-04-21", "1970-04-27", False),
    ("loan_amount", 63000, 63000, True),
    ("loan_amount", 60000, 63000, False),
    ("loan_amount", "not a number", 63000, False),
    ("signature_present", True, True, True),
    ("signature_present", True, False, False),
    ("monthly_inflows", [7290, 7370], [7290, 7370], True),
    ("monthly_inflows", [7290, 7380], [7290, 7370], False),
    ("applicant_name", None, "Kailash Gurjar", False),  # missing counts as wrong
])
def test_value_matches(name, got, true, ok):
    assert cal.value_matches(name, got, true) is ok


def test_address_tolerates_label_abbreviations_but_not_other_numbers_or_places():
    printed = "H.No. 189, Ward 9, Vill- Domkal, Dist- Murshidabad, West Bengal - 742251"
    assert cal.address_matches("H.No. 189, Ward 9, Village Domkal, District Murshidabad, West Bengal 742251", printed)
    assert not cal.address_matches("H.No. 189, Ward 9, Vill- Domkal, Dist- Murshidabad, West Bengal - 742252", printed)
    assert not cal.address_matches("H.No. 18, Ward 9, Vill- Domkal, Dist- Murshidabad, West Bengal - 742251", printed)
    assert not cal.address_matches("H.No. 189, Ward 9, Vill- Jalangi, Dist- Murshidabad, West Bengal - 742251", printed)
    hindi = "मकान नं. 36, वार्ड 2, ग्राम ढाणी कलां, जिला टोंक, राजस्थान 304026"
    assert cal.address_matches("मकान नं. ३६, वार्ड २, ग्राम ढाणी कलां, जिला टोंक, राजस्थान ३०४०२६", hindi)


def test_members_match_on_count_and_incomes():
    true = [{"name": "A", "monthly_income": 8900}, {"name": "B", "monthly_income": 0}]
    assert cal.members_match([{"monthly_income": None}, {"monthly_income": 8900}], true)
    assert not cal.members_match([{"monthly_income": 8900}], true)
    assert not cal.members_match([{"monthly_income": 9800}, {"monthly_income": 0}], true)
    assert not cal.members_match(None, true)


def test_perfect_extraction_scores_every_required_field_correct():
    cfg = load_policy_config()
    scores = cal.score_fields(ef.result("SYN-F003"), cfg)
    assert len(scores) == sum(len(v) for v in cfg.required_fields.values())
    assert all(s.correct for s in scores)
    assert all(s.language == "hi" and s.difficulty == "hard" for s in scores)


def test_missing_document_is_skipped_and_a_failed_call_scores_wrong_at_zero():
    cfg = load_policy_config()
    assert not any(s.doc == "income_assessment" for s in cal.score_fields(ef.result("SYN-F040"), cfg))  # D1

    def lose_identity(outputs):
        del outputs[DocType.IDENTITY]

    scores = cal.score_fields(ef.result("SYN-F013", edit=lose_identity), cfg)
    ident = [s for s in scores if s.doc == "identity"]
    assert ident and all(not s.correct and s.confidence == 0.0 for s in ident)


def score(conf, correct, file_id="F"):
    return cal.FieldScore(file_id=file_id, doc="d", field="f", confidence=conf, correct=correct,
                          difficulty="easy", language="en", extracted="", true="")


def test_buckets_and_recommendation():
    scores = ([score(0.3, False)] * 5 + [score(0.6, False)] * 2 + [score(0.6, True)] * 8
              + [score(0.85, True)] * 49 + [score(0.85, False)] + [score(1.0, True)] * 50)
    rows = {b["bucket"]: b for b in cal.buckets(scores)}
    assert rows["0.0–0.5"] == {"bucket": "0.0–0.5", "n": 5, "correct": 0, "accuracy": 0.0}
    assert rows["0.5–0.7"]["accuracy"] == 0.8
    assert rows["0.9–1.0"]["n"] == 50  # 1.0 falls in the top bucket
    # >= 0.65: 99/100 correct (99%); >= 0.5: 107/110 (97.3%)
    assert cal.recommend(scores) == 0.65
    assert cal.recommend([score(0.99, False)]) is None


def test_two_fold_reports_a_threshold_per_half():
    scores = [score(0.95, True, f"F{i}") for i in range(10)] + [score(0.4, False, f"F{i}") for i in range(10)]
    folds = cal.two_fold(scores)
    assert [f["threshold"] for f in folds] == [0.5, 0.5]
    assert all(f["held_out_accuracy_at_or_above"]["accuracy"] == 1.0 for f in folds)


def test_reroute_reproduces_stored_routes_at_the_original_threshold():
    cfg = load_policy_config()
    for f in ef.CURATED:
        r = ef.result(f)
        assert cal.reroute(r, cfg) is r.decision.route, f


def test_tradeoff_raises_escalations_as_the_threshold_rises():
    def soften(outputs):
        outputs[DocType.IDENTITY].id_number.confidence = 0.72

    results = [ef.result("SYN-F013", edit=soften), ef.result("SYN-F004")]
    c = cal.calibrate(results)
    rows = {row["threshold"]: row for row in c["tradeoff"]}
    assert rows[0.7]["escalation_rate"] == 0.0
    assert rows[0.75]["escalation_rate"] == 0.5  # F013 now escalates on its 0.72 field
    assert rows[0.7]["route_accuracy"] == 1.0 and rows[0.75]["route_accuracy"] == 0.5
    assert c["fields"]["accuracy"] == 1.0 and c["recommended_threshold"] == 0.5
    assert "| 0.75 ← current |" in cal.render(c)


def test_write_threshold_replaces_the_line_and_its_comment_only(tmp_path):
    path = tmp_path / "config.yaml"
    shutil.copy(cal.DEFAULT_CONFIG_PATH, path)
    before = path.read_text(encoding="utf-8")
    cal.write_threshold(0.85, "claude-haiku-5-5, 120 files", path)
    after = path.read_text(encoding="utf-8")
    assert "PLACEHOLDER" not in after and "confidence_threshold: 0.85" in after
    assert "# Calibrated in Stage 4 from eval data: claude-haiku-5-5, 120 files" in after
    assert load_policy_config(path).confidence_threshold == 0.85
    assert after.split("default_profile")[0] == before.split("default_profile")[0]  # header untouched
    assert after.split("required_fields:")[1] == before.split("required_fields:")[1]  # rest untouched


def test_cli_shows_but_does_not_write_without_the_flag(tmp_path, capsys, monkeypatch):
    run_dir = ef.write([ef.result("SYN-F013"), ef.result("SYN-F004")], tmp_path / "run")
    written = []
    monkeypatch.setattr(cal, "write_threshold", lambda *a, **k: written.append(a))
    assert cal.main([str(run_dir)]) == 0
    assert "| Confidence | Fields |" in capsys.readouterr().out and not written
    assert cal.main([str(run_dir), "--write", "0.83"]) == 2 and not written  # not an evaluated candidate
    assert cal.main([str(run_dir), "--write", "0.85"]) == 0 and written[0][0] == 0.85
    assert cal.main([str(tmp_path / "empty")]) == 1


def test_revive_turns_stored_dates_back_into_dates():
    r = ef.result("SYN-F013")
    assert isinstance(r.extraction.documents[DocType.IDENTITY].fields["dob"].value, str)
    revived = cal.revive(r.extraction)
    assert not isinstance(revived.documents[DocType.IDENTITY].fields["dob"].value, str)
    assert isinstance(r.extraction.documents[DocType.IDENTITY].fields["dob"].value, str)  # original untouched
    assert Route.READY is r.decision.route


def test_decision_explains_a_kept_threshold_against_the_cumulative_pick():
    # Top bucket carries the average; 0.8–0.9 is 90% accurate; one wrong field at 0.6.
    scores = ([score(0.95, True)] * 95 + [score(0.85, True)] * 9 + [score(0.85, False)]
              + [score(0.6, False)] + [score(0.6, True)])
    bks = cal.buckets(scores)
    trade = [{"threshold": t, "silent_errors": n, "ready_files_with_silent_error": 0, "escalation_rate": e,
              "route_accuracy": a, "fields_at_or_above": {}} for t, n, e, a in ((0.5, 2, 0.1, 0.9), (0.75, 1, 0.2, 0.8))]
    pick = cal.recommend(scores)
    assert pick == 0.5
    d = cal.decision(scores, bks, trade, pick, kept=0.75)
    assert d["top_bucket"]["n"] == 95 and d["top_bucket"]["accuracy"] == 1.0
    assert [b["bucket"] for b in d["buckets_below_top"]] == ["0.5–0.7", "0.8–0.9"]  # empty buckets left out
    assert d["newly_passing_if_lowered"] | {"to": 0.5, "n": 2, "correct": 1} == d["newly_passing_if_lowered"]
    assert d["silent_errors_at_kept"]["n"] == 1 and d["silent_errors_at_kept"]["by_field"] == {"d.f": 1}
    text = cal.render_decision(d, cal.TARGET_ACCURACY)
    assert text.splitlines()[2] == "**Kept at 0.75.**" and "picks 0.5" in text
    assert "no confidence band below 0.9 reaches 98%" in text
    assert "1 more wrong values" in text
    assert cal.render_decision(cal.decision(scores, bks, trade, 0.75, kept=0.75), 0.98).endswith(
        "also the cumulative rule's pick.")


def test_decision_summary_counts_low_confidence_escalations_and_what_lowering_lets_through():
    def addr(c, ok):
        return cal.FieldScore("F", "application_form", "address", c, ok, "hard", "hi", "x", "y")
    scores = [score(0.95, True)] * 98 + [addr(0.6, False), addr(0.6, False), addr(0.6, True)]
    d = cal.decision(scores, cal.buckets(scores), [], 0.5, kept=0.75, low_conf_only_files=2)
    d["version"] = "v2"
    assert cal.render_decision(d, cal.TARGET_ACCURACY).splitlines()[2] == (
        "**Kept at 0.75.** On v2 only 2 files escalate for low confidence alone, and lowering to 0.5 would let "
        "2 wrong addresses through.")


def test_calibrate_records_the_decision_at_the_configured_threshold():
    c = cal.calibrate([ef.result("SYN-F004")])
    assert c["decision"]["kept"] == load_policy_config().confidence_threshold
    assert "### Threshold decision" in cal.render(c)
