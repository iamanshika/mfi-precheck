"""eval.run_eval, eval.estimate and eval.report with fake clients: no network, no spend."""

import asyncio
import json
from decimal import Decimal
from types import SimpleNamespace

import anthropic
import httpx2
import pytest

from agent.client import (
    build_batch_params,
    extract_document,
    load_prompt,
    parse_batch_message,
)
from agent.preprocess import DEFAULT_PREPROCESS
from agent.schemas import DocType, Route
from eval import estimate as est
from eval import report, run_eval
from eval.run_eval import RunDir, custom_id
from tests import eval_fixtures as ef
from tests import oracle

MODEL = "claude-haiku-5-5"


def message(text: str, stop_reason: str = "end_turn", msg_id: str = "msg_1") -> dict:
    return {"id": msg_id, "type": "message", "role": "assistant", "model": MODEL,
            "content": [{"type": "text", "text": text}], "stop_reason": stop_reason, "stop_sequence": None,
            "usage": {"input_tokens": 5_000, "output_tokens": 1_000}}


def page_json(file_id: str, doc: DocType) -> str:
    return oracle.outputs(oracle.label(file_id))[doc].model_dump_json()


# --- the batch request is the live request -------------------------------------------

@pytest.mark.parametrize("pre", [None, "deskew_v1"])
def test_batch_params_are_exactly_what_the_live_call_sends(pre):
    sent = []

    def handler(request: httpx2.Request) -> httpx2.Response:
        sent.append(json.loads(request.content))
        return httpx2.Response(200, json=message(page_json("SYN-F013", DocType.PASSBOOK)))

    client = anthropic.AsyncAnthropic(api_key="test", max_retries=0, http_client=anthropic.DefaultAsyncHttpxClient(
        transport=httpx2.MockTransport(handler)))
    prompt = load_prompt()
    path = oracle.FILES_DIR / "SYN-F013" / "passbook.png"
    call = asyncio.run(extract_document(client, MODEL, DocType.PASSBOOK, path, prompt, "medium", pre))
    assert call.error is None and call.output is not None
    assert (call.deskew_deg is None) == (pre is None)
    batch = json.loads(json.dumps(build_batch_params(MODEL, DocType.PASSBOOK, path, prompt, "medium", pre)))
    assert sent[0] == batch


def test_parse_batch_message_holds_batch_output_to_the_live_rules():
    from anthropic.types import Message
    ok = parse_batch_message(DocType.IDENTITY, Message.model_validate(message(page_json("SYN-F013", DocType.IDENTITY))))
    assert ok.error is None and ok.output.name.value and ok.usage.input_tokens == 5_000 and ok.latency_s == 0
    refused = parse_batch_message(DocType.IDENTITY, Message.model_validate(message("", "refusal")))
    assert refused.output is None and "refusal" in refused.error
    garbled = parse_batch_message(DocType.IDENTITY, Message.model_validate(message('{"name": 1}')))
    assert garbled.output is None and "invalid structured output" in garbled.error


# --- batch runs: create, poll, collect, retry, resume --------------------------------

class FakeBatches:
    """In-memory Message Batches. `store` outlives one client, as the API does."""

    def __init__(self, store: dict, *, fail: dict[str, int] | None = None, interrupt: bool = False):
        self.store, self.fail, self.interrupt = store, fail or {}, interrupt
        self.created = []

    def create(self, requests):
        bid = f"msgbatch_{len(self.store) + 1}"
        self.store[bid] = {"requests": requests, "polls": 0}
        self.created.append(bid)
        return SimpleNamespace(id=bid)

    def retrieve(self, bid):
        if self.interrupt:
            raise KeyboardInterrupt
        b = self.store[bid]
        b["polls"] += 1
        counts = SimpleNamespace(processing=0, succeeded=0, errored=0)
        return SimpleNamespace(processing_status="ended" if b["polls"] > 1 else "in_progress", request_counts=counts)

    def results(self, bid):
        from anthropic.types import Message
        for req in self.store[bid]["requests"]:
            cid = req["custom_id"]
            assert req["params"]["output_config"]["effort"] == "medium"
            if self.fail.get(cid, 0) > 0:
                self.fail[cid] -= 1
                yield SimpleNamespace(custom_id=cid, result=SimpleNamespace(
                    type="errored", error=SimpleNamespace(error=SimpleNamespace(message="overloaded"))))
                continue
            file_id, doc = run_eval.split_custom_id(cid)
            msg = Message.model_validate(message(page_json(file_id, doc), msg_id=f"msg_{cid}"))
            yield SimpleNamespace(custom_id=cid, result=SimpleNamespace(type="succeeded", message=msg))


def client(batches):
    return SimpleNamespace(messages=SimpleNamespace(batches=batches))


def start(tmp_path, file_ids):
    run = RunDir(tmp_path / "run")
    state = run.init(model=MODEL, mode="batch", effort="medium", prompt_version="v", profile=None, file_ids=file_ids)
    return run, state


def batch(run, state, fake, file_ids):
    return run_eval.run_batch(client(fake), run, state, model=MODEL, prompt=load_prompt(), file_ids=file_ids,
                              runs_dir=None, poll_s=0)


def test_batch_run_retries_errored_requests_and_assembles_each_file(tmp_path):
    files = ["SYN-F013", "SYN-F004"]
    run, state = start(tmp_path, files)
    flaky = custom_id("SYN-F004", DocType.APPLICATION_FORM)
    fake = FakeBatches({}, fail={flaky: 1})
    results = batch(run, state, fake, files)

    assert len(fake.created) == 2  # first round, then one retry for the errored request
    assert [r["custom_id"] for r in fake.store[fake.created[1]]["requests"]] == [flaky]
    by_id = {r.file_id: r for r in results}
    assert by_id["SYN-F013"].decision.route is Route.READY
    assert by_id["SYN-F004"].decision.route is Route.RETURN  # D9, as labelled
    assert all(r.batch and r.batch_id == "msgbatch_1" and r.latency_s == 0 for r in results)
    assert by_id["SYN-F013"].cost_usd == ef.result("SYN-F013").cost_usd  # same tokens, batch discount
    assert run.done("SYN-F013") and run.done("SYN-F004")
    saved = json.loads(run.state_path.read_text())
    assert saved["errors"] == {} and all(b["collected"] for b in saved["batches"])


def test_a_request_that_keeps_failing_becomes_an_extraction_error(tmp_path):
    run, state = start(tmp_path, ["SYN-F013"])
    stuck = custom_id("SYN-F013", DocType.IDENTITY)
    fake = FakeBatches({}, fail={stuck: 99})
    (r,) = batch(run, state, fake, ["SYN-F013"])
    assert len(fake.created) == run_eval.MAX_ROUNDS
    ident = next(d for d in r.documents if d.doc_type is DocType.IDENTITY)
    assert ident.error == "errored: overloaded"
    assert r.decision.route is Route.ESCALATE  # unread required fields, as in production


def test_an_interrupted_run_resumes_without_resubmitting(tmp_path):
    files = ["SYN-F013"]
    run, state = start(tmp_path, files)
    store = {}
    with pytest.raises(KeyboardInterrupt):
        batch(run, state, FakeBatches(store, interrupt=True), files)
    assert len(store) == 1 and not run.done("SYN-F013")

    run, state = start(tmp_path, files)  # a fresh process: state comes back from disk
    fake = FakeBatches(store)
    (r,) = batch(run, state, fake, files)
    assert fake.created == [] and r.decision.route is Route.READY

    assert batch(run, state, FakeBatches(store), files) == []  # done files are skipped


def test_run_dir_refuses_to_mix_settings(tmp_path):
    run, _ = start(tmp_path, ["SYN-F013"])
    with pytest.raises(SystemExit, match="different settings"):
        run.init(model="claude-sonnet-5-5", mode="batch", effort="medium", prompt_version="v", profile=None,
                 file_ids=["SYN-F013"])


def test_chunks_respect_the_batch_size_limit(monkeypatch):
    prompt = load_prompt()
    requests = [{"custom_id": custom_id("SYN-F013", d),
                 "params": build_batch_params(MODEL, d, oracle.FILES_DIR / "SYN-F013" / f"{d.value}.png", prompt,
                                              "medium", "deskew_v1")} for d in DocType]
    one = max(run_eval._request_size(r["params"]) for r in requests)
    monkeypatch.setattr(run_eval, "MAX_BATCH_BYTES", 2 * one)
    chunks = list(run_eval._chunks(requests))
    assert sum(len(c) for c in chunks) == 5 and all(1 <= len(c) <= 2 for c in chunks)
    monkeypatch.setattr(run_eval, "MAX_BATCH_BYTES", 10**12)
    assert len(list(run_eval._chunks(requests))) == 1


def test_a_docs_limited_batch_reads_only_those_documents_and_records_deskew(tmp_path):
    files = ["SYN-F013", "SYN-F040"]
    run, state = start(tmp_path, files)
    fake = FakeBatches({})
    results = run_eval.run_batch(client(fake), run, state, model=MODEL, prompt=load_prompt(), file_ids=files,
                                 runs_dir=None, poll_s=0, docs=[DocType.PASSBOOK])
    sent = [r["custom_id"] for b in fake.store.values() for r in b["requests"]]
    assert sorted(sent) == [custom_id(f, DocType.PASSBOOK) for f in files]
    for r in results:
        assert list(r.extraction.documents) == [DocType.PASSBOOK] and r.preprocess == DEFAULT_PREPROCESS
        assert r.documents[0].deskew_deg is not None
    assert set(state["deskew_deg"]) == set(sent)


def test_live_run_retries_a_file_then_saves_it(tmp_path, monkeypatch):
    attempts = []

    async def flaky_run_file(file_id, model, **kwargs):
        attempts.append(file_id)
        if len(attempts) == 1:
            raise RuntimeError("network blip")
        return ef.result(file_id, batch=False, latency_s=11.0)

    monkeypatch.setattr(run_eval, "run_file_async", flaky_run_file)
    run = RunDir(tmp_path / "live")
    results = asyncio.run(run_eval.run_live(run, model=MODEL, prompt=load_prompt(), file_ids=["SYN-F013"],
                                            concurrency=1, client=object()))
    assert attempts == ["SYN-F013", "SYN-F013"] and results[0].latency_s == 11.0 and run.done("SYN-F013")


# --- estimates and the spend gate -------------------------------------------------------

def profile(model=MODEL):
    p = est.TokenProfile(model=model, files=1)
    for d in DocType:
        p.inputs[d] += [5_000]
        p.outputs[d] += [500, 1_000, 1_500]  # mean 1,000
    return p


def test_estimate_prices_each_present_document_with_the_target_models_prices():
    live = est.estimate(MODEL, ["SYN-F013", "SYN-F040"], batch=False, profile=profile())
    assert live.requests == 9  # F040 has no income assessment (D1)
    per_doc_low = Decimal(5_000) * Decimal("0.10") / 10**6 + Decimal(1_000) * Decimal("0.50") / 10**6
    assert live.low_usd == 9 * per_doc_low
    assert live.high_usd > live.low_usd
    batched = est.estimate(MODEL, ["SYN-F013", "SYN-F040"], batch=True, profile=profile())
    assert batched.low_usd * 2 == live.low_usd
    assert "ASSUMPTION" not in live.basis
    sonnet = est.estimate("claude-sonnet-5-5", ["SYN-F013"], batch=False, profile=profile())
    assert "ASSUMPTION: no claude-sonnet-5-5 logs" in sonnet.basis and sonnet.low_usd == 20 * live.low_usd * 5 / 9
    assert "₹" in live.line() and "live" in live.line()


def test_ad_hoc_spend_in_the_ledger_counts_towards_the_budget(tmp_path):
    r = ef.result("SYN-F013")
    ef.write([r], tmp_path / "run")
    assert est.spent_so_far(tmp_path) == r.cost_usd
    est.record_spend("test", Decimal("0.0125"), 3, results_dir=tmp_path)
    est.record_spend("test", Decimal("0.0075"), 2, results_dir=tmp_path)
    assert est.ledger_spend(tmp_path) == Decimal("0.02")
    assert est.spent_so_far(tmp_path) == r.cost_usd + Decimal("0.02")


def test_token_profile_reads_logged_results_once_per_run(tmp_path):
    r = ef.result("SYN-F013")
    ef.write([r], tmp_path / "a")
    ef.write([r], tmp_path / "b")  # same run_id in two places
    (tmp_path / "a" / "state.json").write_text("{}")
    p = est.token_profile(MODEL, [tmp_path])
    assert p.files == 1 and p.inputs[DocType.IDENTITY] == [5_000]
    assert est.token_profile("claude-sonnet-5-5", [tmp_path]).files == 0
    assert est.spent_so_far(tmp_path) == 2 * r.cost_usd


@pytest.fixture
def no_api(monkeypatch, tmp_path):
    monkeypatch.setattr(run_eval, "RESULTS_DIR", tmp_path)
    monkeypatch.setattr(run_eval, "token_profile", lambda model: profile(model) if model == MODEL else
                        est.TokenProfile(model=model))
    monkeypatch.setattr(run_eval, "spent_so_far", lambda: Decimal("0.50"))

    def boom(*a, **k):
        raise AssertionError("no client may be created")
    monkeypatch.setattr(anthropic, "Anthropic", boom)
    monkeypatch.setattr(anthropic, "AsyncAnthropic", boom)


ARGS = ["--model", MODEL, "--mode", "batch", "--files", "SYN-F013"]


def test_estimate_flag_prints_and_spends_nothing(no_api, capsys):
    assert run_eval.main([*ARGS, "--estimate"]) == 0
    out = capsys.readouterr().out
    assert "Estimate: claude-haiku-5-5, 1 files / 5 requests, batch" in out and "spend so far $0.50" in out


def test_estimate_for_some_documents_prices_only_those(no_api, capsys):
    assert run_eval.main([*ARGS, "--docs", "passbook", "--estimate"]) == 0
    out = capsys.readouterr().out
    assert "1 files / 1 requests" in out and "documents passbook only" in out
    assert f"preprocess {DEFAULT_PREPROCESS}" in out


def test_docs_is_refused_for_live_runs(no_api):
    with pytest.raises(SystemExit):
        run_eval.main(["--model", MODEL, "--mode", "live", "--files", "SYN-F013", "--docs", "passbook", "--estimate"])


def test_spend_needs_a_typed_yes(no_api, monkeypatch, capsys):
    monkeypatch.setattr("builtins.input", lambda _: "y")
    assert run_eval.main(ARGS) == 1
    assert "nothing spent" in capsys.readouterr().out


def test_spend_is_refused_over_the_run_cap_or_the_budget(no_api, capsys):
    assert run_eval.main([*ARGS, "--yes", "--max-usd", "0.0001"]) == 2
    assert run_eval.main([*ARGS, "--yes", "--budget-usd", "0.50"]) == 2
    err = capsys.readouterr().err
    assert "--max-usd" in err and "--budget-usd" in err


def test_a_model_with_no_logs_borrows_haikus_token_counts(no_api, capsys):
    assert run_eval.main(["--model", "claude-sonnet-5-5", "--mode", "live", "--files", "SYN-F013", "--estimate"]) == 0
    assert "ASSUMPTION" in capsys.readouterr().out


# --- report ---------------------------------------------------------------------------

def test_report_builds_json_and_markdown_and_snapshots_never_overwrite(tmp_path, monkeypatch):
    ids = ["SYN-F013", "SYN-F012", "SYN-F004", "SYN-F112"]
    hb = ef.write([ef.result(f) for f in ids], tmp_path / "hb")
    hl = ef.write([ef.result(f, batch=False, latency_s=10.0 + i) for i, f in enumerate(ids)], tmp_path / "hl")
    sb = ef.write([ef.result(f, model="claude-sonnet-5-5") for f in ids[:3]], tmp_path / "sb")
    sl = ef.write([ef.result(f, model="claude-sonnet-5-5", batch=False, latency_s=20.0) for f in ids[:2]],
                  tmp_path / "sl")
    monkeypatch.setattr(report, "EVAL_DIR", tmp_path)
    monkeypatch.setattr(report, "REPORT_JSON", tmp_path / "report.json")
    monkeypatch.setattr(report, "REPORT_MD", tmp_path / "report.md")

    assert report.main(["--haiku-batch", str(hb), "--haiku-live", str(hl), "--sonnet-batch", str(sb),
                        "--sonnet-live", str(sl)]) == 0
    rep = json.loads((tmp_path / "report.json").read_text())
    assert rep["haiku"]["headline"]["all"]["route_accuracy"]["pct"] == 100.0
    assert rep["haiku"]["headline"]["excl_dev"]["files"] == 2
    assert rep["haiku"]["latency"]["n"] == 4
    assert rep["comparison"]["files"] == sorted(ids[:3]) and not rep["comparison"]["is_subset40"]
    assert rep["comparison"]["sonnet_latency"]["note"] == "indicative only (n=2)"
    assert "scores" not in rep["calibration"] and rep["failures"]["haiku"]["wrong_routes"] == 0
    assert rep["calibration"]["decision"]["kept"] == 0.75
    lf = rep["comparison"]["live_files"]
    assert lf["files"] == sorted(ids[:2]) and lf["haiku_latency"]["n"] == 2
    assert [row["haiku_latency_s"] for row in lf["per_file"]] == [11.0, 10.0]  # F012, F013 from the Haiku live run
    assert lf["haiku"]["escalation_low_conf_only"]["n"] == lf["sonnet"]["escalation_low_conf_only"]["n"] == 2
    md = (tmp_path / "report.md").read_text()
    for section in ("## Haiku: headline", "excluding dev files", "## Haiku vs Sonnet on the same 3 files",
                    "## Haiku vs Sonnet on the 2 live files: indicative only (n=2)",
                    "| Low-confidence-only escalations | 0/3 = 0.0% | 0/3 = 0.0% |", "| SYN-F012 | ESCALATE | ",
                    "### Threshold decision", "## Confidence calibration", "## Failure analysis: haiku",
                    "| SYN-F012 † |"):
        assert section in md

    assert report.main(["--snapshot", "v1"]) == 0
    assert (tmp_path / "report_v1.json").read_text() == (tmp_path / "report.json").read_text()
    with pytest.raises(SystemExit, match="never overwritten"):
        report.main(["--snapshot", "v1"])
    (tmp_path / "report.json").unlink()
    with pytest.raises(SystemExit, match="build the report first"):
        report.snapshot("v2")


def _report_paths(tmp_path, monkeypatch):
    monkeypatch.setattr(report, "EVAL_DIR", tmp_path)
    monkeypatch.setattr(report, "REPORT_JSON", tmp_path / "report.json")
    monkeypatch.setattr(report, "REPORT_MD", tmp_path / "report.md")


def test_report_with_a_previous_version_adds_v1_vs_v2_and_the_offline_sections(tmp_path, monkeypatch):
    from tests.test_eval_metrics import break_passbook
    ids = ["SYN-F013", "SYN-F004", "SYN-F063"]
    v1 = ef.write([ef.result("SYN-F004", edit=break_passbook), ef.result("SYN-F013"), ef.result("SYN-F063")],
                  tmp_path / "v1")
    v2 = ef.write([ef.result(f) for f in ids], tmp_path / "v2")
    _report_paths(tmp_path, monkeypatch)
    assert report.main(["--version", "v2", "--haiku-batch", str(v2), "--v1-batch", str(v1)]) == 0
    rep = json.loads((tmp_path / "report.json").read_text())
    rows = rep["v1_vs_v2"]["all"]["rows"]
    assert rows["Route accuracy"]["v2"]["k"] >= rows["Route accuracy"]["v1"]["k"]
    assert rep["v1_vs_v2"]["fields"]["by_doc"]["passbook"]["wrong_to_right"] == 1
    assert "passbook_arms" in rep["offline"]  # copied from eval/whatif/options.json
    md = (tmp_path / "report.md").read_text()
    for section in ("## v1 → v2: Haiku, 3 files", "### Passbook monthly inflows, v1 vs v2",
                    "## Why deskewed passbook requests cost less", "## Passbook ablation",
                    "Deskew fixes the drift; high resolution alone does not", "## Options evaluated, not shipped",
                    "**High-res + deskew.**", "(d) Realign rows", "(c) Sonnet for the passbook only (reserve)",
                    "## Limitations", "pure in-plane rotation"):
        assert section in md


def test_report_with_v1_v2_and_a_later_headline_shows_both_steps(tmp_path, monkeypatch):
    from tests.test_eval_metrics import break_passbook, soften_id
    v1 = ef.write([ef.result("SYN-F004", edit=break_passbook), ef.result("SYN-F013")], tmp_path / "v1")
    v2 = ef.write([ef.result("SYN-F004"), ef.result("SYN-F013", edit=soften_id)], tmp_path / "v2")
    v21 = ef.write([ef.result("SYN-F004"), ef.result("SYN-F013")], tmp_path / "v21")
    _report_paths(tmp_path, monkeypatch)
    assert report.main(["--version", "v2.1", "--haiku-batch", str(v21), "--v1-batch", str(v1),
                        "--v2-batch", str(v2)]) == 0
    rep = json.loads((tmp_path / "report.json").read_text())
    assert rep["v1_vs_v2"]["fields"]["by_doc"]["passbook"]["wrong_to_right"] == 1  # v1 → v2, not v1 → v2.1
    assert rep["v2_vs_head"]["all"]["rows"]["Route accuracy"]["v2"]["k"] == 2
    md = (tmp_path / "report.md").read_text()
    assert "## v2 → v2.1: deskew the passbook only" in md and "| Metric | v2 (all) | v2.1 (all) |" in md
    assert "## v1 → v2: Haiku, 2 files" in md and "informed by eval results" in md


def test_report_refuses_a_run_that_read_only_some_documents(tmp_path, monkeypatch):
    run = ef.write([ef.result("SYN-F013")], tmp_path / "pb")
    (run / "state.json").write_text(json.dumps({"docs": ["passbook"]}))
    _report_paths(tmp_path, monkeypatch)
    with pytest.raises(SystemExit, match="not file-level metrics"):
        report.main(["--haiku-batch", str(run)])
