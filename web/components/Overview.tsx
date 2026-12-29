import type { PageData } from "@/lib/data";

import { Hero } from "./Hero";
import styles from "./Overview.module.css";

export function Overview({ data }: { data: PageData }) {
  const { all, story, comparison: cmp } = data;
  const defective = (["RETURN", "ESCALATE"] as const).map((r) => all.confusion[r]);
  const defectiveTotal = defective.reduce((n, row) => n + row.READY + row.RETURN + row.ESCALATE, 0);
  const defectiveReady = defective.reduce((n, row) => n + row.READY, 0);
  const deskew = story.ablation.find((a) => a.arm === "deskew only")!.hardRight;

  const cards = [
    {
      href: "#results",
      figure: `${defectiveReady} of ${defectiveTotal}`,
      title: "files with a defect were marked ready",
      link: "See the results",
    },
    {
      href: "#improved",
      figure: `${story.v1HardPassbooks.right} → ${deskew.k} of ${deskew.n}`,
      title: "hard passbook scans read right, by straightening the page first",
      link: "See how it improved",
    },
    {
      href: "#improved",
      figure: `1/${Math.round(cmp.sonnet.inrMean / cmp.haiku.inrMean)} of the cost`,
      title: `of the larger model, with ${cmp.haiku.routeAccuracy.k} against ${cmp.sonnet.routeAccuracy.k} of ${cmp.files} files routed correctly`,
      link: "Compare the models",
    },
    {
      href: "#how",
      figure: "Code decides",
      title: "The model only reads the pages. RBI and MFIN rules run in code you can audit.",
      link: "See how it works",
    },
  ];

  return (
    <>
      <Hero data={data} />
      <section className={styles.section}>
        <div className="wrap">
          <h2>Highlights</h2>
          <ul className={styles.cards}>
            {cards.map((c) => (
              <li key={c.figure}>
                <a href={c.href} className={styles.card}>
                  <span className={styles.figure}>{c.figure}</span>
                  <span className={styles.title}>{c.title}</span>
                  <span className={styles.link}>{c.link}</span>
                </a>
              </li>
            ))}
          </ul>

          <div className={styles.story}>
            <h2>Why I built it</h2>
            <p>
              This project came to life because of a real problem I faced at work, at my microfinance company: loan files
              have to be checked by hand before anyone can decide on them.
            </p>
            <p>
              A similar system is in use at my company. This public version uses only synthetic data, and every result
              shown here comes from that data. <a href="#about">More about the project</a>
            </p>
          </div>
        </div>
      </section>
    </>
  );
}
