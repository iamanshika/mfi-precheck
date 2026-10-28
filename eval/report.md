# Eval report (v2.1)

Generated 2026-10-28T14:30:10+00:00 from saved runs; every number here is in `eval/report.json`. Prices as of 2026-10-22, ₹94.79/USD. Rule profile `rbi_mfin`, confidence threshold 0.75.

Runs: `haiku_batch` claude-haiku-5-5 120 files (batch, extract_v1+c81cdedb); `v1_haiku_batch` claude-haiku-5-5 120 files (batch, extract_v1+c81cdedb); `v2_haiku_batch` claude-haiku-5-5 120 files (batch, extract_v1+c81cdedb); `haiku_live` claude-haiku-5-5 12 files (live, extract_v1+c81cdedb); `sonnet_batch` claude-sonnet-5-5 40 files (batch, extract_v1+c81cdedb); `sonnet_live` claude-sonnet-5-5 4 files (live, extract_v1+c81cdedb)

Development files (used to tune the Stage 3 agent, marked †): SYN-F003, SYN-F011, SYN-F012, SYN-F013, SYN-F023. Headline metrics are shown with and without them.

## Haiku: headline

### claude-haiku-5-5, all files (120 files)

- Route accuracy: 116/120 = 96.7%
- Defect recall (all defects): 96/99 = 97.0%
- Clean files with any defect flag: 2/48 = 4.2%; not routed READY: 3/48 = 6.2%
- D2v traps falsely flagged D2: 0/17 = 0.0%
- Return precision: strict 36/36 = 100.0%; lenient 36/36 = 100.0%
- Escalation rate: 39/120 = 32.5% (low confidence only: 3/120 = 2.5%)
- Files with an extraction error: 0/120 = 0.0%
- ₹ per file: mean 0.24, median 0.241, p90 0.268 (batch, discount applied; live-equivalent mean ₹0.48); total ₹28.812 ($0.304)

| Expected ↓ / Agent → | READY | RETURN | ESCALATE |
|---|---|---|---|
| READY | 45 | 0 | 3 |
| RETURN | 0 | 36 | 1 |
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

Low-confidence-only escalations: 3 files (counts are files; a file can have several triggers)
- Trigger: application_form.address 1, income_assessment.household_monthly_income 1, passbook.monthly_inflows 1
- Source of the low confidence: model confidence 3
- Language/difficulty: en/hard 1, hi/hard 1, hi/medium 1
- Expected route: ESCALATE 2, READY 1
- Flagged value really wrong (vs label): 1/3 = 33.3%

### claude-haiku-5-5, excluding dev files (115 files)

- Route accuracy: 111/115 = 96.5%
- Defect recall (all defects): 93/96 = 96.9%
- Clean files with any defect flag: 2/46 = 4.3%; not routed READY: 3/46 = 6.5%
- D2v traps falsely flagged D2: 0/16 = 0.0%
- Return precision: strict 35/35 = 100.0%; lenient 35/35 = 100.0%
- Escalation rate: 37/115 = 32.2% (low confidence only: 3/115 = 2.6%)
- Files with an extraction error: 0/115 = 0.0%
- ₹ per file: mean 0.24, median 0.241, p90 0.267 (batch, discount applied; live-equivalent mean ₹0.481); total ₹27.651 ($0.2917)

| Expected ↓ / Agent → | READY | RETURN | ESCALATE |
|---|---|---|---|
| READY | 43 | 0 | 3 |
| RETURN | 0 | 35 | 1 |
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

Low-confidence-only escalations: 3 files (counts are files; a file can have several triggers)
- Trigger: application_form.address 1, income_assessment.household_monthly_income 1, passbook.monthly_inflows 1
- Source of the low confidence: model confidence 3
- Language/difficulty: en/hard 1, hi/hard 1, hi/medium 1
- Expected route: ESCALATE 2, READY 1
- Flagged value really wrong (vs label): 1/3 = 33.3%

### What drives the low-confidence escalations

The summary is under each headline table above; one row per trigger:

| File | Lang / difficulty | Expected | Trigger | Confidence | Source | Value wrong |
|---|---|---|---|---|---|---|
| SYN-F019 | en / hard | READY | passbook.monthly_inflows | 0.70 | model confidence | no |
| SYN-F026 | hi / medium | ESCALATE | income_assessment.household_monthly_income | 0.70 | model confidence | no |
| SYN-F062 | hi / hard | ESCALATE | application_form.address | 0.70 | model confidence | yes |

**Latency** (live run, 12 files, one file at a time): median 13.7s, p90 23.3s, max 24.3s.
The live run predates deskew. v2 adds a local deskew of median 0.12s per page (max 0.18s, 591 pages); a file's pages are extracted in parallel. No new live run was made.

## v2 → v2.1: deskew the passbook only

v2: `eval/results/claude-haiku-5-5_batch_all_v2` (preprocess deskew_v1). v2.1: `eval/results/claude-haiku-5-5_batch_all_v2_1` (preprocess deskew_passbook_v1). This choice is informed by eval results.

- **Deskew softened handwriting on some forms.** On the 6 pages where a field went right → wrong in v2, re-reads were right 18/18 times as scanned and 8/18 deskewed. Those pages were selected because v2 got them wrong, so this overstates the general effect (see the v1 → v2 field table).
- **v2.1 limits deskew to the passbook**, where row drift occurs; every other page is sent as scanned.
- **No re-read was needed for v2.1:** its request for each of those pages is byte-identical to the as-scanned request (6/6 pages, checked offline), so a re-read would only resample the as-scanned arm.

**Routes that changed, v2 → v2.1.** Fixed: SYN-F046 (hi/medium, expected READY), SYN-F100 (hi/hard, expected RETURN), SYN-F111 (hi/easy, expected RETURN). Broken: SYN-F019 (en/hard, expected READY), SYN-F041 (hi/hard, expected READY), SYN-F118 (hi/hard, expected RETURN). 3 of the broken files were wrong in v1 too and right in v2: deskewing their forms had fixed them, and v2.1 sends those forms as scanned again. So deskewing the forms helps some pages and hurts others; the re-read (v1 → v2 section, below) tested only pages it hurt.

Same 120 files. Rates are k/n = %.

| Metric | v2 (all) | v2.1 (all) | v2 (excl. dev) | v2.1 (excl. dev) |
|---|---|---|---|---|
| Route accuracy | 116/120 = 96.7% | 116/120 = 96.7% | 111/115 = 96.5% | 111/115 = 96.5% |
| Escalation rate | 39/120 = 32.5% | 39/120 = 32.5% | 37/115 = 32.2% | 37/115 = 32.2% |
| Low-confidence-only escalations | 2/120 = 1.7% | 3/120 = 2.5% | 2/115 = 1.7% | 3/115 = 2.6% |
| Defect recall | 97/99 = 98.0% | 96/99 = 97.0% | 94/96 = 97.9% | 93/96 = 96.9% |
| Return precision (strict) | 35/35 = 100.0% | 36/36 = 100.0% | 34/34 = 100.0% | 35/35 = 100.0% |
| Clean files with any defect flag (false flags) | 1/48 = 2.1% | 2/48 = 4.2% | 1/46 = 2.2% | 2/46 = 4.3% |
| Clean files not routed READY | 2/48 = 4.2% | 3/48 = 6.2% | 2/46 = 4.3% | 3/46 = 6.5% |
| D2v traps flagged D2 | 1/17 = 5.9% | 0/17 = 0.0% | 1/16 = 6.2% | 0/16 = 0.0% |
| ₹ per file (batch) | 0.239 | 0.240 | 0.239 | 0.240 |

Defect recall by code (all files):

| Code | v2 | v2.1 |
|---|---|---|
| D1 | 9/9 = 100.0% | 9/9 = 100.0% |
| D2 | 9/9 = 100.0% | 9/9 = 100.0% |
| D3 | 9/9 = 100.0% | 9/9 = 100.0% |
| D4 | 9/9 = 100.0% | 9/9 = 100.0% |
| D5 | 9/9 = 100.0% | 9/9 = 100.0% |
| D6 | 9/9 = 100.0% | 9/9 = 100.0% |
| D7 | 9/9 = 100.0% | 9/9 = 100.0% |
| D8 | 9/9 = 100.0% | 9/9 = 100.0% |
| D9 | 9/9 = 100.0% | 9/9 = 100.0% |
| D10 | 8/9 = 88.9% | 7/9 = 77.8% |
| D11 | 8/9 = 88.9% | 8/9 = 88.9% |

Field accuracy by document type (all files):

| Document | v2 | v2.1 | Right → wrong | Wrong → right | Worse in v2.1 |
|---|---|---|---|---|---|
| address_proof | 240/240 = 100.0% | 240/240 = 100.0% | 0 | 0 | no |
| application_form | 584/595 = 98.2% | 583/595 = 98.0% | 7 | 6 | **yes** |
| identity | 351/351 = 100.0% | 351/351 = 100.0% | 0 | 0 | no |
| income_assessment | 231/232 = 99.6% | 232/232 = 100.0% | 0 | 1 | no |
| passbook | 238/238 = 100.0% | 238/238 = 100.0% | 0 | 0 | no |

Fields that went right → wrong in v2.1:

| File | Lang / difficulty | Field | Deskew applied | v2 | v2.1 | True |
|---|---|---|---|---|---|---|
| SYN-F041 | hi / hard | application_form.address | not deskewed | मकान नं. 93, वार्ड 6, ग्राम कुरुमगढ़, जि | मकान नं. 93, वार्ड 6, ग्राम कुस्मगढ़, जि | मकान नं. 93, वार्ड 6, ग्राम कुरुमगढ़, जि |
| SYN-F041 | hi / hard | application_form.applicant_name | not deskewed | फूलमनी उरांव | फूलमनी उराव | फूलमनी उरांव |
| SYN-F046 | hi / medium | application_form.address | not deskewed | मकान नं. 163, वार्ड 11, ग्राम चांदपुर, ज | मकान नं. 163, वार्ड II, ग्राम चांदपुर, ज | मकान नं. 163, वार्ड 11, ग्राम चांदपुर, ज |
| SYN-F062 | hi / hard | application_form.address | not deskewed | मकान नं. 95, वार्ड 2, ग्राम कुर्सी, जिला | मकान नं. 9S, वार्ड 2, ग्राम कुर्सी, जिला | मकान नं. 95, वार्ड 2, ग्राम कुर्सी, जिला |
| SYN-F068 | en / medium | application_form.address | not deskewed | H.No. 231, Ward 1, Village Kandhar, Dist | H.No. 231, Ward I, Village Kandhar, Dist | H.No. 231, Ward 1, Village Kandhar, Dist |
| SYN-F117 | hi / hard | application_form.applicant_name | not deskewed | मंगल कुजूर | मंगल कुमूर | मंगल कुजूर |
| SYN-F118 | hi / hard | application_form.applicant_name | not deskewed | रिंकू कुमारी | रिकू कुमारी | रिंकू कुमारी |

## v1 → v2: Haiku, 120 files

v1: `eval/results/claude-haiku-5-5_batch_all` (preprocess none). v2: `eval/results/claude-haiku-5-5_batch_all_v2` (preprocess deskew_v1). Same prompt, model, effort and rules; the only change is that every page is deskewed before extraction.

Same 120 files. Rates are k/n = %.

| Metric | v1 (all) | v2 (all) | v1 (excl. dev) | v2 (excl. dev) |
|---|---|---|---|---|
| Route accuracy | 93/120 = 77.5% | 116/120 = 96.7% | 89/115 = 77.4% | 111/115 = 96.5% |
| Escalation rate | 62/120 = 51.7% | 39/120 = 32.5% | 59/115 = 51.3% | 37/115 = 32.2% |
| Low-confidence-only escalations | 25/120 = 20.8% | 2/120 = 1.7% | 24/115 = 20.9% | 2/115 = 1.7% |
| Defect recall | 96/99 = 97.0% | 97/99 = 98.0% | 93/96 = 96.9% | 94/96 = 97.9% |
| Return precision (strict) | 25/25 = 100.0% | 35/35 = 100.0% | 25/25 = 100.0% | 34/34 = 100.0% |
| Clean files with any defect flag (false flags) | 2/48 = 4.2% | 1/48 = 2.1% | 2/46 = 4.3% | 1/46 = 2.2% |
| Clean files not routed READY | 15/48 = 31.2% | 2/48 = 4.2% | 15/46 = 32.6% | 2/46 = 4.3% |
| D2v traps flagged D2 | 0/17 = 0.0% | 1/17 = 5.9% | 0/16 = 0.0% | 1/16 = 6.2% |
| ₹ per file (batch) | 0.265 | 0.239 | 0.265 | 0.239 |

Defect recall by code (all files):

| Code | v1 | v2 |
|---|---|---|
| D1 | 9/9 = 100.0% | 9/9 = 100.0% |
| D2 | 9/9 = 100.0% | 9/9 = 100.0% |
| D3 | 9/9 = 100.0% | 9/9 = 100.0% |
| D4 | 9/9 = 100.0% | 9/9 = 100.0% |
| D5 | 9/9 = 100.0% | 9/9 = 100.0% |
| D6 | 9/9 = 100.0% | 9/9 = 100.0% |
| D7 | 9/9 = 100.0% | 9/9 = 100.0% |
| D8 | 9/9 = 100.0% | 9/9 = 100.0% |
| D9 | 9/9 = 100.0% | 9/9 = 100.0% |
| D10 | 7/9 = 77.8% | 8/9 = 88.9% |
| D11 | 8/9 = 88.9% | 8/9 = 88.9% |

Field accuracy by document type (all files):

| Document | v1 | v2 | Right → wrong | Wrong → right | Worse in v2 |
|---|---|---|---|---|---|
| address_proof | 240/240 = 100.0% | 240/240 = 100.0% | 0 | 0 | no |
| application_form | 582/595 = 97.8% | 584/595 = 98.2% | 5 | 7 | **yes** |
| identity | 351/351 = 100.0% | 351/351 = 100.0% | 0 | 0 | no |
| income_assessment | 232/232 = 100.0% | 231/232 = 99.6% | 1 | 0 | **yes** |
| passbook | 205/238 = 86.1% | 238/238 = 100.0% | 0 | 33 | no |

Fields that went right → wrong in v2:

| File | Lang / difficulty | Field | Deskew applied | v1 | v2 | True |
|---|---|---|---|---|---|---|
| SYN-F033 | en / easy | application_form.address | -0.70° | H.No. 100, Ward 2, Village Raybag, Distr | H.No. 100, Ward 2, Village Raybag, Distr | H.No. 100, Ward 2, Village Raybag, Distr |
| SYN-F046 | hi / medium | application_form.applicant_name | +1.75° | मनोज यादव | मनोज माधव | मनोज यादव |
| SYN-F050 | en / hard | application_form.address | +2.20° | H.No. 58, Ward 7, Village Tehatta, Distr | H.No. S8, Ward 7, Village Tehatta, Distr | H.No. 58, Ward 7, Village Tehatta, Distr |
| SYN-F100 | hi / hard | application_form.address | +2.80° | मकान नं. 235, वार्ड 5, ग्राम हटा, जिला द | मकान नं. 23S, वार्ड 5, ग्राम हटा, जिला द | मकान नं. 235, वार्ड 5, ग्राम हटा, जिला द |
| SYN-F111 | hi / easy | income_assessment.members | -0.75° | [{'name': 'गोपाल पटेल', 'relation': 'स्व | [{'name': 'गोपाल पटेल', 'relation': 'स्व | [{'name': 'गोपाल पटेल', 'relation': 'स्व |
| SYN-F112 | hi / medium | application_form.address | -1.35° | मकान नं. 31, वार्ड 5, ग्राम सिसई, जिला ग | मकान नं. 31, वाई S, ग्राम सिसई, जिला गुम | मकान नं. 31, वार्ड 5, ग्राम सिसई, जिला ग |

### Passbook monthly inflows, v1 vs v2

| Difficulty | Model | Passbooks | Read right | Right, held back | Failed reconciliation | Wrong, low model confidence | Wrong, unflagged | Dates one row off |
|---|---|---|---|---|---|---|---|---|
| easy | v1 | 40 | 40 | 0 | 0 | 0 | 0 | 0 |
| easy | v2 | 40 | 40 | 0 | 0 | 0 | 0 | 0 |
| medium | v1 | 40 | 35 | 0 | 4 | 1 | 0 | 4 |
| medium | v2 | 40 | 40 | 0 | 0 | 0 | 0 | 0 |
| hard | v1 | 39 | 7 | 4 | 22 | 6 | 0 | 23 |
| hard | v2 | 39 | 39 | 0 | 0 | 0 | 0 | 0 |
| total | v1 | 119 | 82 | 4 | 26 | 7 | 0 | 27 |
| total | v2 | 119 | 119 | 0 | 0 | 0 | 0 | 0 |

### Deskew applied (all pages, offline check)

| Difficulty | Pages | Deskewed | Angle applied, median / max (°) | Skew left after, median / max (°) |
|---|---|---|---|---|
| easy | 202 | 202 | 0.55 / 0.8 | 0.05 / 0.1 |
| medium | 197 | 197 | 1.35 / 1.8 | 0.05 / 0.1 |
| hard | 192 | 192 | 2.45 / 3.05 | 0.05 / 0.2 |

The skew left after deskewing is measured with the same estimator, so this shows it converges, not that it is right; the passbook ablation below is the test that it is.

### Regressed fields: deskew effect or run-to-run variation?

Each page with a field that went right → wrong is re-read 3 times as scanned and as deskewed (live, same prompt, model and effort), each read scored against the label (`eval/whatif/reread.py`).

| File | Field | as scanned (v1): right | deskewed (v2): right | gentle deskew (option ii): right |
|---|---|---|---|---|
| SYN-F033 | application_form.address | 3/3 | 3/3 | 3/3 |
| SYN-F046 | application_form.applicant_name | 3/3 | 1/3 | 2/3 |
| SYN-F050 | application_form.address | 3/3 | 1/3 | 3/3 |
| SYN-F100 | application_form.address | 3/3 | 2/3 | 1/3 |
| SYN-F111 | income_assessment.members | 3/3 | 1/3 | 2/3 |
| SYN-F112 | application_form.address | 3/3 | 0/3 | 0/3 |
| **total** | | **18/18** | **8/18** | **11/18** |

**A deskew effect on these pages, not run-to-run variation:** as scanned they were read right 18/18 times, deskewed 8/18. These pages were chosen because v2 got them wrong, so this overstates the harm in general; over every field of the same document types, v1 → v2 was application_form 582/595 → 584/595 (5 lost, 7 gained); income_assessment 232/232 → 231/232 (1 lost, 0 gained). Deskew re-samples the page, and on some handwriting-style fields that costs a character (5→S, 8→4).

### PIN look-alike normalisation (a separate change from deskew)

Found on this eval's data: in v2, SYN-F033's application form PIN was read as "S91035". `agent.crosscheck.pin_code` now reads look-alike letters inside a PIN-shaped token as digits (S→5, O→0, I/l→1, B→8; at least 4 real digits; nothing else in the address is touched). The headline above is v2 as run; this is v2's extractions re-decided offline with the change.

- Route accuracy 116/120 → 116/120, escalation 39/120 → 39/120.
- Addresses whose PIN is read only after normalisation: 1 (SYN-F033 application_form).
- Routes changed: 0. Without a PIN the check fell back to comparing place names, which matched anyway; the change keeps a misread PIN from dropping to that weaker check.

## Haiku vs Sonnet on the same 40 files (Haiku deskew_passbook_v1; Sonnet deskew_v1)

The question: once the input is fixed, does Sonnet still add value at its cost?

| Metric | claude-haiku-5-5 | claude-sonnet-5-5 |
|---|---|---|
| Route accuracy | 38/40 = 95.0% | 40/40 = 100.0% |
| Defect recall | 41/42 = 97.6% | 42/42 = 100.0% |
| Escalation rate | 16/40 = 40.0% | 14/40 = 35.0% |
| Low-confidence-only escalations | 2/40 = 5.0% | 0/40 = 0.0% |
| Low-confidence triggers (files) | application_form.address 1, passbook.monthly_inflows 1 | none |
| Clean files not routed READY | 2/16 = 12.5% | 0/16 = 0.0% |
| Return precision (strict) | 10/10 = 100.0% | 10/10 = 100.0% |
| ₹ per file (batch, mean) | 0.238 | 3.73 |

Different preprocessing, so not a like-for-like model comparison: Sonnet routes 40/40 files right against Haiku's 38/40 (+2 files) and escalates 14 against 16, at 15.7× Haiku's cost per file.

### Passbook monthly inflows on these files

Counts are passbooks (files missing the passbook are left out). "Failed reconciliation": the running balance did not add up or a deposit could not be placed in a month, so code set confidence 0. "Dates one row off": a wrong series that comes out exactly right when the dates are moved one row against the amounts.

| Difficulty | Model | Passbooks | Read right | Right, held back | Failed reconciliation | Wrong, low model confidence | Wrong, unflagged | Dates one row off |
|---|---|---|---|---|---|---|---|---|
| easy | claude-haiku-5-5 | 13 | 13 | 0 | 0 | 0 | 0 | 0 |
| easy | claude-sonnet-5-5 | 13 | 13 | 0 | 0 | 0 | 0 | 0 |
| medium | claude-haiku-5-5 | 13 | 13 | 0 | 0 | 0 | 0 | 0 |
| medium | claude-sonnet-5-5 | 13 | 13 | 0 | 0 | 0 | 0 | 0 |
| hard | claude-haiku-5-5 | 13 | 12 | 1 | 0 | 0 | 0 | 0 |
| hard | claude-sonnet-5-5 | 13 | 13 | 0 | 0 | 0 | 0 | 0 |
| total | claude-haiku-5-5 | 39 | 38 | 1 | 0 | 0 | 0 | 0 |
| total | claude-sonnet-5-5 | 39 | 39 | 0 | 0 | 0 | 0 | 0 |

## Haiku vs Sonnet on the 4 live files: indicative only (n=4)

Haiku routes come from its batch run and its latency from the live run; Sonnet's both come from its live run.

| Metric | claude-haiku-5-5 | claude-sonnet-5-5 |
|---|---|---|
| Route accuracy | 4/4 = 100.0% | 4/4 = 100.0% |
| Escalation rate | 1/4 = 25.0% | 1/4 = 25.0% |
| Low-confidence-only escalations | 0/4 = 0.0% | 0/4 = 0.0% |
| Low-confidence triggers (files) | none | none |
| Latency median / max | 12.0s / 15.0s | 9.0s / 13.2s |
| ₹ per file (live, mean) | 0.46 | 7.152 |

| File | Expected | Haiku | Sonnet | Haiku latency | Sonnet latency |
|---|---|---|---|---|---|
| SYN-F027 | ESCALATE | ESCALATE ✓ | ESCALATE ✓ | 10.1s | 8.7s |
| SYN-F039 | RETURN | RETURN ✓ | RETURN ✓ | 15.0s | 9.3s |
| SYN-F043 | READY | READY ✓ | READY ✓ | 13.5s | 13.2s |
| SYN-F056 | READY | READY ✓ | READY ✓ | 10.4s | 8.6s |

## Why deskewed passbook requests cost less

Same 79 medium and hard passbooks, mean tokens per request. Haiku 5.5 thinks adaptively; the thinking text is not returned but its tokens are billed as output. JSON tokens by count_tokens on the response text; thinking = output_tokens - JSON tokens.

| Difficulty | Run | Input | Output | of which JSON | of which thinking |
|---|---|---|---|---|---|
| all | deskew | 5,088 | 3,227 | 1,991 | 1,236 |
| all | v1 | 5,088 | 4,772 | 2,076 | 2,696 |
| hard | deskew | 5,090 | 3,406 | 2,084 | 1,323 |
| hard | v1 | 5,090 | 5,473 | 2,227 | 3,246 |
| medium | deskew | 5,085 | 3,052 | 1,901 | 1,151 |
| medium | v1 | 5,085 | 4,088 | 1,929 | 2,159 |

Input is unchanged (the levelled page has the same size). The visible JSON is about the same (2,076 → 1,991); the saving is thinking (2,696 → 1,236 tokens): the model reasons less over a page whose rows line up.

## Passbook ablation: 79 medium and hard files

Passbook-only reruns (Haiku, batch). High-res renders the same pages at 2,576 px (Haiku 5.5's high-resolution tier) with the same random degradation. Noise sigma and JPEG quality are per pixel, so the high-res pages are also effectively less degraded, as a better phone photo would be: the high-res arms are not a pure resolution effect.

| Difficulty | Model | Passbooks | Read right | Right, held back | Failed reconciliation | Wrong, low model confidence | Wrong, unflagged | Dates one row off |
|---|---|---|---|---|---|---|---|---|
| hard | deskew only | 39 | 38 | 1 | 0 | 0 | 0 | 0 |
| hard | high-res + deskew | 39 | 39 | 0 | 0 | 0 | 0 | 0 |
| hard | high-res only | 39 | 5 | 4 | 23 | 7 | 0 | 25 |
| hard | v1 Haiku | 39 | 7 | 4 | 22 | 6 | 0 | 23 |
| medium | deskew only | 40 | 40 | 0 | 0 | 0 | 0 | 0 |
| medium | high-res + deskew | 40 | 40 | 0 | 0 | 0 | 0 | 0 |
| medium | high-res only | 40 | 38 | 0 | 2 | 0 | 0 | 0 |
| medium | v1 Haiku | 40 | 35 | 0 | 4 | 1 | 0 | 4 |
| total | deskew only | 79 | 78 | 1 | 0 | 0 | 0 | 0 |
| total | high-res + deskew | 79 | 79 | 0 | 0 | 0 | 0 | 0 |
| total | high-res only | 79 | 43 | 4 | 25 | 7 | 0 | 25 |
| total | v1 Haiku | 79 | 42 | 4 | 26 | 7 | 0 | 27 |

| Arm | Route accuracy (spliced estimate) | Escalation | Input / output tokens per passbook | ₹ per passbook (batch) |
|---|---|---|---|---|
| deskew only | 76/79 | 26/79 | 5,088 / 3,227 | 0.101 |
| high-res + deskew | 76/79 | 26/79 | 7,568 / 3,158 | 0.111 |
| high-res only | 53/79 | 49/79 | 7,568 / 4,785 | 0.149 |
| v1 Haiku | 52/79 | 50/79 | 5,088 / 4,772 | 0.137 |

Spliced estimate: v1's other documents with each arm's passbook, re-decided offline.

**Deskew fixes the drift; high resolution alone does not.** Hard passbooks read right: deskew only 38/39, high-res + deskew 39/39, high-res only 5/39, v1 Haiku 7/39. Rows that drift are not fixed by more pixels, which confirms skew as the root cause. v2 ships deskew only.

## Options evaluated, not shipped

- **Gentler re-sampling for deskew (option ii: rotate at 2×, scale back with LANCZOS).** On the 6 regressed pages: right 11/18 against 8/18 with plain deskew and 18/18 as scanned. Softer, but the harm to handwriting remains, so deskew is scoped to the passbook instead.
- **High-res + deskew.** 79/79 passbooks read right vs 78/79 for deskew only, a one-passbook difference, for 7,568 vs 5,088 input tokens per passbook request, and it assumes lenders capture pages at 2,576 px or more.
- **(a) Deposits from balance changes.** Route accuracy 93/120 → 93/120 on v1: in 32 of 33 wrong passbook series the amounts and balances already add up wherever readable, so there is nothing to repair; the rows are misaligned.
- **(d) Realign rows from the particulars.** Route accuracy 93/120 → 105/120 on v1, wrong and passing 0 → 0. Not shipped: it was designed on the same eval data it is scored on, so the gain is optimistic, and it depends on the generator's small fixed set of particulars.
- **(c) Sonnet for the passbook only (reserve).** 34/40 at ₹1.673 per file (batch); with (d) 37/40; Sonnet on every document 35/40 at ₹3.859. Kept in reserve in case real scans defeat deskew.

## Confidence calibration

Confidence calibration: claude-haiku-5-5, 120 files, 1656 fields, overall field accuracy 99.3%

| Confidence | Fields | Correct | Accuracy |
|---|---|---|---|
| 0.0–0.5 | 0 | 0 | – |
| 0.5–0.7 | 4 | 4 | 100.0% |
| 0.7–0.8 | 10 | 7 | 70.0% |
| 0.8–0.9 | 143 | 136 | 95.1% |
| 0.9–1.0 | 1499 | 1497 | 99.9% |

| Threshold | Fields ≥ t | Accuracy ≥ t | Silent errors | READY files with a silent error | Escalation rate | Route accuracy |
|---|---|---|---|---|---|---|
| 0.5 ← recommended | 1656 | 99.3% | 12 | 3 | 31.7% | 97.5% |
| 0.55 | 1656 | 99.3% | 12 | 3 | 31.7% | 97.5% |
| 0.6 | 1656 | 99.3% | 12 | 3 | 31.7% | 97.5% |
| 0.65 | 1652 | 99.3% | 12 | 3 | 31.7% | 97.5% |
| 0.7 | 1652 | 99.3% | 12 | 3 | 31.7% | 97.5% |
| 0.75 ← current | 1649 | 99.3% | 11 | 3 | 32.5% | 96.7% |
| 0.8 | 1642 | 99.5% | 9 | 2 | 35.0% | 94.2% |
| 0.85 | 1607 | 99.6% | 6 | 1 | 46.7% | 82.5% |
| 0.9 | 1499 | 99.9% | 2 | 0 | 79.2% | 50.0% |
| 0.95 | 887 | 100.0% | 0 | 0 | 100.0% | 29.2% |

Recommended threshold (lowest with ≥ 98% accuracy at or above): 0.5
2-fold check: half 1 → 0.5, held-out accuracy 0.9916; half 2 → 0.5, held-out accuracy 0.9939

Field accuracy by language/difficulty: en/easy 100.0% (n=425), en/medium 99.7% (n=303), en/hard 99.4% (n=330), hi/easy 100.0% (n=140), hi/medium 99.6% (n=250), hi/hard 96.2% (n=208)

### Threshold decision

**Kept at 0.75.** On v2.1 only 3 files escalate for low confidence alone, and lowering to 0.5 would let 1 wrong address through.

The cumulative rule (lowest threshold with ≥ 98% accuracy at or above it) picks 0.5; that pick was reviewed and not adopted.

- **Why the cumulative rule misleads here.** It averages every field at or above the threshold, and 1499 of 1656 fields (90.5%) sit at 0.9 or above, where accuracy is 99.9%. That bucket carries the average, while the buckets below it are 100.0% (0.5–0.7, n=4), 70.0% (0.7–0.8, n=10), 95.1% (0.8–0.9, n=143) accurate.
- **What lowering to 0.5 would let through.** 7 more fields would pass without escalation, 1 of them wrong: application_form.address 1 wrong of 1, application_form.loan_amount 0 wrong of 3, income_assessment.household_monthly_income 0 wrong of 2, passbook.monthly_inflows 0 wrong of 1.
- **What still passes at 0.75.** 11 wrong fields are confident enough to pass: application_form.address 8, application_form.applicant_name 3. Examples: SYN-F041 application_form.applicant_name read "फूलमनी उराव" for "फूलमनी उरांव" at 0.90; SYN-F068 application_form.address read "H.No. 231, Ward I, Village Kandhar, Dist" for "H.No. 231, Ward 1, Village Kandhar, Dist" at 0.90; SYN-F079 application_form.address read "H.No. 9, Ward II, Village Talwandi Sabo," for "H.No. 9, Ward 11, Village Talwandi Sabo," at 0.88.
- **Trade-off, measured by re-routing.** At 0.5: route accuracy 97.5%, escalation 31.7%, 3 READY files with a silent error. At 0.75: route accuracy 96.7%, escalation 32.5%, 3 READY files with a silent error. Lowering buys fewer escalations at the price of 1 more wrong values reaching the rules unflagged.

## Failure analysis: haiku

Failure analysis: 4 wrong routes; items {'wrong_route': 4, 'missed_defect': 3, 'false_flag': 3}

| Cause | Items | Wrong routes | Example |
|---|---|---|---|
| Extraction miss on a hard scan | 7 | 3 | SYN-F041 wrong_route READY→ESCALATE: from false_flag D2 |
| Extraction miss on a Hindi file | 0 | 0 | – |
| Extraction miss (other) | 0 | 0 | – |
| Rule or cross-check edge case | 2 | 0 | SYN-F026 missed_defect D10: fields read correctly; check did not fire |
| Over-flagging / over-escalation | 1 | 1 | SYN-F019 wrong_route READY→ESCALATE: low confidence on correctly read fields: passbook.monthly_inflows (confidence 0.70 < threshold 0.75) |

| Language / difficulty | Files | Wrong routes | Missed or false defects | Misread fields |
|---|---|---|---|---|
| en/easy | 31 | 0 | 0 | 0/425 |
| en/medium | 22 | 0 | 0 | 1/303 |
| en/hard | 24 | 1 | 1 | 2/330 |
| hi/easy | 10 | 0 | 0 | 0/140 |
| hi/medium | 18 | 0 | 1 | 1/250 |
| hi/hard | 15 | 3 | 4 | 8/208 |

### Wrong in both v1 and v2

**SYN-F117** (hi / hard, expected READY):

- v1: ESCALATE, from D2 (false: not in the label) ×3; low confidence on passbook.monthly_inflows (0.00, balance reconciliation; the value was wrong).
- v2: ESCALATE, from low confidence on application_form.address (0.70, model confidence; the value was right).

Different causes: what went wrong in v1 was fixed in v2, and a different signal escalated the file.

## Failure analysis: sonnet

Failure analysis: 0 wrong routes; items {}

| Cause | Items | Wrong routes | Example |
|---|---|---|---|
| Extraction miss on a hard scan | 0 | 0 | – |
| Extraction miss on a Hindi file | 0 | 0 | – |
| Extraction miss (other) | 0 | 0 | – |
| Rule or cross-check edge case | 0 | 0 | – |
| Over-flagging / over-escalation | 0 | 0 | – |

| Language / difficulty | Files | Wrong routes | Missed or false defects | Misread fields |
|---|---|---|---|---|
| en/easy | 12 | 0 | 0 | 0/161 |
| en/medium | 6 | 0 | 0 | 1/84 |
| en/hard | 8 | 0 | 0 | 2/109 |
| hi/easy | 2 | 0 | 0 | 0/28 |
| hi/medium | 7 | 0 | 0 | 0/96 |
| hi/hard | 5 | 0 | 0 | 3/70 |

## Limitations

- **Synthetic skew is pure in-plane rotation of a flat page.** Real phone photos add perspective, curled pages and uneven focus, which deskew does not correct, so these deskew results are likely better than they would be on real photos.
- **Deskew re-samples the page, and that costs some handwriting-style fields.** On the 6 pages that regressed in v2, re-reads were right 18/18 times as scanned and 8/18 deskewed (selected pages, so an overstatement of the general effect).
- **The high-res arms assume 2,576 px capture**, and their pages were also effectively less degraded (noise and JPEG are per pixel).
- **All documents are synthetic**, from one generator with a fixed vocabulary and layouts; Hindi is the only non-English language. Real portfolios need Tamil, Bengali and Odia.
- **Development files** (marked †) were used to tune the Stage 3 agent; headline metrics are shown with and without them.

## Per file (Haiku)

| File | Lang / difficulty | Expected | Agent | Expected defects | Flags | ₹ |
|---|---|---|---|---|---|---|
| SYN-F001 | en / easy | RETURN | RETURN ✓ | D6 | D6 | 0.224 |
| SYN-F002 | en / easy | ESCALATE | ESCALATE ✓ | D11 | D11 | 0.233 |
| SYN-F003 † | hi / hard | READY | READY ✓ |  (D2v trap) | none | 0.231 |
| SYN-F004 | en / hard | RETURN | RETURN ✓ | D9 | D9 | 0.253 |
| SYN-F005 | en / easy | RETURN | RETURN ✓ | D6 | D6 | 0.247 |
| SYN-F006 | hi / hard | RETURN | RETURN ✓ | D5 | D5 | 0.258 |
| SYN-F007 | en / hard | ESCALATE | ESCALATE ✓ | D8 | D8 | 0.275 |
| SYN-F008 | en / hard | ESCALATE | ESCALATE ✓ | D8 | D8 | 0.278 |
| SYN-F009 | en / hard | ESCALATE | ESCALATE ✓ | D8 | D8 | 0.255 |
| SYN-F010 | en / easy | ESCALATE | ESCALATE ✓ | D2, D4 | D2, D4 | 0.241 |
| SYN-F011 † | hi / medium | ESCALATE | ESCALATE ✓ | D10 | D10 | 0.233 |
| SYN-F012 † | en / easy | ESCALATE | ESCALATE ✓ | D10 | D10, LOW_CONF | 0.208 |
| SYN-F013 † | en / easy | READY | READY ✓ | none | none | 0.222 |
| SYN-F014 | hi / hard | READY | READY ✓ | none | none | 0.281 |
| SYN-F015 | hi / medium | RETURN | RETURN ✓ | D1, D6 | D1, D6 | 0.205 |
| SYN-F016 | en / medium | RETURN | RETURN ✓ | D9 | D9 | 0.264 |
| SYN-F017 | hi / hard | ESCALATE | ESCALATE ✓ | D6, D10 | D10, D6 | 0.265 |
| SYN-F018 | en / hard | ESCALATE | ESCALATE ✓ | D8, D10 | D10, D8 | 0.229 |
| SYN-F019 | en / hard | READY | ESCALATE ✗ | none | LOW_CONF | 0.259 |
| SYN-F020 | en / medium | ESCALATE | ESCALATE ✓ | D2 | D2 | 0.237 |
| SYN-F021 | en / medium | READY | READY ✓ | none | none | 0.230 |
| SYN-F022 | en / medium | READY | READY ✓ | none | none | 0.222 |
| SYN-F023 † | en / hard | RETURN | RETURN ✓ | D5 | D5 | 0.268 |
| SYN-F024 | en / easy | RETURN | RETURN ✓ | D1 | D1 | 0.198 |
| SYN-F025 | en / easy | READY | READY ✓ | none | none | 0.218 |
| SYN-F026 | hi / medium | ESCALATE | ESCALATE ✓ | D10 | LOW_CONF | 0.263 |
| SYN-F027 | en / medium | ESCALATE | ESCALATE ✓ | D8 | D8 | 0.223 |
| SYN-F028 | en / easy | RETURN | RETURN ✓ | D7 | D7 | 0.220 |
| SYN-F029 | en / medium | ESCALATE | ESCALATE ✓ | D2, D4 | D2, D4 | 0.217 |
| SYN-F030 | hi / hard | RETURN | RETURN ✓ | D7 | D7 | 0.259 |
| SYN-F031 | en / easy | ESCALATE | ESCALATE ✓ | D1, D3 | D1, D3 | 0.134 |
| SYN-F032 | en / medium | READY | READY ✓ |  (D2v trap) | none | 0.231 |
| SYN-F033 | en / easy | READY | READY ✓ | none | none | 0.255 |
| SYN-F034 | en / medium | RETURN | RETURN ✓ | D5 | D5 | 0.261 |
| SYN-F035 | en / medium | READY | READY ✓ | none | none | 0.225 |
| SYN-F036 | en / medium | READY | READY ✓ |  (D2v trap) | none | 0.252 |
| SYN-F037 | hi / medium | ESCALATE | ESCALATE ✓ | D8, D9 | D8, D9 | 0.221 |
| SYN-F038 | en / hard | ESCALATE | ESCALATE ✓ | D2, D3 | D2, D3 | 0.243 |
| SYN-F039 | en / hard | RETURN | RETURN ✓ | D1 | D1 | 0.214 |
| SYN-F040 | en / medium | RETURN | RETURN ✓ | D1 | D1 | 0.190 |
| SYN-F041 | hi / hard | READY | ESCALATE ✗ | none | D2 | 0.291 |
| SYN-F042 | en / easy | READY | READY ✓ | none | none | 0.247 |
| SYN-F043 | en / easy | READY | READY ✓ |  (D2v trap) | none | 0.262 |
| SYN-F044 | en / easy | RETURN | RETURN ✓ | D4 | D4 | 0.266 |
| SYN-F045 | en / hard | RETURN | RETURN ✓ | D6 | D6 | 0.237 |
| SYN-F046 | hi / medium | READY | READY ✓ |  (D2v trap) | none | 0.255 |
| SYN-F047 | en / hard | READY | READY ✓ |  (D2v trap) | none | 0.257 |
| SYN-F048 | en / hard | READY | READY ✓ | none | none | 0.225 |
| SYN-F049 | hi / medium | RETURN | RETURN ✓ | D4, D9 | D4, D9 | 0.230 |
| SYN-F050 | en / hard | READY | READY ✓ | none | none | 0.262 |
| SYN-F051 | hi / medium | RETURN | RETURN ✓ | D3, D7 | D3, D7 | 0.250 |
| SYN-F052 | hi / medium | ESCALATE | ESCALATE ✓ | D2, D3 | D2, D3 | 0.244 |
| SYN-F053 | en / medium | RETURN | RETURN ✓ | D1, D6 | D1, D6 | 0.245 |
| SYN-F054 | hi / hard | READY | READY ✓ | none | none | 0.254 |
| SYN-F055 | hi / easy | READY | READY ✓ | none | none | 0.223 |
| SYN-F056 | hi / medium | READY | READY ✓ |  (D2v trap) | none | 0.221 |
| SYN-F057 | en / easy | READY | READY ✓ |  (D2v trap) | none | 0.262 |
| SYN-F058 | hi / easy | READY | READY ✓ | none | none | 0.236 |
| SYN-F059 | en / easy | READY | READY ✓ | none | none | 0.250 |
| SYN-F060 | hi / easy | READY | READY ✓ | none | none | 0.241 |
| SYN-F061 | en / easy | ESCALATE | ESCALATE ✓ | D8, D9 | D8, D9 | 0.217 |
| SYN-F062 | hi / hard | ESCALATE | ESCALATE ✓ | D11 | LOW_CONF | 0.240 |
| SYN-F063 | en / easy | RETURN | RETURN ✓ | D3 | D3 | 0.233 |
| SYN-F064 | en / medium | READY | READY ✓ | none | none | 0.242 |
| SYN-F065 | en / medium | RETURN | RETURN ✓ | D7 | D7 | 0.243 |
| SYN-F066 | en / hard | READY | READY ✓ |  (D2v trap) | none | 0.249 |
| SYN-F067 | hi / medium | READY | READY ✓ | none | none | 0.219 |
| SYN-F068 | en / medium | RETURN | RETURN ✓ | D7 | D7 | 0.241 |
| SYN-F069 | en / hard | RETURN | RETURN ✓ | D1, D4 | D1, D4 | 0.192 |
| SYN-F070 | en / easy | ESCALATE | ESCALATE ✓ | D11 | D11 | 0.226 |
| SYN-F071 | hi / medium | READY | READY ✓ | none | none | 0.213 |
| SYN-F072 | en / medium | ESCALATE | ESCALATE ✓ | D11 | D11 | 0.238 |
| SYN-F073 | en / hard | RETURN | RETURN ✓ | D5 | D5 | 0.236 |
| SYN-F074 | en / medium | ESCALATE | ESCALATE ✓ | D8 | D8 | 0.238 |
| SYN-F075 | hi / hard | READY | READY ✓ | none | none | 0.271 |
| SYN-F076 | en / easy | READY | READY ✓ | none | none | 0.230 |
| SYN-F077 | en / medium | RETURN | RETURN ✓ | D4 | D4 | 0.215 |
| SYN-F078 | hi / easy | ESCALATE | ESCALATE ✓ | D3, D5 | D3, D5 | 0.258 |
| SYN-F079 | en / hard | RETURN | RETURN ✓ | D9 | D9 | 0.213 |
| SYN-F080 | hi / medium | READY | READY ✓ | none | none | 0.285 |
| SYN-F081 | en / hard | RETURN | RETURN ✓ | D3, D7 | D3, D7 | 0.266 |
| SYN-F082 | hi / medium | ESCALATE | ESCALATE ✓ | D10, D11 | D10, D11 | 0.227 |
| SYN-F083 | hi / medium | READY | READY ✓ |  (D2v trap) | none | 0.219 |
| SYN-F084 | hi / easy | ESCALATE | ESCALATE ✓ | D2 | D2 | 0.248 |
| SYN-F085 | en / medium | READY | READY ✓ | none | none | 0.235 |
| SYN-F086 | hi / medium | READY | READY ✓ | none | none | 0.266 |
| SYN-F087 | hi / hard | ESCALATE | ESCALATE ✓ | D2, D3 | D2, D3 | 0.229 |
| SYN-F088 | en / hard | READY | READY ✓ |  (D2v trap) | none | 0.247 |
| SYN-F089 | en / easy | READY | READY ✓ |  (D2v trap) | none | 0.255 |
| SYN-F090 | hi / easy | READY | READY ✓ |  (D2v trap) | none | 0.231 |
| SYN-F091 | en / easy | ESCALATE | ESCALATE ✓ | D1, D11 | D1, D11 | 0.191 |
| SYN-F092 | en / easy | RETURN | RETURN ✓ | D5 | D5 | 0.248 |
| SYN-F093 | en / easy | READY | READY ✓ | none | none | 0.268 |
| SYN-F094 | en / easy | RETURN | RETURN ✓ | D5 | D5 | 0.261 |
| SYN-F095 | hi / hard | READY | READY ✓ | none | none | 0.280 |
| SYN-F096 | en / easy | RETURN | RETURN ✓ | D7, D9 | D7, D9 | 0.216 |
| SYN-F097 | en / easy | RETURN | RETURN ✓ | D7 | D7 | 0.260 |
| SYN-F098 | hi / easy | RETURN | RETURN ✓ | D9 | D9 | 0.236 |
| SYN-F099 | en / medium | RETURN | RETURN ✓ | D6 | D6 | 0.227 |
| SYN-F100 | hi / hard | RETURN | RETURN ✓ | D4 | D4 | 0.260 |
| SYN-F101 | en / easy | READY | READY ✓ | none | none | 0.244 |
| SYN-F102 | hi / medium | READY | READY ✓ |  (D2v trap) | none | 0.222 |
| SYN-F103 | hi / medium | RETURN | RETURN ✓ | D6 | D6 | 0.233 |
| SYN-F104 | hi / easy | READY | READY ✓ |  (D2v trap) | none | 0.271 |
| SYN-F105 | hi / easy | READY | READY ✓ |  (D2v trap) | none | 0.259 |
| SYN-F106 | en / hard | ESCALATE | ESCALATE ✓ | D9, D11 | D11, D9 | 0.216 |
| SYN-F107 | en / hard | ESCALATE | ESCALATE ✓ | D10, D11 | D11, LOW_CONF | 0.225 |
| SYN-F108 | hi / hard | RETURN | RETURN ✓ | D1, D7 | D1, D7 | 0.180 |
| SYN-F109 | en / easy | ESCALATE | ESCALATE ✓ | D2 | D2 | 0.227 |
| SYN-F110 | en / medium | READY | READY ✓ | none | none | 0.246 |
| SYN-F111 | hi / easy | RETURN | RETURN ✓ | D5, D6 | D5, D6 | 0.226 |
| SYN-F112 | hi / medium | ESCALATE | ESCALATE ✓ | D3 | D3 | 0.245 |
| SYN-F113 | en / hard | ESCALATE | ESCALATE ✓ | D2 | D2 | 0.242 |
| SYN-F114 | en / hard | READY | READY ✓ |  (D2v trap) | none | 0.287 |
| SYN-F115 | en / easy | ESCALATE | ESCALATE ✓ | D8, D10 | D10, D8, LOW_CONF | 0.269 |
| SYN-F116 | en / hard | READY | READY ✓ | none | none | 0.231 |
| SYN-F117 | hi / hard | READY | ESCALATE ✗ | none | D2 | 0.232 |
| SYN-F118 | hi / hard | RETURN | ESCALATE ✗ | D4 | D2, D4 | 0.266 |
| SYN-F119 | en / easy | ESCALATE | ESCALATE ✓ | D4, D10 | D10, D4, LOW_CONF | 0.271 |
| SYN-F120 | en / medium | ESCALATE | ESCALATE ✓ | D5, D11 | D11, D5 | 0.246 |
