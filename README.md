# Microfinance Loan-File Pre-Check Agent

An AI agent that checks a microfinance borrower file before a loan officer sees it. It reads five scanned documents, takes in the credit bureau record as data, applies the RBI and MFIN rules, and sends the file one of three ways:

- **Ready for review:** no problems found, so an officer can do a quick final check
- **Return with reasons:** a rule is breached or something is missing; the field officer gets the reasons in English and Hindi
- **Escalate:** an identity or integrity concern, or a page the model couldn't read confidently, so a senior reviewer looks

It never approves or rejects a loan. A person always decides.

This project came to life because of a real problem I faced at work, at my microfinance company: loan files have to be checked by hand before anyone can decide on them. A similar system is in use at my company. This public version uses only synthetic data, and every result shown here comes from that data.

**Live demo:** [mfi-precheck.vercel.app](https://mfi-precheck.vercel.app) · **Deployment memo:** [docs/memo.md](docs/memo.md)

## Results

Tested on 120 synthetic files (48 clean, 72 with defects injected on purpose), using Claude Haiku 5.5.

| | First version (v1) | Current (v2.1) |
|---|---|---|
| Files routed correctly | 93/120 (77.5%) | **116/120 (96.7%)** |
| Sent to a senior reviewer | 62/120 (51.7%) | **39/120 (32.5%)** |
| Defects caught | 96/99 (97.0%) | 96/99 (97.0%) |
| Returned files that truly needed it | 25/25 | 36/36 |
| Clean files held back unnecessarily | 15/48 (31.2%) | 3/48 (6.2%) |
| Cost per file (Batch API) | ₹0.265 | ₹0.240 |

- **No defective file was marked ready.** All four wrong routes were unnecessary escalations.
- **Time per file:** median 13.7 s, 90th percentile 23.3 s, measured live on 12 files with v1. The current version adds a median 0.12 s per straightened page and has not been re-timed.
- **Tuning files:** five of the 120 were used to tune the agent. Without them, routing accuracy is 111/115 (96.5%).

### Against checking by hand

I checked 10 of the files by hand, picked at random by scan difficulty, without seeing the labels.

| Same 10 files | Me, by hand | Agent |
|---|---|---|
| Files routed correctly | 7/10 | 10/10 |
| Defects caught | 7/9 | 9/9 |
| False flags | 3 | 0 |
| Median time per file | 241.5 s | 13.7 s, timed on 12 other files |

This is indicative only. It is a small sample, checked once, and I am not a trained loan officer. It also isn't time saved, because an officer still reviews every file. All three of my wrong routes came from comparing passbook deposits with declared income. The raw answers are in [eval/human_baseline.csv](eval/human_baseline.csv).

### What moved the number

v1 escalated half of all files. The cause was not the prompt or the model: on tilted passbook scans, the model paired dates with amounts from the wrong row. It read 7 of 39 hard-scan passbooks correctly.

I tested two fixes separately. Higher resolution alone gave 5 of 39. Straightening the page first gave 38 of 39. Straightening every page also blurred handwriting on some forms, so the current version straightens only the passbook.

Fixing the input also narrowed the case for a larger model. On the same 40 files, Claude Sonnet 5.5 routes 40 correctly and Haiku 38, at 15.7 times the cost per file. The two ran with slightly different preprocessing, so this is not a strict like-for-like comparison.

The full evaluation, including every wrong file, is in [eval/report.md](eval/report.md).

## How it works

```mermaid
flowchart LR
    S[5 scanned documents] --> M[Claude reads the fields<br/>value, confidence, location]
    M --> X[Cross-checks in code<br/>names, dates, addresses, amounts]
    B[Credit bureau record<br/>structured data] --> X
    X --> R[RBI, MFIN and lender rules<br/>in code]
    R --> D{Route}
    D --> A[Ready for review]
    D --> T[Return with reasons]
    D --> E[Escalate]
    A --> H[A person decides]
    T --> H
    E --> H
```

- **The model reads; code decides.** No policy calculation happens in a prompt, so every decision can be repeated and audited.
- **Every flag carries evidence:** the document, the field, the value and the rule.
- **Low confidence goes to a person.** A required field read below 0.75 confidence escalates the file. The threshold was reviewed against measured field accuracy.
- **Every run is logged** with tokens, time, cost, model and prompt version.

### Rules

| ID | Rule | Limit | Source |
|---|---|---|---|
| R1 | Annual household income | ₹3,00,000 | RBI, para 51 |
| R2 | Monthly repayments on all household loans, including the proposed one, as a share of income | 50% | RBI, paras 55–56 |
| R3 | Microfinance lenders, including this one | 3 | MFIN Guardrails 2.0 |
| R4 | Microfinance plus unsecured retail debt, including this loan | ₹2,00,000 | MFIN Guardrails 2.0 |
| P1 | Borrower age | 18–60 | Illustrative lender policy |
| P2 | Gap between declared income and passbook inflows | 30% | Illustrative lender policy |

Weekly and fortnightly instalments are converted to monthly before R2 is checked. Limits and rule profiles are in [rules/config.yaml](rules/config.yaml), so adapting to another lender is a config change.

## Run it

You need Python 3.12, [uv](https://docs.astral.sh/uv/) and an Anthropic API key. The demo also needs Node.js.

```bash
uv sync
cp .env.example .env                              # add your ANTHROPIC_API_KEY
uv run playwright install chromium                # used to render the synthetic documents
uv run python -m generator.build --all            # create the 120 files

uv run pytest                                     # tests; no API calls
uv run python -m agent.run SYN-F013 --compare     # check one file (calls the API)
uv run python -m eval.run_eval --model claude-haiku-5-5 --mode batch --files all --estimate
```

`--estimate` prints the cost without running anything. To run the demo locally in Replay mode:

```bash
cd web && npm install && npm run dev
```

## Limitations

- **All data is synthetic.** This version has not been tested on real files. The files come from one generator with fixed layouts, not from a lender. Real phone photos also have curled pages, perspective and uneven focus, which straightening doesn't fix.
- **Hard Hindi scans are the weakest area.** Three of the four wrong routes are in this group of 15 files.
- **Some misreads get through.** Three files marked ready contain a misread field that the model was confident about.
- **Three defects were not flagged by their own check.** All three files were still escalated for another reason, two of them only because a field was read with low confidence.
- **Alteration checks are a prompt for a person to look,** not fraud detection.
- **Languages:** only English and Hindi. Tamil, Bengali and Odia matter more for much of the sector.
- **Not every rule is covered.** For example, MFIN's bar on lending to borrowers more than 60 days overdue is not checked.
- **This version is not production-ready.** A lender would need data-hosting approval, integration with its loan system, and identity checks through Aadhaar eKYC and face match. The [memo](docs/memo.md) covers these.

## Regulation sources

Checked on 29 December 2026.

- [RBI (Non-Banking Financial Companies – Credit Facilities) Directions, 2025](https://www.rbi.org.in/Scripts/BS_ViewMasterDirections.aspx?id=12957), updated 15 July 2026. For NBFCs, these replaced the 2022 Microfinance Loans Directions on 28 November 2025. The income and repayment limits are unchanged. Banks should check the version that applies to them.
- [MFIN Compendium of Directives, 10 December 2026](https://mfinindia.org/assets/upload_image/publications/IndustryStandards/Compendium%20of%20Directives%20-%2010%20Dec%202026%20v1.22.pdf), Guardrails 2.0. The debt cap applies from 1 January 2025 and the lender cap from 1 April 2025. These are industry rules for MFIN members, not RBI regulation.

## Repository

`agent/` extraction and cross-checks · `rules/` policy in code · `generator/` synthetic files · `eval/` evaluation and results · `web/` demo · `docs/` memo
