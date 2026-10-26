# Microfinance Loan-File Pre-Check Agent

## What this is
An AI agent that pre-checks a microfinance borrower file before a loan officer sees it. It reads the scanned documents, takes in the structured credit bureau data, cross-checks everything, applies RBI and MFIN rules, and routes each file to one of three outcomes, with evidence for each:

- `READY_FOR_REVIEW`: clean, so an officer can do a quick final review
- `RETURN_WITH_REASONS`: a hard rule is breached or a document is missing; the reasons can be sent to the field officer
- `ESCALATE`: an identity or integrity concern, or low extraction confidence, so a senior reviewer needs to look

It **never approves or rejects a loan.** A human always decides. The agent's job is to cut the time a file spends in checking and to stop bad files from reaching approval.

This is built as a deployment, not a demo. It follows the method: baseline → build → measure against humans → gates → hand over.

**Where it fits:** small and mid-size lenders that still run paper or half-digital files, and internal audit teams at any lender that sample files after disbursal to check compliance.

## Non-negotiable design principles
1. **The LLM extracts; code decides.** Claude reads the documents and returns structured fields with a confidence score and a source location for each field. Every policy decision (income cap, repayment-to-income ratio, lender count, indebtedness) is computed in plain Python in `rules/`. No policy math happens inside a prompt.
2. **Every flag carries evidence:** the document, the field, the extracted value, and the rule it breaches.
3. **Low confidence goes to `ESCALATE`.** It never silently passes. The model's self-reported confidence is not trusted at face value: the threshold lives in `rules/config.yaml`, starts at a placeholder of 0.75, and is **set from eval data in Stage 4** (see "Confidence calibration").
4. **Synthetic data only.** No real ID numbers, no real people, no government logos or emblems. Every generated document is watermarked `SYNTHETIC SPECIMEN`. ID numbers use the format `SYN-` plus 8 digits so they can never be mistaken for real ones.
5. **The demo accepts no uploads.** Visitors can only run the bundled synthetic files, so nobody can paste in a real Aadhaar.
6. **Everything is measured.** Every agent run logs tokens, latency, ₹ cost and model version to `runs/`.
7. **Structured data stays structured.** Anything a real lender receives as data (the credit bureau report) is input as data, never as an image for the model to read.

## Policy rules (`rules/policy.py`; thresholds live in `rules/config.yaml`)
Source: RBI Master Direction, Regulatory Framework for Microfinance Loans, 2022 (updated July 17, 2025), and MFIN guardrails (effective April 1, 2025). **Re-verify against the current RBI and MFIN texts before publishing, and cite them in the README.**

| ID | Rule | Threshold | Source |
|---|---|---|---|
| R1 | Annual assessed household income ≤ cap (to qualify as a microfinance loan) | ₹3,00,000 | RBI MD 2022, para 3.1 |
| R2 | Monthly loan repayment obligations of the household (all loans, microfinance and other, plus the proposed loan) ≤ % of monthly household income | 50% | RBI MD 2022, para 5.1 |
| R3 | Number of microfinance lenders, including this one | ≤ 3 | MFIN guardrails, Apr 2025 |
| R4 | Total microfinance plus unsecured retail indebtedness, including this loan | ≤ ₹2,00,000 | MFIN guardrails, Apr 2025 |
| P1 | Borrower age within lender policy | 18–60 (configurable) | Lender policy |
| P2 | Declared income vs. passbook inflows divergence | ≤ 30% (configurable) | Lender policy |

The lender-policy items (P1, P2) are clearly labelled as illustrative and configurable, not regulation.

### Rule details that real compliance checks get wrong
- **Repayment frequency (R2).** Most microfinance loans repay weekly or fortnightly; R2 is monthly. Every obligation is normalised to monthly before comparing: weekly × 52 / 12, fortnightly × 26 / 12, monthly × 1. Test each frequency, and a household mixing frequencies.
- **Household income (R1, R2).** Income comes from the household income assessment (the declaration filled in with the field officer, following RBI's indicative methodology in Annex I of the Master Direction), not from the passbook. Many borrowers' passbooks don't reflect their real income, so the passbook is only a consistency signal (P2).
- **Rule profiles.** Which rules bind depends on the lender: RBI's rules cover regulated entities, and MFIN's caps apply through membership. `rules/config.yaml` holds named profiles: `rbi_mfin` (default: RBI plus MFIN, the industry standard) and `rbi_only`. Each rule in a profile can be switched on or off. Adapting to a different lender is a config change, not a code change.

## Borrower file contents (synthetic)
Scanned documents (images the model reads):
1. Loan application form: English or Hindi, with some fields in a handwritten-style font, signature or thumb-impression box
2. Identity document (generic synthetic ID card)
3. Address proof
4. Bank passbook pages (3–6 months of entries)
5. Household income assessment (members, occupations, monthly income), filled in with the field officer

Structured data (JSON the code reads directly, no model involved):

6. Credit bureau report, `bureau.json`: a synthetic response shaped like a credit bureau API result. It lists existing loans with lender, lender type (microfinance or retail), outstanding balance, instalment amount and repayment frequency. Real lenders pull this from CRIF High Mark or Equifax by API.

Documents are rendered from HTML templates to PNG, then degraded to look scanned (skew, blur, noise, JPEG artefacts, uneven lighting) at three difficulty levels.

## Defect taxonomy (ground truth stored per file in `data/labels/`)
| Code | Defect | Expected route |
|---|---|---|
| D1 | Required document missing | RETURN |
| D2 | Material name mismatch across docs | ESCALATE |
| D2v | Legitimate transliteration or initial variant (e.g. "Sunita Devi" / "Sunita D.") | must **not** flag |
| D3 | DOB mismatch or age outside policy | ESCALATE / RETURN |
| D4 | R1 breach (income above cap) | RETURN |
| D5 | R2 breach (repayment above 50%), including cases that only breach once weekly or fortnightly instalments are normalised | RETURN |
| D6 | R3 breach (more than 3 lenders) | RETURN |
| D7 | R4 breach (indebtedness above ₹2L) | RETURN |
| D8 | Declared income inconsistent with passbook (P2) | ESCALATE |
| D9 | Signature or thumb impression missing | RETURN |
| D10 | Possible alteration (overwritten digits, mismatched font in amounts). This is a prompt for a human to look, **not fraud detection**: real identity checks happen through Aadhaar eKYC and face match | ESCALATE |
| D11 | Address mismatch | ESCALATE |

Route precedence when there are multiple defects: ESCALATE > RETURN > READY.

### Calibration to real published statistics (`generator/calibration.yaml`)
The documents are synthetic, but the distributions must match real Indian microfinance data. Each value carries its source:
- **Household income:** centre rural profiles near the NABARD NAFIS 2021-22 average monthly rural household income of ₹12,698, with a spread across occupations.
- **Loan ticket size:** most proposed loans fall in ₹50,000–80,000. The industry average ticket size is around ₹56,000–60,000 (Sa-Dhan QMR Apr–Jun 2025; CRIF Q3 FY26).
- **Lender count:** about 80% of borrowers have 2 or fewer lenders, and the average is about 1.5 loans per borrower (CRIF Q3 FY26).
- **Repayment frequency:** most existing microfinance loans are weekly or fortnightly; retail loans are monthly.
- **Breach rates:** realistic files only rarely break the rules naturally. Defects are injected on purpose and labelled as such.

Dataset: 120 files. About 40% are clean, including D2v traps to measure false flags. About 60% carry 1–2 defects. Use a fixed random seed.

## Metrics (`eval/`)
- Per-defect recall and precision
- False-flag rate on clean files
- 3-class route accuracy, with a confusion matrix
- **Return precision:** of files the agent returns, the share that truly needed returning. A false return costs a field officer a trip back to the borrower, so this matters operationally.
- Escalation rate
- Median and p90 latency per file
- ₹ cost per file: tokens × price from `config/pricing.yaml` × FX rate, applying `batch_discount` for Batch API runs. **Fill in prices from Anthropic's current pricing page; never hardcode them.**
- A model comparison: `claude-haiku-5-5` vs `claude-sonnet-5-5` on cost vs. accuracy
- A human baseline from `eval/human_baseline.csv`: time per file and defects caught, measured manually on 10 files

### Confidence calibration
Self-reported model confidence is poorly calibrated, so the escalation threshold is set from data, not chosen by hand:
1. For every extracted field in the eval, record the model's confidence and whether the value matched ground truth.
2. Bucket fields by confidence (e.g. 0.0–0.5, 0.5–0.7, 0.7–0.8, 0.8–0.9, 0.9–1.0) and report accuracy per bucket.
3. Choose the threshold where accuracy drops below an acceptable level (target: 98% field accuracy above the threshold), write it to `rules/config.yaml`, and document the choice in `eval/report.md`.
4. Report the trade-off: a higher threshold means more escalations and fewer silent errors.

## Stack
- Python 3.12 managed with `uv` (`uv add` for dependencies, `uv run` to execute) for the agent, rules, generator and eval. Anthropic Python SDK. Pydantic for schemas. pytest.
- Next.js app on Vercel for the demo, with a Python serverless function in `/api` that wraps the same agent package.
- The demo has two modes:
  - **Replay:** precomputed runs, instant and always working
  - **Run live:** calls the API, rate-limited per IP, with a spend cap set in the Anthropic Console
- Secrets go in `.env` only and are never committed.

## Repo layout
```
agent/      extraction prompts, Claude client, schemas, orchestrator
rules/      policy.py, config.yaml (deterministic decisions, rule profiles)
generator/  profiles, HTML templates, renderer, degrader, defect injector
data/       files/<file_id>/*.png + bureau.json, labels/<file_id>.json
eval/       run_eval.py, metrics.py, calibration.py, report.json, human_baseline.csv
web/        Next.js demo + /api function
docs/       memo.md, architecture diagram
runs/       per-run logs (gitignored except samples)
```

## Production gaps (state these in the memo and README; do not build them in v1)
What a real lender would need before going live:
- **Data privacy and hosting.** Under India's DPDP Act and RBI's outsourcing rules, sending borrower documents to an overseas AI API needs a data processing agreement and masked Aadhaar numbers, and may need in-country hosting or an on-premise model. This is the first question a lender's compliance team will ask.
- **Integration** with the lender's loan origination system, so files arrive in a queue automatically and results flow back.
- **Identity verification** through Aadhaar eKYC and face match, which this agent does not replace.
- **Regional languages.** Most of the microfinance portfolio is in East and South India, so Tamil, Bengali and Odia matter more than Hindi at scale.
- **Pilot KPIs:** file turnaround time and first-time-right rate (the share of files that pass without being sent back), measured during two weeks of shadow mode alongside officers.
- **Field-officer adoption.** Officers are rewarded for disbursals, so returns create friction; plain-language reasons and return precision are what keep them on side.
- **Lender-specific rules,** loaded as a new profile in `rules/config.yaml`.

## Working rules for Claude Code
- Plan before each stage, and wait for approval before writing code.
- Write tests for `rules/` first. Policy math must be 100% covered.
- Keep prompts in `agent/prompts/` as versioned files, not inline strings.
- Commit at the end of every stage with a clear message.
- Never invent a metric. Every number in the README or memo must come from `eval/report.json` or `human_baseline.csv`.