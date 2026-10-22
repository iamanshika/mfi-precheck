# Microfinance Loan-File Pre-Check Agent

## What this is
An AI agent that pre-checks a microfinance borrower file before a loan officer sees it. It reads the scanned documents, cross-checks them, applies RBI and MFIN rules, and routes each file to one of three outcomes, with evidence for each:

- `READY_FOR_REVIEW`: clean, so an officer can do a quick final review
- `RETURN_WITH_REASONS`: a hard rule is breached or a document is missing; the reasons can be sent to the field officer
- `ESCALATE`: an identity or integrity concern, or low extraction confidence, so a senior reviewer needs to look

It **never approves or rejects a loan.** A human always decides. The agent's job is to cut the time a file spends in checking and to stop bad files from reaching approval.

This is built as a deployment, not a demo. It follows the method: baseline → build → measure against humans → gates → hand over.

## Non-negotiable design principles
1. **The LLM extracts; code decides.** Claude reads the documents and returns structured fields with a confidence score and a source location for each field. Every policy decision (income cap, repayment-to-income ratio, lender count, indebtedness) is computed in plain Python in `rules/`. No policy math happens inside a prompt.
2. **Every flag carries evidence:** the document, the field, the extracted value, and the rule it breaches.
3. **Low confidence goes to `ESCALATE`.** It never silently passes.
4. **Synthetic data only.** No real ID numbers, no real people, no government logos or emblems. Every generated document is watermarked `SYNTHETIC SPECIMEN`. ID numbers use the format `SYN-` plus 8 digits so they can never be mistaken for real ones.
5. **The demo accepts no uploads.** Visitors can only run the bundled synthetic files, so nobody can paste in a real Aadhaar.
6. **Everything is measured.** Every agent run logs tokens, latency, ₹ cost and model version to `runs/`.

## Policy rules (`rules/policy.py`; thresholds live in `rules/config.yaml`)
Source: RBI Master Direction, Regulatory Framework for Microfinance Loans, 2022 (updated July 17, 2025), and MFIN guardrails (effective April 1, 2025). **Re-verify against the current RBI and MFIN texts before publishing, and cite them in the README.**

| ID | Rule | Threshold | Source |
|---|---|---|---|
| R1 | Annual household income ≤ cap (to qualify as a microfinance loan) | ₹3,00,000 | RBI MD 2022, para 3.1 |
| R2 | Monthly loan repayment obligations of the household, including the proposed EMI, ≤ % of monthly household income | 50% | RBI MD 2022, para 5.1 |
| R3 | Number of microfinance lenders, including this one | ≤ 3 | MFIN guardrails, Apr 2025 |
| R4 | Total microfinance plus unsecured retail indebtedness, including this loan | ≤ ₹2,00,000 | MFIN guardrails, Apr 2025 |
| P1 | Borrower age within lender policy | 18–60 (configurable) | Lender policy |
| P2 | Declared income vs. passbook inflows divergence | ≤ 30% (configurable) | Lender policy |

The lender-policy items (P1, P2) are clearly labelled as illustrative and configurable, not regulation.

## Borrower file contents (synthetic)
1. Loan application form: English or Hindi, with some fields in a handwritten-style font, signature or thumb-impression box
2. Identity document (generic synthetic ID card)
3. Address proof
4. Bank passbook pages (3–6 months of entries)
5. Household income declaration (members, occupations, monthly income)
6. Credit bureau summary (synthetic): existing lenders, outstanding balances, EMIs

Documents are rendered from HTML templates to PNG, then degraded to look scanned (skew, blur, noise, JPEG artefacts, uneven lighting) at three difficulty levels.

## Defect taxonomy (ground truth stored per file in `data/labels/`)
| Code | Defect | Expected route |
|---|---|---|
| D1 | Required document missing | RETURN |
| D2 | Material name mismatch across docs | ESCALATE |
| D2v | Legitimate transliteration or initial variant (e.g. "Sunita Devi" / "Sunita D.") | must **not** flag |
| D3 | DOB mismatch or age outside policy | ESCALATE / RETURN |
| D4 | R1 breach (income above cap) | RETURN |
| D5 | R2 breach (repayment above 50%) | RETURN |
| D6 | R3 breach (more than 3 lenders) | RETURN |
| D7 | R4 breach (indebtedness above ₹2L) | RETURN |
| D8 | Declared income inconsistent with passbook (P2) | ESCALATE |
| D9 | Signature or thumb impression missing | RETURN |
| D10 | Tampering signal (overwritten digits, mismatched font in amounts) | ESCALATE |
| D11 | Address mismatch | ESCALATE |

Route precedence when there are multiple defects: ESCALATE > RETURN > READY.

Dataset: 120 files. About 40% are clean, including D2v traps to measure false flags. About 60% carry 1–2 defects. Use a fixed random seed.

## Metrics (`eval/`)
- Per-defect recall and precision
- False-flag rate on clean files
- 3-class route accuracy, with a confusion matrix
- Escalation rate
- Median and p90 latency per file
- ₹ cost per file: tokens × price from `config/pricing.yaml` × FX rate. **Fill in prices from Anthropic's current pricing page; never hardcode them.**
- A model comparison: `claude-haiku-5-5` vs `claude-sonnet-5-5` on cost vs. accuracy
- A human baseline from `eval/human_baseline.csv`: time per file and defects caught, measured manually on 10 files

## Stack
- Python 3.11+ for the agent, rules, generator and eval. Anthropic Python SDK. Pydantic for schemas. pytest.
- Next.js app on Vercel for the demo, with a Python serverless function in `/api` that wraps the same agent package.
- The demo has two modes:
  - **Replay:** precomputed runs, instant and always working
  - **Run live:** calls the API, rate-limited per IP, with a spend cap set in the Anthropic Console
- Secrets go in `.env` only and are never committed.

## Repo layout
```
agent/      extraction prompts, Claude client, schemas, orchestrator
rules/      policy.py, config.yaml (deterministic decisions)
generator/  profiles, HTML templates, renderer, degrader, defect injector
data/       files/<file_id>/*.png, labels/<file_id>.json
eval/       run_eval.py, metrics.py, report.json, human_baseline.csv
web/        Next.js demo + /api function
docs/       memo.md, architecture diagram
runs/       per-run logs (gitignored except samples)
```

## Working rules for Claude Code
- Plan before each stage, and wait for approval before writing code.
- Write tests for `rules/` first. Policy math must be 100% covered.
- Keep prompts in `agent/prompts/` as versioned files, not inline strings.
- Commit at the end of every stage with a clear message.
- Never invent a metric. Every number in the README or memo must come from `eval/report.json` or `human_baseline.csv`.
