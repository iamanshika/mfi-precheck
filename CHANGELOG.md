# Changelog

## Unreleased

### Changed
- **D10: the loan amount is compared with the lender's system record at any
  confidence** (`agent/crosscheck.py`, `check_alterations`). Before this change, fields listed in
  `SYSTEM_COPIES` were compared only when the extraction was at or above the
  confidence threshold. A low-confidence read that differed from the system
  record raised only the generic low-confidence flag (`CONF`), so the
  evidence never showed the mismatch. A difference now raises D10 (`X-LOAN-AMT`) whatever
  the confidence. The model's confidence goes into the evidence, and the
  message says when the read was low-confidence. Other cross-checks still skip
  low-confidence fields.

  *Found during Stage 3 on 5 development files* (SYN-F003, SYN-F011, SYN-F012,
  SYN-F013, SYN-F023, `claude-haiku-5-5`). On SYN-F012, a labelled D10 file,
  the form's loan amount was read as ₹63,000 at confidence 0.70 against a
  ₹60,000 system record, and only `CONF` was raised. The route was ESCALATE
  either way. Replaying the stored extractions through the new code, without
  calling the API, SYN-F012 now raises `X-LOAN-AMT`, and the other four files
  get the same routes and flags as before.

### Added
- **Stage 4 eval harness** (`eval/`), run against saved results without the API except in `run_eval`:
  - `run_eval`: Message Batches runs for metrics (batch discount applied) and live runs
    for latency. Resumable: a submitted batch is polled again, never resubmitted, and
    requests that error or expire are retried in follow-up batches. Every run prints a
    ₹/USD estimate and needs a typed "yes"; it is refused above `--max-usd` or above the
    `--budget-usd` total (default $10).
  - `subsets`: fixed-seed file sets (`latency12`, `sonnet_latency4`, `subset40`).
  - `metrics`, `calibration` (writes the threshold only with `--write`), `failures`
    (one cause per wrong decision, plus a language × difficulty table), and `report`
    (`--snapshot v1` never overwrites).
- **Stage 4 Haiku runs** (`eval/results/claude-haiku-5-5_batch_all`, `_live_latency12`) and the
  Sonnet 4-file live run (`claude-sonnet-5-5_live_sonnet_latency4`), with an interim `eval/report.{json,md}`.
  The confidence threshold stays at 0.75 after review. The cumulative ≥ 98% rule picked 0.5,
  and `report.md` ("Threshold decision") records why that pick was not adopted.
  - `metrics.low_conf_breakdown`: for each low-confidence-only escalation, the triggering
    field, whether the low confidence came from the passbook balance reconciliation or from
    the model, and whether the value was really wrong.
  - `report.py` puts Haiku and Sonnet side by side on the live files: escalation rate,
    low-confidence escalations and latency.
- **Sonnet batch on subset40** (`eval/results/claude-sonnet-5-5_batch_subset40`, $1.63). The
  report's 40-file comparison now includes `metrics.passbook_reading`, which breaks down each
  model's passbook monthly inflows by difficulty: read right, failed reconciliation, wrong but
  low confidence, wrong and unflagged. It also counts wrong series that come out right when the
  dates are moved one row against the amounts.
- **v2 preprocessing: deskew** (`agent/preprocess.py`, `deskew_v1`). Pages are levelled before
  extraction using a projection-profile skew estimate, which sees only the image. This is the agent's
  default from v2 on (`RunResult.preprocess`, `DocRun.deskew_deg`; v1 results load with `None`).
  `run_eval` adds `--preprocess`, `--docs` (batch only) and `--data-dir`. Batches are built lazily and
  sized as sent. With `--data-dir`, the estimate counts input tokens with `count_tokens`.
- **Resolution test.** `generator.build --hires DIR [--hires-docs ...]` renders the same files at 2,576 px,
  Haiku 5.5's high-resolution tier (checked with count_tokens: 4,791 tokens at 2,576 px vs 2,308 at 1,568).
  Each page gets the same random degradation as its default scan (`degrade(base_size=...)`, with
  pixel distances scaled; the default output is unchanged). `generator.hires_check` confirms that
  labels, `bureau.json` and `file.json` are byte-identical and that the skew matches.
- **Passbook-only arms on `medium_hard`** (79 passbooks, Haiku batch, $0.30): deskew only, high-res only,
  and high-res + deskew. `eval/whatif/splice.py` compares them with v1 and records the comparison
  in `eval/whatif/options.json`.
- `agent.client.build_batch_params` / `parse_batch_message` and
  `agent.orchestrator.assemble`: batch requests are the same requests as live ones
  (checked in a test), and go through the same decision and cost code. `RunResult`
  gains `batch` and `batch_id`.
- `python -m agent.run --from-logs [<file_id> ...]` builds the comparison
  table from the run logs in `runs/` without calling the API.
