import type { PageData } from "@/lib/data";

import styles from "./HowItWorks.module.css";

export function HowItWorks({ data }: { data: PageData }) {
  const gates = [
    ["The model extracts; code decides", "No policy maths happens in a prompt. Changing a rule is a config change, so every decision can be audited and repeated."],
    [
      "Low confidence goes to a person",
      `Any required field read below ${data.threshold} confidence escalates the file. The threshold was checked against measured field accuracy, not taken on trust.`,
    ],
    ["Evidence on every flag", "Each flag carries the document, the field, the value read and the rule it breaches."],
    ["No approvals, no rejections", "The output is a route for a person to act on."],
    ["Every run is logged", "Tokens, time, ₹ cost, model and prompt version are recorded for every file."],
    ["Synthetic data only, no uploads", "Visitors can run only the bundled files, so no real ID can be entered."],
  ];

  return (
    <section id="how">
      <div className="wrap">
        <h2>How it works</h2>
        <p className="lede">The model only reads. Everything that decides a route is plain code you can audit.</p>

        <div className={styles.diagram} role="img" aria-label="Scanned pages go to Claude, which only reads them. Its fields, and the credit bureau data, go to code that cross-checks, applies the RBI and MFIN rules and routes the file. A person decides.">
          <div className={`${styles.lane} ${styles.laneModel}`}>
            <span className={styles.laneLabel}>The model reads</span>
          </div>
          <div className={`${styles.lane} ${styles.laneCode}`}>
            <span className={styles.laneLabel}>The code decides</span>
          </div>

          <div className={`${styles.box} ${styles.input} ${styles.scans}`}>
            <strong>Scanned pages</strong>
            <span>Application, ID, address proof, passbook, income assessment</span>
          </div>
          <div className={`${styles.box} ${styles.model} ${styles.read}`}>
            <strong>Claude reads the documents</strong>
            <span>Every field comes back with a confidence score and where on the page it was found. Nothing else.</span>
          </div>
          <div className={`${styles.box} ${styles.input} ${styles.bureau}`}>
            <strong>Credit bureau record</strong>
            <span>Structured data. It goes straight to the code and never through the model.</span>
          </div>
          <div className={`${styles.box} ${styles.code} ${styles.check}`}>
            <strong>Cross-check</strong>
            <span>Names (allowing transliteration and initials), dates of birth, addresses; amount against the system record</span>
          </div>
          <div className={`${styles.box} ${styles.code} ${styles.rules}`}>
            <strong>RBI and MFIN rules</strong>
            <span>
              Income cap, repayment-to-income, lender count, total debt, profile <code>{data.profile}</code>. Weekly and
              fortnightly instalments made monthly first
            </span>
          </div>
          <div className={`${styles.box} ${styles.code} ${styles.route}`}>
            <strong>Route</strong>
            <span className={styles.routes}>
              <span className="stamp stamp-READY">Ready</span>
              <span className="stamp stamp-RETURN">Return</span>
              <span className="stamp stamp-ESCALATE">Escalate</span>
            </span>
          </div>
          <div className={`${styles.box} ${styles.person}`}>
            <strong>A person decides</strong>
            <span>An officer approves or rejects the loan. The agent never does.</span>
          </div>
        </div>

        <h3>The gates</h3>
        <dl className={styles.gates}>
          {gates.map(([t, b]) => (
            <div key={t}>
              <dt>{t}</dt>
              <dd>{b}</dd>
            </div>
          ))}
        </dl>
      </div>
    </section>
  );
}
