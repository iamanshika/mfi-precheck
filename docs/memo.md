# Deployment memo: pre-checking microfinance loan files

**To:** Chief Operating Officer
**From:** Anshika Gupta
**Decision needed:** approve a two-week shadow pilot in one branch cluster

## Recommendation

Run the pre-check agent alongside your officers for two weeks, with no effect on live decisions. This version has worked well on synthetic files. It has not been tested on real ones, and the pilot is how we find out.

## Why start here

Every loan file goes through the same checks: are the documents complete, do they agree, and does the borrower meet the RBI and MFIN limits? The work is repetitive and rule-based, and a file that comes back late delays the disbursal.

## What it does

The agent reads the scanned documents, compares them with each other and with the credit bureau record, and marks the file ready for review, return with reasons, or escalate. Returned files carry a note for the field officer in English and Hindi.

**It does not approve or reject loans, verify identity or detect fraud.** An officer decides every file.

## Results on 120 synthetic files

| Measure | Result |
|---|---|
| Files routed correctly | 116 of 120 |
| Files with a defect marked ready | 0 of 72 |
| Returned files that truly needed it | 36 of 36 |
| Files sent to a senior reviewer | 39 of 120 |
| Model cost per file | ₹0.24 in batches, ₹0.48 live |

**Where it fails:** all four errors were files escalated unnecessarily. Three were Hindi files on poor scans, the weakest area. Three files marked ready also contained a misread field, which is one reason an officer still reviews every file.

**Against checking by hand:** I checked 10 of the files myself, at a median of about 4 minutes each, and routed 7 correctly. The agent routed all 10 correctly. Treat this as indicative only: it is a small sample and I am not a trained loan officer.

**What we don't know:** how long your officers take today. They would still review every file, so this memo makes no claim about time saved.

## Controls

- **Rules run in code, not in the AI model.** The same inputs always give the same decision, and limits can be changed without touching the model.
- **Every flag shows its evidence:** document, field, value and rule.
- **Uncertain readings go to a person.** Any required field read below 0.75 confidence escalates the file. We tested lower thresholds and kept 0.75, because dropping to 0.5 would have let one more wrong value through unflagged.
- **No automatic rejection,** and a log of every run.

## What the pilot needs

1. **Data approval first.** Borrower documents would go to an overseas AI service. Under the DPDP Act and RBI outsourcing rules, that needs a data processing agreement and masked Aadhaar numbers, and may need hosting in India.
2. **Your real document formats and languages.** Only English and Hindi are tested.
3. **Your lending policy.** The age and income-consistency limits are placeholders. MFIN's bar on lending to overdue borrowers would need to be added.
4. **Field-officer training.** Returned files create extra work for officers, so the reasons must be clear and the returns correct.
5. **Later, for live use:** a link to your loan system. Aadhaar eKYC and face match stay as they are.

## How we would judge it

Measure your current numbers first, then compare after two weeks:

- file turnaround time
- share of files that pass first time without being sent back
- bad files that reach approval, which must not rise

If turnaround and first-time pass rates improve and bad files do not, extend to more branches. If not, stop.

---
Results are from [eval/report.md](../eval/report.md). Rule sources are in the [README](../README.md#regulation-sources).
