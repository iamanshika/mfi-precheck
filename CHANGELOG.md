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
- `python -m agent.run --from-logs [<file_id> ...]` builds the comparison
  table from the run logs in `runs/` without calling the API.
