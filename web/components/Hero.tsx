import type { PageData, Sample } from "@/lib/data";
import { ROUTE_LABEL } from "@/lib/format";
import { DOC_LABEL, FLAG_TITLE, difference, flagLine } from "@/lib/run";

import styles from "./Hero.module.css";

// back of the pile first; the application form lands on top
const PILE = ["income_assessment", "passbook", "address_proof", "identity", "application_form"];

const oneIn = (pct: number | null) => (pct ? Math.round(100 / pct) : null);

export function Hero({ data }: { data: PageData }) {
  const { all, story, baseline } = data;
  const hero = data.samples.find((s) => s.hero);
  if (!hero) throw new Error("samples.json needs one file with hero: true");
  const now = oneIn(all.escalation.pct);
  const before = oneIn(story.v1.escalation.pct);

  return (
    <header className={styles.hero}>
      <div className={`wrap ${styles.grid}`}>
        <div className={styles.copy}>
          <h1>Checks a microfinance loan file before an officer does.</h1>
          <p className={styles.what}>
            It reads five scanned documents and the credit bureau record, then routes the file: ready for review, return
            to the field officer, or escalate to a senior reviewer. It never approves or rejects a loan.
          </p>
          <p className={styles.results}>
            {all.routeAccuracy.k} of {all.routeAccuracy.n} test files routed correctly. 1&nbsp;in&nbsp;{now} sent to a
            senior reviewer, down from 1&nbsp;in&nbsp;{before}. About ₹{all.inrMean.toFixed(2)} a file.
            {baseline && (
              <>
                {" "}
                On {baseline.files} files I also checked by hand, I routed {baseline.routeAccuracy.k} correctly and the agent{" "}
                {baseline.agent.routeAccuracy.k}.
              </>
            )}
          </p>
          <div className={styles.actions}>
            <a className="btn btn-primary" href="#try">
              Choose a loan application
            </a>
            <a href="#results">See the results</a>
          </div>
          <p className={`tiny muted ${styles.synthetic}`}>All files are synthetic. No real people or ID numbers.</p>
        </div>

        <HeroFile sample={hero} />
      </div>
    </header>
  );
}

function HeroFile({ sample }: { sample: Sample }) {
  const { replay } = sample;
  const pages = PILE.filter((d) => sample.docs.includes(d));
  // escalations first: they are why a senior reviewer sees the file
  const flags = [...replay.flags].sort((a, b) => Number(b.severity === "escalate") - Number(a.severity === "escalate"));
  return (
    <figure className={styles.desk} aria-label={`Sample file ${sample.fileId} and the agent's decision`}>
      <div className={styles.pile}>
        {pages.map((d, i) => (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            key={d}
            className={styles.page}
            style={{ "--i": i } as React.CSSProperties}
            src={`/samples/${sample.fileId}/${d}.thumb.webp`}
            srcSet={`/samples/${sample.fileId}/${d}.thumb.webp 320w, /samples/${sample.fileId}/${d}.view.webp 1118w`}
            sizes="(min-width: 960px) 240px, 42vw"
            alt={DOC_LABEL[d]}
            fetchPriority={i === pages.length - 1 ? "high" : "auto"}
          />
        ))}
      </div>

      <figcaption className={styles.note} style={{ borderLeftColor: `var(--${replay.route.toLowerCase()})` }}>
        <div className={styles.noteHead}>
          <span className={`stamp stamp-${replay.route} ${styles.stamp}`}>{ROUTE_LABEL[replay.route]}</span>
          <span className="tiny muted">
            {sample.fileId} · {sample.language === "hi" ? "Hindi" : "English"} · {sample.difficulty} scan
          </span>
        </div>
        <ul className={styles.flags}>
          {flags.map((f, i) => {
            const diff = difference(f);
            return (
              <li key={i}>
                <span className={styles.flagTitle}>
                  {FLAG_TITLE[f.code] ?? f.message} <span className={styles.code}>{f.code}</span>
                </span>
                {diff ? (
                  <span className={styles.diff}>
                    <span className="muted">{diff.what}</span>
                    <span className={styles.side}>
                      <mark>{diff.a.value}</mark>
                      <span className={styles.where}>{diff.a.where}</span>
                    </span>
                    <span className={styles.side}>
                      <mark>{diff.b.value}</mark>
                      <span className={styles.where}>{diff.b.where}</span>
                    </span>
                  </span>
                ) : (
                  <span className={styles.line}>{flagLine(f, replay.rules)}</span>
                )}
              </li>
            );
          })}
        </ul>
        <a className="tiny" href="#try" data-open-hero>
          Open this file in full →
        </a>
      </figcaption>
    </figure>
  );
}
