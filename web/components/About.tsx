import type { PageData } from "@/lib/data";
import { AUTHOR, GITHUB, LINKEDIN, MEMO, MFIN_SOURCE, RBI_SOURCE } from "@/lib/site";

import styles from "./Results.module.css";

const LIMITS: [string, string][] = [
  ["Real paperwork", "Every file here comes from one generator with a fixed vocabulary and layouts, not from a lender."],
  ["Real phone photos", "The synthetic tilt is a flat rotation. Real photos add perspective, curled pages and uneven focus, which straightening does not correct."],
  ["Languages beyond Hindi and English", "Most of the microfinance portfolio is in East and South India, so Tamil, Bengali and Odia matter more at scale."],
  ["Identity checks", "Aadhaar eKYC and face match stay with the lender. The agent only prompts a person to look."],
  ["Overdue borrowers", "MFIN also bars lending to borrowers more than 60 days overdue. This version does not check that."],
  ["Loan-system integration", "Files would need to arrive in a queue from the loan origination system, with results flowing back."],
  ["Data hosting approval", "Sending borrower documents to an overseas API needs a data processing agreement and masked Aadhaar numbers under the DPDP Act and RBI outsourcing rules, and may need in-country hosting."],
];

export function About({ data }: { data: PageData }) {
  return (
    <section>
      <div className="wrap">
        <h2>About this project</h2>
        <p className="lede">
          This project came to life because of a real problem I faced at work, at my microfinance company: loan files have to
          be checked by hand before anyone can decide on them.
        </p>
        <p>
          The borrowers and documents on this site are synthetic, and the results were measured on them. The site contains no
          real borrower or company data.
        </p>
        <p>
          Built by {AUTHOR}. <a href={LINKEDIN}>LinkedIn</a> · <a href={GITHUB}>Code on GitHub</a> ·{" "}
          <a href={MEMO}>Deployment memo</a>
        </p>

        <h3>What this version doesn&apos;t do</h3>
        <ul className={styles.limits}>
          {LIMITS.map(([head, body]) => (
            <li key={head}>
              <strong>{head}.</strong> {body}
            </li>
          ))}
        </ul>

        <h3>Where the rules come from</h3>
        <ul className={styles.limits}>
          <li>
            <strong>Income cap and repayment limit:</strong>{" "}
            <a href={RBI_SOURCE}>RBI NBFC Credit Facilities Directions, 2025</a>, paras 51 and 55–56, which replaced the 2022
            Microfinance Loans Directions for NBFCs.
          </li>
          <li>
            <strong>Lender count and total debt caps:</strong> <a href={MFIN_SOURCE}>MFIN Guardrails 2.0</a>, an industry code
            for members.
          </li>
          <li>
            <strong>Age, and income against passbook:</strong> illustrative lender policy, not regulation.
          </li>
        </ul>
        <p className="small muted" style={{ marginTop: 24 }}>
          Report {data.version}, generated {data.generatedAt.slice(0, 10)}. Prices as of {data.pricing.asOf}, ₹
          {data.pricing.usdInr}/USD.
        </p>
      </div>
    </section>
  );
}
