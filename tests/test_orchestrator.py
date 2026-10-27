"""The pipeline end to end with a fake Claude client: no network, no API key."""

import asyncio
import json
from types import SimpleNamespace

import anthropic
import pytest

from agent import run as cli
from agent.client import load_prompt
from agent.extract_models import (
    OUTPUT_MODELS,
    AmountField,
    DateField,
    to_document_extraction,
)
from agent.orchestrator import RunResult, load_file, run_file, run_file_async
from agent.schemas import DocType, Route
from tests import oracle

MODEL = "claude-haiku-5-5"


class Boom(anthropic.APIError):
    def __init__(self):
        Exception.__init__(self, "connection reset")


class FakeClient:
    """Answers each document with the label's true page values."""

    def __init__(self, file_id, *, fail=(), refuse=(), invalid=()):
        self.outputs = oracle.outputs(oracle.label(file_id))
        self.fail, self.refuse, self.invalid = set(fail), set(refuse), set(invalid)
        self.calls = []
        self.messages = self

    async def parse(self, **kwargs):
        doc = next(d for d, m in OUTPUT_MODELS.items() if m is kwargs["output_format"])
        self.calls.append((doc, kwargs))
        if doc in self.fail:
            raise Boom()
        if doc in self.invalid:
            raise ValueError("1 validation error")
        usage = SimpleNamespace(input_tokens=2_000, output_tokens=500,
                                cache_creation_input_tokens=0, cache_read_input_tokens=0)
        refused = doc in self.refuse
        return SimpleNamespace(parsed_output=None if refused else self.outputs[doc], usage=usage,
                               stop_reason="refusal" if refused else "end_turn", _request_id=f"req_{doc.value}")


def test_prompt_has_a_section_per_document_and_a_version():
    prompt = load_prompt()
    assert set(prompt.sections) == set(DocType)
    assert prompt.version.startswith("extract_v1+") and len(prompt.version) == len("extract_v1+") + 8
    assert "never" in prompt.system.lower() and "## " not in prompt.system


def test_prompt_field_names_match_required_fields(cfg):
    """The rules read these names; a renamed field would silently escalate everything."""
    prompt = load_prompt()
    for doc, names in cfg.required_fields.items():
        model_fields = set(OUTPUT_MODELS[doc].model_fields)
        for name in names:
            if name == "monthly_inflows":  # derived in code from passbook rows
                assert "transactions" in model_fields and "`transactions`" in prompt.sections[doc]
                continue
            assert name in model_fields, (doc, name)
            assert f"`{name}`" in prompt.sections[doc], (doc, name)


def test_converter_normalises_dates_nulls_and_confidence():
    out = oracle.outputs(oracle.label("SYN-F013"))[DocType.APPLICATION_FORM]
    out.dob = DateField(value="28/01/1973", raw_text="28/01/1973", confidence=0.99, source_hint="x")
    out.loan_amount = AmountField(value=None, raw_text="", confidence=0.6, source_hint="x")
    out.applicant_name.confidence = 1.7
    doc = to_document_extraction(DocType.APPLICATION_FORM, out)
    assert (doc.fields["dob"].value, doc.fields["dob"].confidence) == (None, 0.0)
    assert doc.fields["loan_amount"].confidence == 0.0
    assert doc.fields["applicant_name"].confidence == 1.0


def test_clean_file_end_to_end(tmp_path, cfg):
    client = FakeClient("SYN-F013")
    result = run_file("SYN-F013", MODEL, client=client, runs_dir=tmp_path)

    assert result.decision.route is Route.READY and result.decision.flags == []
    assert len(client.calls) == 5
    _, kwargs = client.calls[0]
    assert kwargs["model"] == MODEL and kwargs["output_config"] == {"effort": "medium"}
    assert kwargs["messages"][0]["content"][0]["type"] == "image"
    assert result.usage.input_tokens == 10_000 and result.cost_inr > 0
    assert {d.request_id for d in result.documents} == {f"req_{d.value}" for d in DocType}
    # monthly inflows were derived in code and went through the confidence gate
    assert result.extraction.documents[DocType.PASSBOOK].fields["monthly_inflows"].value

    logged = RunResult.model_validate_json(open(result.log_path, encoding="utf-8").read())
    assert logged.decision == result.decision and logged.prompt_version == load_prompt().version


def test_bureau_is_read_as_data_not_extracted():
    file = load_file("SYN-F013")
    raw = json.loads(open(oracle.FILES_DIR / "SYN-F013" / "bureau.json", encoding="utf-8").read())
    assert len(file.bureau.loans) == len(raw["loans"])
    assert DocType.PASSBOOK in file.document_paths


def test_tampered_loan_amount_escalates(tmp_path):
    result = asyncio.run(run_file_async("SYN-F012", MODEL, client=FakeClient("SYN-F012"), runs_dir=tmp_path))
    assert result.decision.route is Route.ESCALATE
    assert [(f.code, f.rule_id) for f in result.decision.flags] == [("D10", "X-LOAN-AMT")]


@pytest.mark.parametrize("kind", ["fail", "refuse", "invalid"])
def test_failed_extraction_escalates_never_passes(tmp_path, kind):
    client = FakeClient("SYN-F013", **{kind: [DocType.IDENTITY]})
    result = run_file("SYN-F013", MODEL, client=client, runs_dir=None)

    assert result.decision.route is Route.ESCALATE and result.log_path is None
    flagged = {(f.evidence[0].source_doc, f.evidence[0].field) for f in result.decision.flags}
    assert flagged == {(DocType.IDENTITY, n) for n in ("name", "dob", "id_number")}
    [doc] = [d for d in result.documents if d.doc_type is DocType.IDENTITY]
    assert doc.error


def test_cli_prints_decision_and_comparison(monkeypatch, capsys, tmp_path):
    async def fake_run(file_id, model, **kwargs):
        return await run_file_async(file_id, model, client=FakeClient(file_id), runs_dir=tmp_path, **kwargs)

    monkeypatch.setattr(cli, "run_file_async", fake_run)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    assert cli.main(["SYN-F013", "SYN-F012", "--compare"]) == 0
    out = capsys.readouterr().out
    assert "SYN-F012: ESCALATE" in out and "X-LOAN-AMT" in out and "proposed_loan.amount" in out
    assert "| SYN-F013 | en / easy | READY | READY ✓ | none | none |" in out

    assert cli.main(["SYN-F013", "--json"]) == 0
    assert '"route": "READY_FOR_REVIEW"' in capsys.readouterr().out


def test_cli_shows_officer_notes_and_errors(monkeypatch, capsys, tmp_path):
    async def fake_run(file_id, model, **kwargs):
        client = FakeClient(file_id, fail=[DocType.IDENTITY])
        client.outputs[DocType.APPLICATION_FORM].signature_present = oracle.flag(False)
        return await run_file_async(file_id, model, client=client, runs_dir=tmp_path, **kwargs)

    monkeypatch.setattr(cli, "run_file_async", fake_run)
    monkeypatch.setattr(cli, "load_dotenv", lambda: None)
    cli.main(["SYN-F013"])
    out = capsys.readouterr().out
    assert "HI: आवेदन पत्र पर" in out and "! identity: Boom: connection reset" in out


def test_cli_builds_comparison_from_logs_without_the_api(monkeypatch, capsys, tmp_path):
    for file_id in ("SYN-F013", "SYN-F013", "SYN-F012"):
        run_file(file_id, MODEL, client=FakeClient(file_id), runs_dir=tmp_path)
    (tmp_path / "not-a-run.json").write_text("{}", encoding="utf-8")
    (tmp_path / "samples").mkdir()

    async def no_api(*args, **kwargs):
        raise AssertionError("--from-logs must not call the API")

    monkeypatch.setattr(cli, "run_file_async", no_api)
    monkeypatch.setattr(cli, "RUNS_DIR", tmp_path)

    assert cli.main(["--from-logs"]) == 0
    captured = capsys.readouterr()
    rows = [line for line in captured.out.splitlines() if line.startswith("| SYN-")]
    assert [row.split(" | ")[0] for row in rows] == ["| SYN-F012", "| SYN-F013"]  # latest per file
    assert "| SYN-F013 | en / easy | READY | READY ✓ | none | none |" in captured.out
    assert f"{MODEL} / " in rows[0] and "skipping not-a-run.json" in captured.err

    assert cli.main(["--from-logs", "SYN-F013", "SYN-F999"]) == 0
    captured = capsys.readouterr()
    assert sum(line.startswith("| SYN-F013 ") for line in captured.out.splitlines()) == 2  # every log
    assert "no run logs for SYN-F999" in captured.err

    assert cli.main(["--from-logs", "SYN-F999"]) == 1


def test_cli_requires_file_ids_without_from_logs():
    with pytest.raises(SystemExit):
        cli.main([])
