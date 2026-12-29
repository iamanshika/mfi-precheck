# Changelog

## Unreleased

### Demo and human baseline
- **Origin:** the page and README say a similar system is in use at the author's company. The memo and README say
  that this version is untested on real files.
- **Human baseline** (`eval/human_baseline.csv`): 10 files checked by hand, 7 routed correctly, 7 of 9 defects caught,
  median 241.5 s. The page compares it with the agent on the same 10 files. Three file IDs were typed without the
  "F" and corrected; the answers are as recorded.
- **Demo redesign:** tabs instead of one long page, and a filterable gallery of 20 loan applications (was 13). The
  7 new files are replay-only (`"live": false` in `web/samples.json`), so the live function stays under Vercel's size limit.
- **Regulation sources** now cite the RBI NBFC Credit Facilities Directions, 2025 and MFIN Guardrails 2.0. The
  indebtedness cap date is corrected to 1 Jan 2025. No thresholds changed.

### Changed
- **PIN codes: look-alike letters read as digits** (`agent/crosscheck.py`, `pin_code`). Inside a 6-character,
  PIN-shaped token with at least 4 real digits, S→5, O→0, I/l→1 and B→8 before PINs are compared for D11.
  Nothing else in an address is normalised.
  *Found on eval data*: in the Haiku v2 run, SYN-F033's form PIN was read as "S91035", so no PIN was found
  and the check fell back to place names. Re-deciding v2 offline (`eval/whatif/pin_norm.py`) changes no
  route; one address now compares by PIN. Tests cover each substitution and the tokens that must not change.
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
- **Haiku v2 run** (`eval/results/claude-haiku-5-5_batch_all_v2`, deskew on all five document types, $0.30),
  compared with v1 on the same 120 files:
  - route accuracy 93 → 116, escalation 62 → 39, low-confidence-only escalations 25 → 2;
  - passbook inflows read right 205/238 → 238/238 fields;
  - 6 fields went right → wrong (application_form address ×4 and name ×1, income_assessment members ×1;
    digit and letter confusions) against 40 that went wrong → right.
  - `eval/compare.py` (v1 vs v2, field accuracy per document type and every flipped field) and
    `calibration.doc_accuracy`. `report.py --v1-batch` adds it to the report, and refuses a `--docs`-limited
    run as the headline.
- **Report v2 sections** (`eval/report.{json,md}`): v1 → v2; why deskewed passbooks cost less (the saving is
  adaptive thinking, measured by `eval/whatif/tokens.py`); the passbook ablation; options evaluated, not
  shipped (high-res + deskew, (a), (d), with (c) in reserve); limitations. `eval/whatif/options.json` is
  copied into `report.json`, so every published number has one source. `eval/whatif/deskew_check.py`
  records the angles applied, the skew left after and the time per page.
- **Re-read of the v2 regressions** (`eval/whatif/reread.py`, 36 live requests, $0.035). Each of the 6 pages
  where a field went right → wrong was read 3× as scanned and 3× deskewed: right 18/18 vs 8/18. On those
  pages the regression is a deskew effect, not run-to-run variation. The pages were selected because v2 failed
  them; across every application-form field, v1 → v2 was still 582 → 584 of 595.
- **Sonnet v2 on subset40** (`eval/results/claude-sonnet-5-5_batch_subset40_v2`, deskew, $1.57): route accuracy
  40/40 against Haiku v2's 38/40 on the same files, escalation 14 vs 16, at 15.7× Haiku's cost per file
  (₹3.73 vs ₹0.237). Both models read all 39 passbooks right.
- **Agent v2.1: deskew the passbook only** (`agent/preprocess.py`, `deskew_passbook_v1`, now the default);
  other pages are sent as scanned. Chosen from eval results: the re-read showed deskew softened handwriting
  on some forms. Haiku v2.1 on 120 files (`eval/results/claude-haiku-5-5_batch_all_v2_1`, $0.30):
  - route accuracy 116/120, the same as v2;
  - it fixes the 3 routes deskew broke (SYN-F046, F100, F111) and loses 3 that deskew had fixed (SYN-F019,
    F041, F118, wrong as scanned in v1 too);
  - so deskewing the forms helps some pages and hurts others.
  - The v2.1 requests for the 6 re-read pages are byte-identical to the as-scanned ones (checked offline),
    so no v2.1 re-read was run.
- **Option (ii), gentler re-sampling** (`deskew_gentle_v1`: rotate at 2×, LANCZOS back), re-read on the
  same 6 pages ($0.018): right 11/18, against 8/18 for plain deskew and 18/18 as scanned. Evaluated, not
  shipped.
- **Ad-hoc spend ledger** (`eval/results/adhoc_spend.jsonl`, `estimate.record_spend`/`ledger_spend`).
  `spent_so_far`, and so the budget check, now counts billed calls that leave no RunResult. The earlier
  re-read ($0.035) is backfilled. `reread.py` records its spend and refuses to go over budget.
- `eval.report --v2-batch` adds a v2 → headline section (with route flips) when the headline is a later
  version.
- **Report v2 additions:**
  - the threshold decision opens with a data-driven summary ("Kept at 0.75. On v2 only 2 files escalate for
    low confidence alone…");
  - "Wrong in both v1 and v2" explains SYN-F117 from its flags;
  - the PIN normalisation is reported apart from deskew;
  - the Sonnet comparison asks whether Sonnet still adds value once the input is fixed.
  - Fixed: the low-confidence summary was printed twice (`metrics.render_low_conf(summary=False)`).
- `agent.client.build_batch_params` / `parse_batch_message` and
  `agent.orchestrator.assemble`: batch requests are the same requests as live ones
  (checked in a test), and go through the same decision and cost code. `RunResult`
  gains `batch` and `batch_id`.
- `python -m agent.run --from-logs [<file_id> ...]` builds the comparison
  table from the run logs in `runs/` without calling the API.
