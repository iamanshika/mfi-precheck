import type { PageData } from "@/lib/data";
import { frac, inr, seconds, share } from "@/lib/format";
import { GITHUB } from "@/lib/site";

import { Bars, Confusion, ModelScatter, RateCell, VersionSteps, type Tone } from "./Charts";
import styles from "./Results.module.css";

const DEFECT_NAME: Record<string, string> = {
  D1: "Required document missing",
  D2: "Material name mismatch",
  D3: "DOB mismatch or age outside policy",
  D4: "Income above cap (R1)",
  D5: "Repayments above limit (R2)",
  D6: "Too many lenders (R3)",
  D7: "Indebtedness above cap (R4)",
  D8: "Income vs passbook (P2)",
  D9: "Signature missing",
  D10: "Possible alteration",
  D11: "Address mismatch",
};

const ARM_LABEL: Record<string, string> = {
  "v1 Haiku": "As scanned (v1)",
  "high-res only": "More pixels",
  "deskew only": "Straightened",
  "high-res + deskew": "Both",
};

const TONES: Record<string, Tone> = {
  "Route accuracy": "ready",
  "Defect recall": "ready",
  "Escalation rate": "escalate",
  "Low-confidence-only escalations": "escalate",
  "Clean files not routed READY": "escalate",
};

const LIMITS = [
  "Real phone photos. The synthetic skew is a flat rotation; real photos add perspective, curled pages and uneven focus, which straightening does not correct.",
  "Languages beyond Hindi and English. Most of the microfinance portfolio is in East and South India, so Tamil, Bengali and Odia matter more at scale.",
  "Real paperwork. Every file comes from one generator with a fixed vocabulary and layouts, not from a lender.",
  "Identity checks. Aadhaar eKYC and face match stay with the lender; the agent only prompts a person to look.",
  "Loan-system integration. Files would need to arrive in a queue from the loan origination system, with results flowing back.",
  "Data hosting approval. Sending borrower documents to an overseas API needs a data processing agreement and masked Aadhaar numbers under the DPDP Act and RBI outsourcing rules, and may need in-country hosting.",
  "A measured human baseline. Time per file against an officer checking by hand is still to be recorded.",
];

const oneIn = (pct: number | null) => (pct ? Math.round(100 / pct) : null);

export function Results({ data }: { data: PageData }) {
  const { all, exclDev, latency, baseline, comparison: cmp, versions, failures, calibration, story } = data;
  const rows: [string, (h: typeof all) => React.ReactNode][] = [
    ["Files routed correctly", (h) => <RateCell r={h.routeAccuracy} />],
    ["Defects caught (recall)", (h) => <RateCell r={h.defectRecall} />],
    ["Returned files that truly needed it", (h) => <RateCell r={h.returnPrecision} />],
    ["Clean files with any false flag", (h) => <RateCell r={h.cleanAnyFlag} />],
    ["Clean files held back unnecessarily", (h) => <RateCell r={h.cleanNotReady} />],
    ["Name-variant traps falsely flagged", (h) => <RateCell r={h.d2vFalse} />],
    ["Sent to a senior reviewer", (h) => <RateCell r={h.escalation} />],
    ["…for low confidence alone", (h) => <RateCell r={h.escalationLowConf} />],
    ["₹ per file, batch mean (p90)", (h) => <td className="n">{inr(h.inrMean)} ({inr(h.inrP90)})</td>],
  ];

  const hard = (arm: string) => story.ablation.find((a) => a.arm === arm)!;
  const gapBefore = story.gapV1.sonnet.k - story.gapV1.haiku.k;
  const gapNow = cmp.sonnet.routeAccuracy.k - cmp.haiku.routeAccuracy.k;
  const closedMost = gapBefore > 0 && gapBefore - gapNow > gapBefore / 2;
  const costRatio = Math.round(cmp.sonnet.inrMean / cmp.haiku.inrMean);

  return (
    <section id="results">
      <div className="wrap">
        <h2>How it was tested</h2>
        <p className="lede">
          {all.files} synthetic borrower files with labelled defects injected on purpose, run through {data.headModel}{" "}
          and scored against the labels. This is how the agent got from its first version to {data.version}. Every number
          is read from <code>eval/report.json</code> when the page is built.
        </p>

        <ol className={styles.steps}>
          <li className={styles.step}>
            <h3>v1 was safe, but escalated 1 in {oneIn(story.v1.escalation.pct)} files</h3>
            <p>
              Every file it returned truly needed returning ({frac(story.v1.returnPrecision)}), so it never sent a field
              officer back for nothing. But it sent {frac(story.v1.escalation)} files to a senior reviewer and routed{" "}
              {frac(story.v1.routeAccuracy)} correctly. {story.v1.lowConfOnly.k} of those escalations were for low
              confidence alone.
            </p>
          </li>

          <li className={styles.step}>
            <h3>The cause: tilted passbooks misaligned the rows</h3>
            <p>
              On hard scans, v1 read {story.v1HardPassbooks.right} of {story.v1HardPassbooks.passbooks} passbooks right.
              In {story.v1HardPassbooks.rowShift} of them, a slight tilt had shifted the dates one row against the amounts:
              moved back by one row, the figures came out exactly right.{" "}
              {story.v1HardPassbooks.wrongUnflagged === 0
                ? "The running-balance check in code or the model's own low confidence held back every misread, so those files escalated instead of passing with wrong numbers."
                : `${story.v1HardPassbooks.wrongUnflagged} misread passbooks passed unflagged.`}
            </p>
          </li>

          <li className={styles.step}>
            <h3>Ablation: straightening fixed it, more pixels didn&apos;t</h3>
            <p>Hard-scan passbooks read right, with each change tried on its own:</p>
            <Bars
              rows={story.ablation.map((a) => ({ label: ARM_LABEL[a.arm] ?? a.arm, rate: a.hardRight }))}
              highlight={ARM_LABEL["deskew only"]}
            />
            <p className="small muted">
              Re-deciding the {hard("deskew only").routed.n} medium and hard files with each passbook arm:{" "}
              {story.ablation.map((a) => `${(ARM_LABEL[a.arm] ?? a.arm).toLowerCase()} ${frac(a.routed)}`).join(", ")}{" "}
              routed correctly. Higher resolution adds cost without fixing the drift.
            </p>
          </li>

          <li className={styles.step}>
            <h3>v2 and v2.1</h3>
            <p>
              v2 straightened every page before extraction. Re-reading the pages that got worse showed that straightening
              softened handwriting on some forms, so v2.1 straightens only the passbook. Prompt, model and rules stayed the
              same throughout, on the same {all.files} files.
            </p>
            <VersionSteps metrics={versions.metrics} tones={TONES} />
            <p className="small muted">
              ₹ per file (batch): {versions.inr.map((v) => `${v.version} ${inr(v.value, 3)}`).join(" · ")}. v2 → v2.1
              fixed some files and broke others, with the same share routed correctly.
            </p>

            {baseline && (
              <>
                <h4 className={styles.sub}>Against a person checking by hand</h4>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th></th>
                        <th className="n">Agent</th>
                        <th className="n">Human (n={baseline.files})</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td>Median time per file</td>
                        <td className="n">{seconds(latency.median)}</td>
                        <td className="n">{seconds(baseline.medianSeconds)}</td>
                      </tr>
                      <tr>
                        <td>Files routed correctly</td>
                        <RateCell r={all.routeAccuracy} />
                        <RateCell r={baseline.routeAccuracy} />
                      </tr>
                      <tr>
                        <td>Defects caught</td>
                        <RateCell r={all.defectRecall} />
                        <RateCell r={baseline.defectRecall} />
                      </tr>
                    </tbody>
                  </table>
                </div>
                <p className="tiny muted">The human baseline is self-measured on a small sample, so treat it as indicative only.</p>
              </>
            )}

            <div className="grid-2">
              <div>
                <h4 className={styles.sub}>{data.version} results</h4>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th></th>
                        <th className="n">All {all.files}</th>
                        <th className="n">Excl. dev ({exclDev.files})</th>
                      </tr>
                    </thead>
                    <tbody>
                      {rows.map(([label, cell]) => (
                        <tr key={label}>
                          <td>{label}</td>
                          {cell(all)}
                          {cell(exclDev)}
                        </tr>
                      ))}
                      <tr>
                        <td>Time per file, live (median / p90)</td>
                        <td className="n" colSpan={2}>
                          {seconds(latency.median)} / {seconds(latency.p90)} <span className="muted tiny">n={latency.n}</span>
                        </td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <p className="tiny muted">
                  Development files ({data.devFiles.join(", ")}) were used to tune the agent. Prices as of {data.pricing.asOf}{" "}
                  at ₹{data.pricing.usdInr}/USD; without the batch discount a file costs {inr(all.inrLiveEquivalent)}.
                </p>
                <p className="tiny muted">
                  Time per file was measured live on v1, before pages were straightened. Straightening adds a median{" "}
                  {latency.deskewPerPage.toFixed(2)} s a page, measured separately; {data.version} itself was not re-timed.
                </p>
              </div>
              <div>
                <h4 className={styles.sub}>Where each file went</h4>
                <Confusion matrix={all.confusion} />
                <p className="tiny muted">
                  Rows are the labelled route and columns the agent&apos;s. Coloured cells are correct; outlined cells are
                  wrong routes.
                </p>
              </div>
            </div>
          </li>

          <li className={styles.step}>
            <h3>
              Haiku vs Sonnet: fixing the input {closedMost ? "closed most of the gap" : "narrowed the gap"} at 1/
              {costRatio} of the cost
            </h3>
            <p>
              On the same {cmp.files} files, Sonnet routed {gapBefore} more files correctly than Haiku in v1 (
              {frac(story.gapV1.sonnet)} vs {frac(story.gapV1.haiku)}). With the input fixed the gap is {gapNow} (
              {frac(cmp.sonnet.routeAccuracy)} vs {frac(cmp.haiku.routeAccuracy)}), while Haiku costs{" "}
              {inr(cmp.haiku.inrMean, 3)} a file against Sonnet&apos;s {inr(cmp.sonnet.inrMean, 3)}. Haiku stays the
              default, and the confidence threshold sends the files it is unsure of to a person.
            </p>
            <div className="grid-2">
              <ModelScatter points={[cmp.haiku, cmp.sonnet]} />
              <div>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th>Same {cmp.files} files</th>
                        <th className="n">{cmp.haiku.model.replace(/^claude-/, "")}</th>
                        <th className="n">{cmp.sonnet.model.replace(/^claude-/, "")}</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td>Routed correctly</td>
                        <RateCell r={cmp.haiku.routeAccuracy} />
                        <RateCell r={cmp.sonnet.routeAccuracy} />
                      </tr>
                      <tr>
                        <td>Defects caught</td>
                        <RateCell r={cmp.haiku.defectRecall} />
                        <RateCell r={cmp.sonnet.defectRecall} />
                      </tr>
                      <tr>
                        <td>Sent to a senior reviewer</td>
                        <RateCell r={cmp.haiku.escalation} />
                        <RateCell r={cmp.sonnet.escalation} />
                      </tr>
                      <tr>
                        <td>Clean files held back unnecessarily</td>
                        <RateCell r={cmp.haiku.cleanNotReady} />
                        <RateCell r={cmp.sonnet.cleanNotReady} />
                      </tr>
                      <tr>
                        <td>₹ per file (batch)</td>
                        <td className="n">{inr(cmp.haiku.inrMean, 3)}</td>
                        <td className="n">{inr(cmp.sonnet.inrMean, 3)}</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <p className="tiny muted">
                  Not a strict like-for-like: Haiku ran with <code>{cmp.haiku.preprocess}</code>, Sonnet with{" "}
                  <code>{cmp.sonnet.preprocess}</code>.
                </p>
              </div>
            </div>
          </li>
        </ol>

        <h3>What it doesn&apos;t do yet</h3>
        <ul className={styles.limits}>
          {LIMITS.map((l) => {
            const [head, ...rest] = l.split(". ");
            return (
              <li key={head}>
                <strong>{head}.</strong> {rest.join(". ")}
              </li>
            );
          })}
        </ul>

        <h3>The full numbers</h3>
        <details>
          <summary>Every defect type: recall and precision</summary>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Defect</th>
                  <th className="n">Recall</th>
                  <th className="n">Precision</th>
                </tr>
              </thead>
              <tbody>
                {all.perDefect.map((d) => (
                  <tr key={d.code}>
                    <td>
                      <strong>{d.code}</strong> {DEFECT_NAME[d.code] ?? ""}
                    </td>
                    <RateCell r={d.recall} />
                    <RateCell r={d.precision} />
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>

        <details>
          <summary>Failure analysis: every wrong call, grouped by cause</summary>
          <p className="small">
            {Object.entries(failures.counts)
              .map(([k, v]) => `${v} ${k.replace(/_/g, " ")}${v === 1 ? "" : "s"}`)
              .join(", ")}{" "}
            across {all.files} files.
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Cause</th>
                  <th className="n">Items</th>
                  <th className="n">Wrong routes</th>
                  <th>Example</th>
                </tr>
              </thead>
              <tbody>
                {failures.causes.map((c) => (
                  <tr key={c.label}>
                    <td>{c.label}</td>
                    <td className="n">{c.items}</td>
                    <td className="n">{c.wrongRoutes}</td>
                    <td className="small">{c.example ?? "–"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Language / scan difficulty</th>
                  <th className="n">Files</th>
                  <th className="n">Wrong routes</th>
                  <th className="n">Misread fields</th>
                </tr>
              </thead>
              <tbody>
                {failures.cross.map((r) => (
                  <tr key={r.group}>
                    <td>{r.group}</td>
                    <td className="n">{r.files}</td>
                    <td className="n">{r.wrongRoutes}</td>
                    <td className="n">
                      {r.misread.k}/{r.misread.n}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>

        <details>
          <summary>Confidence calibration: why the threshold is {calibration.kept}</summary>
          <p className="small">
            The model&apos;s self-reported confidence isn&apos;t taken at face value. Each extracted field was checked
            against ground truth ({frac(calibration.fields)} right overall) and bucketed by confidence:
          </p>
          <div className="table-wrap">
            <table>
              <thead>
                <tr>
                  <th>Confidence</th>
                  <th className="n">Fields</th>
                  <th className="n">Accuracy</th>
                </tr>
              </thead>
              <tbody>
                {calibration.buckets.map((b) => (
                  <tr key={b.bucket}>
                    <td>{b.bucket}</td>
                    <td className="n">{b.n}</td>
                    <td className="n">{b.accuracy === null ? "–" : share(b.accuracy)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {(() => {
            const kept = calibration.tradeoff.find((t) => t.threshold === calibration.kept);
            const pick = calibration.tradeoff.find((t) => t.threshold === calibration.rulePick);
            return (
              <p className="small">
                The threshold stays at <strong>{calibration.kept}</strong>. The cumulative rule (at least{" "}
                {share(calibration.target)} accuracy at or above the threshold) picks {calibration.rulePick}, but the top
                bucket carries that average while the buckets below it are less accurate.
                {kept && pick && (
                  <>
                    {" "}
                    At {pick.threshold}: {share(pick.escalation)} escalated, {pick.silentErrors} wrong fields pass
                    unflagged. At {kept.threshold}: {share(kept.escalation)} escalated, {kept.silentErrors} wrong fields
                    pass unflagged.
                  </>
                )}
              </p>
            );
          })()}
        </details>
        <p className="small muted" style={{ marginTop: 16 }}>
          Per-file results and the options that were tried and not shipped are in{" "}
          <a href={`${GITHUB}/blob/main/eval/report.md`}>eval/report.md</a>.
        </p>
      </div>
    </section>
  );
}
