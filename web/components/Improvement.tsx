import type { PageData } from "@/lib/data";
import { frac, inr } from "@/lib/format";

import { Bars, ModelScatter, RateCell, VersionSteps, type Tone } from "./Charts";
import styles from "./Results.module.css";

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

const oneIn = (pct: number | null) => (pct ? Math.round(100 / pct) : null);

export function Improvement({ data }: { data: PageData }) {
  const { all, comparison: cmp, versions, story } = data;
  const hard = (arm: string) => story.ablation.find((a) => a.arm === arm)!;
  const gapBefore = story.gapV1.sonnet.k - story.gapV1.haiku.k;
  const gapNow = cmp.sonnet.routeAccuracy.k - cmp.haiku.routeAccuracy.k;
  const closedMost = gapBefore > 0 && gapBefore - gapNow > gapBefore / 2;
  const costRatio = Math.round(cmp.sonnet.inrMean / cmp.haiku.inrMean);

  return (
    <section>
      <div className="wrap">
        <h2>How it improved</h2>
        <p className="lede">
          The first version sent too many files to a senior reviewer. Finding out why mattered more than changing the
          prompt or paying for a bigger model.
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
            <h3>Straightening fixed it; more pixels didn&apos;t</h3>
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
      </div>
    </section>
  );
}
