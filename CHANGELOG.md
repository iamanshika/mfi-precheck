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
- `agent.client.build_batch_params` / `parse_batch_message` and
  `agent.orchestrator.assemble`: batch requests are the same requests as live ones
  (checked in a test), and go through the same decision and cost code. `RunResult`
  gains `batch` and `batch_id`.
- `python -m agent.run --from-logs [<file_id> ...]` builds the comparison
  table from the run logs in `runs/` without calling the API.
