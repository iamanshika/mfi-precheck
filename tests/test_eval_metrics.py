"""eval.metrics on RunResults built from labels (no API)."""

from decimal import Decimal

import pytest

from agent.schemas import DocType, Evidence, Flag, Route, Severity
from eval import metrics
from tests import eval_fixtures as ef


@pytest.fixture(scope="module")
def perfect():
    return [ef.result(f) for f in ef.CURATED]


def test_perfect_extraction_scores_perfectly(perfect):
    s = metrics.summarise(perfect)
    assert s["route_accuracy"] == {"k": 15, "n": 15, "pct": 100.0}
    assert s["defect_recall_overall"]["pct"] == 100.0
    for code, m in s["per_defect"].items():
        assert m["recall"]["pct"] == 100.0, code
        assert m["precision"]["pct"] == 100.0, code
    assert s["clean_files"]["any_defect_flag"] == {"k": 0, "n": 2, "pct": 0.0}
    assert s["clean_files"]["d2v_trap_false_d2"] == {"k": 0, "n": 1, "pct": 0.0}
    assert s["return_precision"]["strict"]["pct"] == 100.0
    assert sum(sum(row.values()) for row in s["confusion"].values()) == 15
    assert all(s["confusion"][e][e] for e in ("READY", "RETURN", "ESCALATE"))
    assert s["latency"] is None  # batch runs never report latency


def test_ratio_handles_an_empty_denominator():
    assert metrics.ratio(0, 0) == {"k": 0, "n": 0, "pct": None}
    assert metrics.fmt(metrics.ratio(0, 0)) == "n/a (0 files)"
    assert metrics.fmt(metrics.ratio(1, 3)) == "1/3 = 33.3%"


def false_return(r):
    """A clean file returned with a spurious D5 flag."""
    r = r.model_copy(deep=True)
    r.decision.route = Route.RETURN
    r.decision.flags.append(Flag(code="D5", rule_id="R2", severity=Severity.RETURN, message="x",
                                 evidence=[Evidence(source_doc="bureau.json", field="loans", value="x")]))
    return r


def test_false_return_on_a_clean_file_counts_everywhere_it_should(perfect):
    results = [false_return(r) if r.file_id == "SYN-F013" else r for r in perfect]
    s = metrics.summarise(results)
    assert s["route_accuracy"]["k"] == 14
    assert s["confusion"]["READY"]["RETURN"] == 1
    assert s["per_defect"]["D5"]["precision"] == {"k": 1, "n": 2, "pct": 50.0}
    assert s["per_defect"]["D5"]["recall"]["pct"] == 100.0
    assert s["clean_files"]["any_defect_flag"]["k"] == 1
    assert s["clean_files"]["not_routed_ready"]["k"] == 1
    returned = s["return_precision"]
    assert returned["strict"]["k"] == returned["strict"]["n"] - 1
    assert returned["lenient"]["k"] == returned["lenient"]["n"] - 1


def test_missed_defect_lowers_recall_not_precision(perfect):
    results = [ef.with_flags(r, lambda f: f.code != "D9") if r.file_id == "SYN-F004" else r for r in perfect]
    d9 = metrics.summarise(results)["per_defect"]["D9"]
    assert d9["recall"] == {"k": 0, "n": 1, "pct": 0.0}
    assert d9["precision"]["n"] == 0


def test_low_confidence_escalations_are_counted_separately_from_defects():
    def blur(outputs):
        from agent.schemas import DocType
        outputs[DocType.IDENTITY].id_number.confidence = 0.3

    r = ef.result("SYN-F013", edit=blur)
    assert r.decision.route is Route.ESCALATE
    assert metrics.low_conf_only_escalation(r)
    assert metrics.raised_codes(r) == set()  # LOW_CONF is not a defect hit
    assert not metrics.low_conf_only_escalation(ef.result("SYN-F012"))  # escalated for D10


def test_dev_files_are_reported_with_and_without(perfect):
    h = metrics.headline(perfect)
    assert h["dev_files_in_run"] == ["SYN-F003", "SYN-F012", "SYN-F013"]
    assert h["all"]["files"] == 15
    assert h["excl_dev"]["files"] == 12
    rows = {row["file_id"]: row for row in metrics.per_file(perfect)}
    assert rows["SYN-F012"]["dev"] and not rows["SYN-F004"]["dev"]


def test_batch_cost_is_discounted_and_live_equivalent_is_not():
    batch, live = ef.result("SYN-F013", batch=True), ef.result("SYN-F013", batch=False, latency_s=12.5)
    assert batch.cost_usd * 2 == live.cost_usd
    cb, cl = metrics.cost([batch]), metrics.cost([live])
    assert cb["batch"] and not cl["batch"]
    assert cb["inr_per_file"]["mean"] * 2 == pytest.approx(cl["inr_per_file"]["mean"], abs=1e-3)
    assert cb["live_equivalent_inr_per_file_mean"] == pytest.approx(cl["inr_per_file"]["mean"], abs=1e-3)
    assert Decimal(str(cb["usd_total"])) == round(batch.cost_usd, 4)


def test_latency_uses_live_runs_only():
    live = [ef.result(f, batch=False, latency_s=s) for f, s in (("SYN-F013", 10.0), ("SYN-F004", 20.0),
                                                                 ("SYN-F012", 30.0), ("SYN-F027", 40.0))]
    lat = metrics.latency(live + [ef.result("SYN-F092")])
    assert lat == {"n": 4, "median_s": 25.0, "p90_s": 37.0, "max_s": 40.0}
    assert metrics.percentile([5.0], 90) == 5.0 and metrics.percentile([], 90) is None


def test_cli_prints_tables_with_and_without_dev_files(perfect, tmp_path, capsys):
    run_dir = ef.write(perfect, tmp_path / "run")
    assert metrics.main([str(run_dir)]) == 0
    out = capsys.readouterr().out
    assert "All files (15 files)" in out and "Excluding dev files" in out and "| D11 |" in out
    assert metrics.main([str(tmp_path / "empty")]) == 1


def break_passbook(outputs):
    """One deposit misread, so the running balance no longer reconciles."""
    row = next(r for r in outputs[DocType.PASSBOOK].transactions if r.deposit)
    row.deposit += 1_000


def soften_id(outputs):
    outputs[DocType.IDENTITY].id_number.confidence = 0.40


def test_low_conf_breakdown_names_the_trigger_its_source_and_whether_it_was_wrong():
    results = [ef.result("SYN-F004", edit=break_passbook), ef.result("SYN-F013", edit=soften_id),
               ef.result("SYN-F063")]
    b = metrics.low_conf_breakdown(results)
    assert b["files"] == 2
    rows = {x["file_id"]: x for x in b["rows"]}
    assert rows["SYN-F004"]["trigger"] == "passbook.monthly_inflows"
    assert rows["SYN-F004"]["source"] == "balance reconciliation" and rows["SYN-F004"]["confidence"] == 0.0
    assert rows["SYN-F004"]["value_wrong"] is True  # the misread deposit changed a monthly total
    assert rows["SYN-F013"] | {"trigger": "identity.id_number", "source": "model confidence", "confidence": 0.4,
                               "value_wrong": False} == rows["SYN-F013"]
    assert b["by_trigger"] == {"identity.id_number": 1, "passbook.monthly_inflows": 1}
    # F004 needed RETURN: the passbook escalation outranks its real breach, as in the Haiku run.
    assert b["by_expected_route"] == {"READY": 1, "RETURN": 1}
    assert b["value_wrong"] == {"k": 1, "n": 2, "pct": 50.0}
    s = metrics.summarise(results)
    assert s["escalation_low_conf_only"]["k"] == 2
    text = metrics.render(s, "t")
    assert "Low-confidence-only escalations: 2 files" in text and "balance reconciliation 1" in text
    assert "| SYN-F004 | " in metrics.render_low_conf(b, rows=True)


def test_low_conf_breakdown_ignores_files_with_a_real_escalate_defect():
    # SYN-F012 is a labelled D10 file: its escalation is not low-confidence-only.
    r = ef.result("SYN-F012", edit=soften_id)
    assert metrics.low_conf_breakdown([r])["files"] == 0


def test_passbook_reading_counts_each_passbook_once_by_difficulty():
    results = [ef.result("SYN-F004", edit=break_passbook), ef.result("SYN-F013"), ef.result("SYN-F040")]
    pb = metrics.passbook_reading(results, threshold=0.75)
    total = pb["total"]
    assert total["passbooks"] == 3  # SYN-F040 is missing its income assessment, not its passbook
    assert total["right"] == 2
    assert total["wrong, failed reconciliation"] == total["failed_reconciliation"] == 1
    assert total["wrong, passed unflagged"] == 0 and total["date_shift_explains"] == 0
    assert sum(d["passbooks"] for d in pb["by_difficulty"].values()) == 3
    text = metrics.render_passbooks({"h": pb, "s": pb})
    assert "| total | h | 3 | 2 | 0 | 1 | 0 | 0 | 0 |" in text


def test_dates_one_row_off_are_recognised():
    truth_rows = [{"date": "2026-04-30", "deposit": 100}, {"date": "2026-05-02", "deposit": 50},
                  {"date": "2026-05-20", "deposit": 70}, {"date": "2026-06-01", "deposit": None}]
    read = [dict(r, date=d) for r, d in zip(truth_rows, [None, "2026-04-30", "2026-05-02", "2026-05-20"])]
    assert metrics._inflows_with_dates_shifted(truth_rows, 0) == [100, 120]
    assert metrics._inflows_with_dates_shifted(read, 0) == [50, 70]  # amounts land a row late
    assert metrics._inflows_with_dates_shifted(read, 1) == [100, 120]
    assert metrics._inflows_with_dates_shifted(read, -1) == [70]
