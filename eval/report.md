# Eval report (v1)

Generated 2026-10-27T14:09:51+00:00 from saved runs; every number here is in `eval/report.json`. Prices as of 2026-10-22, ₹94.79/USD. Rule profile `rbi_mfin`, confidence threshold 0.75.

Runs: `haiku_batch` claude-haiku-5-5 120 files (batch, extract_v1+c81cdedb); `haiku_live` claude-haiku-5-5 12 files (live, extract_v1+c81cdedb); `sonnet_batch` claude-sonnet-5-5 40 files (batch, extract_v1+c81cdedb); `sonnet_live` claude-sonnet-5-5 4 files (live, extract_v1+c81cdedb)

Development files (used to tune the Stage 3 agent, marked †): SYN-F003, SYN-F011, SYN-F012, SYN-F013, SYN-F023. Headline metrics are shown with and without them.

## Haiku: headline

### claude-haiku-5-5, all files (120 files)

- Route accuracy: 93/120 = 77.5%
- Defect recall (all defects): 96/99 = 97.0%
- Clean files with any defect flag: 2/48 = 4.2%; not routed READY: 15/48 = 31.2%
- D2v traps falsely flagged D2: 0/17 = 0.0%
- Return precision: strict 25/25 = 100.0%; lenient 25/25 = 100.0%
- Escalation rate: 62/120 = 51.7% (low confidence only: 25/120 = 20.8%)
- Files with an extraction error: 0/120 = 0.0%
- ₹ per file: mean 0.265, median 0.258, p90 0.324 (batch, discount applied; live-equivalent mean ₹0.53); total ₹31.817 ($0.3357)

| Expected ↓ / Agent → | READY | RETURN | ESCALATE |
|---|---|---|---|
| READY | 33 | 0 | 15 |
| RETURN | 0 | 25 | 12 |
| ESCALATE | 0 | 0 | 35 |

| Defect | Recall | Precision |
|---|---|---|
| D1 | 9/9 = 100.0% | 9/9 = 100.0% |
| D2 | 9/9 = 100.0% | 9/12 = 75.0% |
| D3 | 9/9 = 100.0% | 9/9 = 100.0% |
| D4 | 9/9 = 100.0% | 9/9 = 100.0% |
| D5 | 9/9 = 100.0% | 9/9 = 100.0% |
| D6 | 9/9 = 100.0% | 9/9 = 100.0% |
| D7 | 9/9 = 100.0% | 9/9 = 100.0% |
| D8 | 9/9 = 100.0% | 9/9 = 100.0% |
| D9 | 9/9 = 100.0% | 9/9 = 100.0% |
| D10 | 7/9 = 77.8% | 7/7 = 100.0% |
| D11 | 8/9 = 88.9% | 8/8 = 100.0% |

Low-confidence-only escalations: 25 files (counts are files; a file can have several triggers)
- Trigger: passbook.monthly_inflows 24, income_assessment.household_monthly_income 1
- Source of the low confidence: balance reconciliation 17, model confidence 8
- Language/difficulty: en/hard 14, hi/hard 6, hi/medium 3, en/medium 2
- Expected route: READY 13, RETURN 11, ESCALATE 1
- Flagged value really wrong (vs label): 22/25 = 88.0%

### claude-haiku-5-5, excluding dev files (115 files)

- Route accuracy: 89/115 = 77.4%
- Defect recall (all defects): 93/96 = 96.9%
- Clean files with any defect flag: 2/46 = 4.3%; not routed READY: 15/46 = 32.6%
- D2v traps falsely flagged D2: 0/16 = 0.0%
- Return precision: strict 25/25 = 100.0%; lenient 25/25 = 100.0%
- Escalation rate: 59/115 = 51.3% (low confidence only: 24/115 = 20.9%)
- Files with an extraction error: 0/115 = 0.0%
- ₹ per file: mean 0.265, median 0.258, p90 0.327 (batch, discount applied; live-equivalent mean ₹0.531); total ₹30.529 ($0.3221)

| Expected ↓ / Agent → | READY | RETURN | ESCALATE |
|---|---|---|---|
| READY | 31 | 0 | 15 |
| RETURN | 0 | 25 | 11 |
| ESCALATE | 0 | 0 | 33 |

| Defect | Recall | Precision |
|---|---|---|
| D1 | 9/9 = 100.0% | 9/9 = 100.0% |
| D2 | 9/9 = 100.0% | 9/12 = 75.0% |
| D3 | 9/9 = 100.0% | 9/9 = 100.0% |
| D4 | 9/9 = 100.0% | 9/9 = 100.0% |
| D5 | 8/8 = 100.0% | 8/8 = 100.0% |
| D6 | 9/9 = 100.0% | 9/9 = 100.0% |
| D7 | 9/9 = 100.0% | 9/9 = 100.0% |
| D8 | 9/9 = 100.0% | 9/9 = 100.0% |
| D9 | 9/9 = 100.0% | 9/9 = 100.0% |
| D10 | 5/7 = 71.4% | 5/5 = 100.0% |
| D11 | 8/9 = 88.9% | 8/8 = 100.0% |

Low-confidence-only escalations: 24 files (counts are files; a file can have several triggers)
- Trigger: passbook.monthly_inflows 23, income_assessment.household_monthly_income 1
- Source of the low confidence: balance reconciliation 16, model confidence 8
- Language/difficulty: en/hard 13, hi/hard 6, hi/medium 3, en/medium 2
- Expected route: READY 13, RETURN 10, ESCALATE 1
- Flagged value really wrong (vs label): 21/24 = 87.5%

### What drives the low-confidence escalations

Low-confidence-only escalations: 25 files (counts are files; a file can have several triggers)
- Trigger: passbook.monthly_inflows 24, income_assessment.household_monthly_income 1
- Source of the low confidence: balance reconciliation 17, model confidence 8
- Language/difficulty: en/hard 14, hi/hard 6, hi/medium 3, en/medium 2
- Expected route: READY 13, RETURN 11, ESCALATE 1
- Flagged value really wrong (vs label): 22/25 = 88.0%

| File | Lang / difficulty | Expected | Trigger | Confidence | Source | Value wrong |
|---|---|---|---|---|---|---|
| SYN-F006 | hi / hard | RETURN | passbook.monthly_inflows | 0.40 | model confidence | yes |
| SYN-F014 | hi / hard | READY | passbook.monthly_inflows | 0.50 | model confidence | no |
| SYN-F015 | hi / medium | RETURN | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F019 | en / hard | READY | passbook.monthly_inflows | 0.40 | model confidence | yes |
| SYN-F023 † | en / hard | RETURN | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F026 | hi / medium | ESCALATE | income_assessment.household_monthly_income | 0.70 | model confidence | no |
| SYN-F030 | hi / hard | RETURN | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F039 | en / hard | RETURN | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F045 | en / hard | RETURN | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F047 | en / hard | READY | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F048 | en / hard | READY | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F050 | en / hard | READY | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F051 | hi / medium | RETURN | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F066 | en / hard | READY | passbook.monthly_inflows | 0.55 | model confidence | no |
| SYN-F069 | en / hard | RETURN | passbook.monthly_inflows | 0.50 | model confidence | yes |
| SYN-F073 | en / hard | RETURN | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F075 | hi / hard | READY | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F081 | en / hard | RETURN | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F085 | en / medium | READY | passbook.monthly_inflows | 0.50 | model confidence | yes |
| SYN-F088 | en / hard | READY | passbook.monthly_inflows | 0.40 | model confidence | yes |
| SYN-F095 | hi / hard | READY | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F108 | hi / hard | RETURN | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F110 | en / medium | READY | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F114 | en / hard | READY | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |
| SYN-F116 | en / hard | READY | passbook.monthly_inflows | 0.00 | balance reconciliation | yes |

**Latency** (live run, 12 files, one file at a time): median 13.7s, p90 23.3s, max 24.3s.

## Haiku vs Sonnet on the same 40 files

| Metric | claude-haiku-5-5 | claude-sonnet-5-5 |
|---|---|---|
| Route accuracy | 30/40 = 75.0% | 35/40 = 87.5% |
| Defect recall | 41/42 = 97.6% | 42/42 = 100.0% |
| Escalation rate | 24/40 = 60.0% | 19/40 = 47.5% |
| Low-confidence-only escalations | 9/40 = 22.5% | 5/40 = 12.5% |
| Low-confidence triggers (files) | passbook.monthly_inflows 9 | passbook.monthly_inflows 5 |
| Clean files not routed READY | 6/16 = 37.5% | 2/16 = 12.5% |
| Return precision (strict) | 6/6 = 100.0% | 7/7 = 100.0% |
| ₹ per file (batch, mean) | 0.267 | 3.859 |

### Passbook monthly inflows on these files

Counts are passbooks (files missing the passbook are left out). "Failed reconciliation": the running balance did not add up or a deposit could not be placed in a month, so code set confidence 0. "Dates one row off": a wrong series that comes out exactly right when the dates are moved one row against the amounts.

| Difficulty | Model | Passbooks | Read right | Right, held back | Failed reconciliation | Wrong, low model confidence | Wrong, unflagged | Dates one row off |
|---|---|---|---|---|---|---|---|---|
| easy | claude-haiku-5-5 | 13 | 13 | 0 | 0 | 0 | 0 | 0 |
| easy | claude-sonnet-5-5 | 13 | 13 | 0 | 0 | 0 | 0 | 0 |
| medium | claude-haiku-5-5 | 13 | 10 | 0 | 2 | 1 | 0 | 2 |
| medium | claude-sonnet-5-5 | 13 | 11 | 1 | 1 | 0 | 0 | 0 |
| hard | claude-haiku-5-5 | 13 | 1 | 1 | 8 | 3 | 0 | 11 |
| hard | claude-sonnet-5-5 | 13 | 9 | 1 | 3 | 0 | 0 | 3 |
| total | claude-haiku-5-5 | 39 | 24 | 1 | 10 | 4 | 0 | 13 |
| total | claude-sonnet-5-5 | 39 | 33 | 2 | 4 | 0 | 0 | 3 |

## Haiku vs Sonnet on the 4 live files: indicative only (n=4)

Haiku routes come from its batch run and its latency from the live run; Sonnet's both come from its live run.

| Metric | claude-haiku-5-5 | claude-sonnet-5-5 |
|---|---|---|
| Route accuracy | 3/4 = 75.0% | 4/4 = 100.0% |
| Escalation rate | 2/4 = 50.0% | 1/4 = 25.0% |
| Low-confidence-only escalations | 1/4 = 25.0% | 0/4 = 0.0% |
| Low-confidence triggers (files) | passbook.monthly_inflows 1 | none |
| Latency median / max | 12.0s / 15.0s | 9.0s / 13.2s |
| ₹ per file (live, mean) | 0.55 | 7.152 |

| File | Expected | Haiku | Sonnet | Haiku latency | Sonnet latency |
|---|---|---|---|---|---|
| SYN-F027 | ESCALATE | ESCALATE ✓ | ESCALATE ✓ | 10.1s | 8.7s |
| SYN-F039 | RETURN | ESCALATE ✗ (low confidence only) | RETURN ✓ | 15.0s | 9.3s |
| SYN-F043 | READY | READY ✓ | READY ✓ | 13.5s | 13.2s |
| SYN-F056 | READY | READY ✓ | READY ✓ | 10.4s | 8.6s |

## Confidence calibration

Confidence calibration: claude-haiku-5-5, 120 files, 1656 fields, overall field accuracy 97.2%

| Confidence | Fields | Correct | Accuracy |
|---|---|---|---|
| 0.0–0.5 | 30 | 0 | 0.0% |
| 0.5–0.7 | 10 | 6 | 60.0% |
| 0.7–0.8 | 13 | 12 | 92.3% |
| 0.8–0.9 | 128 | 120 | 93.8% |
| 0.9–1.0 | 1475 | 1472 | 99.8% |

| Threshold | Fields ≥ t | Accuracy ≥ t | Silent errors | READY files with a silent error | Escalation rate | Route accuracy |
|---|---|---|---|---|---|---|
| 0.5 ← recommended | 1626 | 99.0% | 16 | 4 | 48.3% | 80.8% |
| 0.55 | 1621 | 99.1% | 14 | 3 | 50.8% | 78.3% |
| 0.6 | 1620 | 99.1% | 14 | 3 | 51.7% | 77.5% |
| 0.65 | 1616 | 99.3% | 12 | 3 | 51.7% | 77.5% |
| 0.7 | 1616 | 99.3% | 12 | 3 | 51.7% | 77.5% |
| 0.75 ← current | 1612 | 99.3% | 12 | 3 | 51.7% | 77.5% |
| 0.8 | 1603 | 99.3% | 11 | 3 | 54.2% | 75.0% |
| 0.85 | 1579 | 99.5% | 8 | 0 | 59.2% | 70.0% |
| 0.9 | 1475 | 99.8% | 3 | 0 | 79.2% | 50.0% |
| 0.95 | 846 | 100.0% | 0 | 0 | 100.0% | 29.2% |

Recommended threshold (lowest with ≥ 98% accuracy at or above): 0.5
2-fold check: half 1 → 0.5, held-out accuracy 0.9902; half 2 → 0.5, held-out accuracy 0.9901

Field accuracy by language/difficulty: en/easy 100.0% (n=425), en/medium 99.0% (n=303), en/hard 93.3% (n=330), hi/easy 100.0% (n=140), hi/medium 98.0% (n=250), hi/hard 92.3% (n=208)

### Threshold decision

The threshold stays at **0.75**. The cumulative rule (lowest threshold with ≥ 98% accuracy at or above it) picks 0.5; that pick was reviewed and not adopted.

- **Why the cumulative rule misleads here.** It averages every field at or above the threshold, and 1475 of 1656 fields (89.1%) sit at 0.9 or above, where accuracy is 99.8%. That bucket carries the average, while the buckets below it are 0.0% (0.0–0.5, n=30), 60.0% (0.5–0.7, n=10), 92.3% (0.7–0.8, n=13), 93.8% (0.8–0.9, n=128) accurate. Bucket by bucket, no confidence band below 0.9 reaches 98%.
- **What lowering to 0.5 would let through.** 14 more fields would pass without escalation, 4 of them wrong: application_form.address 1 wrong of 3, application_form.loan_amount 0 wrong of 2, income_assessment.household_monthly_income 0 wrong of 2, passbook.monthly_inflows 3 wrong of 7.
- **What still passes at 0.75.** 12 wrong fields are confident enough to pass: application_form.address 8, application_form.applicant_name 4. Examples: SYN-F041 application_form.applicant_name read "फूलमनी उराव" for "फूलमनी उरांव" at 0.90; SYN-F068 application_form.address read "H.No. 231, Ward I, Village Kandhar, Dist" for "H.No. 231, Ward 1, Village Kandhar, Dist" at 0.90; SYN-F118 application_form.applicant_name read "रिकू कुमारी" for "रिंकू कुमारी" at 0.90.
- **Trade-off, measured by re-routing.** At 0.5: route accuracy 80.8%, escalation 48.3%, 4 READY files with a silent error. At 0.75: route accuracy 77.5%, escalation 51.7%, 3 READY files with a silent error. Lowering buys fewer escalations at the price of 4 more wrong values reaching the rules unflagged; the threshold is kept until extraction itself improves.

## Failure analysis: haiku

Failure analysis: 27 wrong routes; items {'wrong_route': 27, 'missed_defect': 3, 'false_flag': 3}

| Cause | Items | Wrong routes | Example |
|---|---|---|---|
| Extraction miss on a hard scan | 24 | 21 | SYN-F006 wrong_route RETURN→ESCALATE: passbook.monthly_inflows read '[6810, 7270, 5770, 6940]' (conf 0.40), printed '[6810, 7270, 6330, 6380]' |
| Extraction miss on a Hindi file | 3 | 2 | SYN-F015 wrong_route RETURN→ESCALATE: passbook.monthly_inflows read '[10940, 12830, 15890, 15790, 10070]' (conf 0.00), printed '[14060, 12830, 13320, 15430, 13000]' |
| Extraction miss (other) | 2 | 2 | SYN-F085 wrong_route READY→ESCALATE: passbook.monthly_inflows read '[10870, 8820, 13170]' (conf 0.50), printed '[10870, 10880, 11110]' |
| Rule or cross-check edge case | 2 | 0 | SYN-F026 missed_defect D10: fields read correctly; check did not fire |
| Over-flagging / over-escalation | 2 | 2 | SYN-F014 wrong_route READY→ESCALATE: low confidence on correctly read fields: passbook.monthly_inflows (confidence 0.50 < threshold 0.75) |

| Language / difficulty | Files | Wrong routes | Missed or false defects | Misread fields |
|---|---|---|---|---|
| en/easy | 31 | 0 | 0 | 0/425 |
| en/medium | 22 | 2 | 0 | 3/303 |
| en/hard | 24 | 14 | 1 | 22/330 |
| hi/easy | 10 | 0 | 0 | 0/140 |
| hi/medium | 18 | 2 | 2 | 5/250 |
| hi/hard | 15 | 9 | 3 | 16/208 |

## Failure analysis: sonnet

Failure analysis: 5 wrong routes; items {'wrong_route': 5}

| Cause | Items | Wrong routes | Example |
|---|---|---|---|
| Extraction miss on a hard scan | 2 | 2 | SYN-F081 wrong_route RETURN→ESCALATE: passbook.monthly_inflows read '[19980, 19350, 18870, 19730, 19460, 18560]' (conf 0.00), printed '[19980, 19350, 18870, 19730, 19460, 20010]' |
| Extraction miss on a Hindi file | 1 | 1 | SYN-F015 wrong_route RETURN→ESCALATE: passbook.monthly_inflows read '[14060, 12830, 13320, 18360, 10070]' (conf 0.00), printed '[14060, 12830, 13320, 15430, 13000]' |
| Extraction miss (other) | 0 | 0 | – |
| Rule or cross-check edge case | 0 | 0 | – |
| Over-flagging / over-escalation | 2 | 2 | SYN-F019 wrong_route READY→ESCALATE: low confidence on correctly read fields: passbook.monthly_inflows (confidence 0.70 < threshold 0.75) |

| Language / difficulty | Files | Wrong routes | Missed or false defects | Misread fields |
|---|---|---|---|---|
| en/easy | 12 | 0 | 0 | 0/161 |
| en/medium | 6 | 0 | 0 | 1/84 |
| en/hard | 8 | 2 | 0 | 3/109 |
| hi/easy | 2 | 0 | 0 | 0/28 |
| hi/medium | 7 | 2 | 0 | 1/96 |
| hi/hard | 5 | 1 | 0 | 3/70 |

## Per file (Haiku)

| File | Lang / difficulty | Expected | Agent | Expected defects | Flags | ₹ |
|---|---|---|---|---|---|---|
| SYN-F001 | en / easy | RETURN | RETURN ✓ | D6 | D6 | 0.225 |
| SYN-F002 | en / easy | ESCALATE | ESCALATE ✓ | D11 | D11 | 0.231 |
| SYN-F003 † | hi / hard | READY | READY ✓ |  (D2v trap) | none | 0.240 |
| SYN-F004 | en / hard | RETURN | RETURN ✓ | D9 | D9 | 0.307 |
| SYN-F005 | en / easy | RETURN | RETURN ✓ | D6 | D6 | 0.246 |
| SYN-F006 | hi / hard | RETURN | ESCALATE ✗ | D5 | D5, LOW_CONF | 0.297 |
| SYN-F007 | en / hard | ESCALATE | ESCALATE ✓ | D8 | D8, LOW_CONF | 0.329 |
| SYN-F008 | en / hard | ESCALATE | ESCALATE ✓ | D8 | D8, LOW_CONF | 0.318 |
| SYN-F009 | en / hard | ESCALATE | ESCALATE ✓ | D8 | D8, LOW_CONF | 0.272 |
| SYN-F010 | en / easy | ESCALATE | ESCALATE ✓ | D2, D4 | D2, D4 | 0.242 |
| SYN-F011 † | hi / medium | ESCALATE | ESCALATE ✓ | D10 | D10, LOW_CONF | 0.313 |
| SYN-F012 † | en / easy | ESCALATE | ESCALATE ✓ | D10 | D10, LOW_CONF | 0.212 |
| SYN-F013 † | en / easy | READY | READY ✓ | none | none | 0.217 |
| SYN-F014 | hi / hard | READY | ESCALATE ✗ | none | LOW_CONF | 0.329 |
| SYN-F015 | hi / medium | RETURN | ESCALATE ✗ | D1, D6 | D1, D6, LOW_CONF | 0.246 |
| SYN-F016 | en / medium | RETURN | RETURN ✓ | D9 | D9 | 0.357 |
| SYN-F017 | hi / hard | ESCALATE | ESCALATE ✓ | D6, D10 | D10, D6, LOW_CONF | 0.340 |
| SYN-F018 | en / hard | ESCALATE | ESCALATE ✓ | D8, D10 | D10, D8 | 0.298 |
| SYN-F019 | en / hard | READY | ESCALATE ✗ | none | LOW_CONF | 0.290 |
| SYN-F020 | en / medium | ESCALATE | ESCALATE ✓ | D2 | D2 | 0.239 |
| SYN-F021 | en / medium | READY | READY ✓ | none | none | 0.335 |
| SYN-F022 | en / medium | READY | READY ✓ | none | none | 0.224 |
| SYN-F023 † | en / hard | RETURN | ESCALATE ✗ | D5 | D5, LOW_CONF | 0.307 |
| SYN-F024 | en / easy | RETURN | RETURN ✓ | D1 | D1 | 0.196 |
| SYN-F025 | en / easy | READY | READY ✓ | none | none | 0.220 |
| SYN-F026 | hi / medium | ESCALATE | ESCALATE ✓ | D10 | LOW_CONF | 0.302 |
| SYN-F027 | en / medium | ESCALATE | ESCALATE ✓ | D8 | D8 | 0.230 |
| SYN-F028 | en / easy | RETURN | RETURN ✓ | D7 | D7 | 0.227 |
| SYN-F029 | en / medium | ESCALATE | ESCALATE ✓ | D2, D4 | D2, D4 | 0.223 |
| SYN-F030 | hi / hard | RETURN | ESCALATE ✗ | D7 | D7, LOW_CONF | 0.496 |
| SYN-F031 | en / easy | ESCALATE | ESCALATE ✓ | D1, D3 | D1, D3 | 0.142 |
| SYN-F032 | en / medium | READY | READY ✓ |  (D2v trap) | none | 0.228 |
| SYN-F033 | en / easy | READY | READY ✓ | none | none | 0.262 |
| SYN-F034 | en / medium | RETURN | RETURN ✓ | D5 | D5 | 0.263 |
| SYN-F035 | en / medium | READY | READY ✓ | none | none | 0.236 |
| SYN-F036 | en / medium | READY | READY ✓ |  (D2v trap) | none | 0.257 |
| SYN-F037 | hi / medium | ESCALATE | ESCALATE ✓ | D8, D9 | D8, D9 | 0.213 |
| SYN-F038 | en / hard | ESCALATE | ESCALATE ✓ | D2, D3 | D2, D3, LOW_CONF | 0.300 |
| SYN-F039 | en / hard | RETURN | ESCALATE ✗ | D1 | D1, LOW_CONF | 0.330 |
| SYN-F040 | en / medium | RETURN | RETURN ✓ | D1 | D1 | 0.223 |
| SYN-F041 | hi / hard | READY | ESCALATE ✗ | none | D2, LOW_CONF | 0.314 |
| SYN-F042 | en / easy | READY | READY ✓ | none | none | 0.248 |
| SYN-F043 | en / easy | READY | READY ✓ |  (D2v trap) | none | 0.257 |
| SYN-F044 | en / easy | RETURN | RETURN ✓ | D4 | D4 | 0.260 |
| SYN-F045 | en / hard | RETURN | ESCALATE ✗ | D6 | D6, LOW_CONF | 0.279 |
| SYN-F046 | hi / medium | READY | READY ✓ |  (D2v trap) | none | 0.255 |
| SYN-F047 | en / hard | READY | ESCALATE ✗ |  (D2v trap) | LOW_CONF | 0.285 |
| SYN-F048 | en / hard | READY | ESCALATE ✗ | none | LOW_CONF | 0.298 |
| SYN-F049 | hi / medium | RETURN | RETURN ✓ | D4, D9 | D4, D9 | 0.237 |
| SYN-F050 | en / hard | READY | ESCALATE ✗ | none | LOW_CONF | 0.308 |
| SYN-F051 | hi / medium | RETURN | ESCALATE ✗ | D3, D7 | D3, D7, LOW_CONF | 0.301 |
| SYN-F052 | hi / medium | ESCALATE | ESCALATE ✓ | D2, D3 | D2, D3 | 0.249 |
| SYN-F053 | en / medium | RETURN | RETURN ✓ | D1, D6 | D1, D6 | 0.245 |
| SYN-F054 | hi / hard | READY | READY ✓ | none | none | 0.276 |
| SYN-F055 | hi / easy | READY | READY ✓ | none | none | 0.233 |
| SYN-F056 | hi / medium | READY | READY ✓ |  (D2v trap) | none | 0.283 |
| SYN-F057 | en / easy | READY | READY ✓ |  (D2v trap) | none | 0.257 |
| SYN-F058 | hi / easy | READY | READY ✓ | none | none | 0.232 |
| SYN-F059 | en / easy | READY | READY ✓ | none | none | 0.248 |
| SYN-F060 | hi / easy | READY | READY ✓ | none | none | 0.259 |
| SYN-F061 | en / easy | ESCALATE | ESCALATE ✓ | D8, D9 | D8, D9 | 0.217 |
| SYN-F062 | hi / hard | ESCALATE | ESCALATE ✓ | D11 | D11, LOW_CONF | 0.278 |
| SYN-F063 | en / easy | RETURN | RETURN ✓ | D3 | D3 | 0.238 |
| SYN-F064 | en / medium | READY | READY ✓ | none | none | 0.271 |
| SYN-F065 | en / medium | RETURN | RETURN ✓ | D7 | D7 | 0.245 |
| SYN-F066 | en / hard | READY | ESCALATE ✗ |  (D2v trap) | LOW_CONF | 0.275 |
| SYN-F067 | hi / medium | READY | READY ✓ | none | none | 0.237 |
| SYN-F068 | en / medium | RETURN | RETURN ✓ | D7 | D7 | 0.371 |
| SYN-F069 | en / hard | RETURN | ESCALATE ✗ | D1, D4 | D1, D4, LOW_CONF | 0.260 |
| SYN-F070 | en / easy | ESCALATE | ESCALATE ✓ | D11 | D11 | 0.222 |
| SYN-F071 | hi / medium | READY | READY ✓ | none | none | 0.208 |
| SYN-F072 | en / medium | ESCALATE | ESCALATE ✓ | D11 | D11 | 0.251 |
| SYN-F073 | en / hard | RETURN | ESCALATE ✗ | D5 | D5, LOW_CONF | 0.248 |
| SYN-F074 | en / medium | ESCALATE | ESCALATE ✓ | D8 | D8 | 0.249 |
| SYN-F075 | hi / hard | READY | ESCALATE ✗ | none | LOW_CONF | 0.316 |
| SYN-F076 | en / easy | READY | READY ✓ | none | none | 0.231 |
| SYN-F077 | en / medium | RETURN | RETURN ✓ | D4 | D4 | 0.223 |
| SYN-F078 | hi / easy | ESCALATE | ESCALATE ✓ | D3, D5 | D3, D5 | 0.261 |
| SYN-F079 | en / hard | RETURN | RETURN ✓ | D9 | D9 | 0.284 |
| SYN-F080 | hi / medium | READY | READY ✓ | none | none | 0.286 |
| SYN-F081 | en / hard | RETURN | ESCALATE ✗ | D3, D7 | D3, D7, LOW_CONF | 0.280 |
| SYN-F082 | hi / medium | ESCALATE | ESCALATE ✓ | D10, D11 | D10, LOW_CONF | 0.236 |
| SYN-F083 | hi / medium | READY | READY ✓ |  (D2v trap) | none | 0.227 |
| SYN-F084 | hi / easy | ESCALATE | ESCALATE ✓ | D2 | D2 | 0.251 |
| SYN-F085 | en / medium | READY | ESCALATE ✗ | none | LOW_CONF | 0.336 |
| SYN-F086 | hi / medium | READY | READY ✓ | none | none | 0.266 |
| SYN-F087 | hi / hard | ESCALATE | ESCALATE ✓ | D2, D3 | D2, D3, LOW_CONF | 0.258 |
| SYN-F088 | en / hard | READY | ESCALATE ✗ |  (D2v trap) | LOW_CONF | 0.283 |
| SYN-F089 | en / easy | READY | READY ✓ |  (D2v trap) | none | 0.264 |
| SYN-F090 | hi / easy | READY | READY ✓ |  (D2v trap) | none | 0.230 |
| SYN-F091 | en / easy | ESCALATE | ESCALATE ✓ | D1, D11 | D1, D11 | 0.197 |
| SYN-F092 | en / easy | RETURN | RETURN ✓ | D5 | D5 | 0.257 |
| SYN-F093 | en / easy | READY | READY ✓ | none | none | 0.268 |
| SYN-F094 | en / easy | RETURN | RETURN ✓ | D5 | D5 | 0.264 |
| SYN-F095 | hi / hard | READY | ESCALATE ✗ | none | LOW_CONF | 0.386 |
| SYN-F096 | en / easy | RETURN | RETURN ✓ | D7, D9 | D7, D9 | 0.213 |
| SYN-F097 | en / easy | RETURN | RETURN ✓ | D7 | D7 | 0.267 |
| SYN-F098 | hi / easy | RETURN | RETURN ✓ | D9 | D9 | 0.239 |
| SYN-F099 | en / medium | RETURN | RETURN ✓ | D6 | D6 | 0.289 |
| SYN-F100 | hi / hard | RETURN | RETURN ✓ | D4 | D4 | 0.345 |
| SYN-F101 | en / easy | READY | READY ✓ | none | none | 0.246 |
| SYN-F102 | hi / medium | READY | READY ✓ |  (D2v trap) | none | 0.223 |
| SYN-F103 | hi / medium | RETURN | RETURN ✓ | D6 | D6 | 0.242 |
| SYN-F104 | hi / easy | READY | READY ✓ |  (D2v trap) | none | 0.269 |
| SYN-F105 | hi / easy | READY | READY ✓ |  (D2v trap) | none | 0.258 |
| SYN-F106 | en / hard | ESCALATE | ESCALATE ✓ | D9, D11 | D11, D9, LOW_CONF | 0.357 |
| SYN-F107 | en / hard | ESCALATE | ESCALATE ✓ | D10, D11 | D11, LOW_CONF | 0.249 |
| SYN-F108 | hi / hard | RETURN | ESCALATE ✗ | D1, D7 | D1, D7, LOW_CONF | 0.199 |
| SYN-F109 | en / easy | ESCALATE | ESCALATE ✓ | D2 | D2 | 0.214 |
| SYN-F110 | en / medium | READY | ESCALATE ✗ | none | LOW_CONF | 0.278 |
| SYN-F111 | hi / easy | RETURN | RETURN ✓ | D5, D6 | D5, D6 | 0.228 |
| SYN-F112 | hi / medium | ESCALATE | ESCALATE ✓ | D3 | D3 | 0.253 |
| SYN-F113 | en / hard | ESCALATE | ESCALATE ✓ | D2 | D2, LOW_CONF | 0.246 |
| SYN-F114 | en / hard | READY | ESCALATE ✗ |  (D2v trap) | LOW_CONF | 0.324 |
| SYN-F115 | en / easy | ESCALATE | ESCALATE ✓ | D8, D10 | D10, D8 | 0.264 |
| SYN-F116 | en / hard | READY | ESCALATE ✗ | none | LOW_CONF | 0.246 |
| SYN-F117 | hi / hard | READY | ESCALATE ✗ | none | D2, LOW_CONF | 0.258 |
| SYN-F118 | hi / hard | RETURN | ESCALATE ✗ | D4 | D2, D4, LOW_CONF | 0.321 |
| SYN-F119 | en / easy | ESCALATE | ESCALATE ✓ | D4, D10 | D10, D4, LOW_CONF | 0.274 |
| SYN-F120 | en / medium | ESCALATE | ESCALATE ✓ | D5, D11 | D11, D5 | 0.258 |
