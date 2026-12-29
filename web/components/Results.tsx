import type { PageData } from "@/lib/data";
import { frac, inr, seconds, share } from "@/lib/format";
import { GITHUB } from "@/lib/site";

import { Confusion, RateCell } from "./Charts";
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

export function Results({ data }: { data: PageData }) {
  const { all, exclDev, latency, baseline, failures, calibration } = data;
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

  return (
    <section>
      <div className="wrap">
        <h2>Results</h2>
        <p className="lede">
          {all.files} synthetic borrower files with labelled defects injected on purpose, run through {data.headModel}{" "}
          and scored against the labels.
        </p>

        <div className="grid-2">
          <div>
            <h3>All {all.files} files</h3>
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
              Development files ({data.devFiles.join(", ")}) were used to tune the agent. Prices as of {data.pricing.asOf} at
              ₹{data.pricing.usdInr}/USD; without the batch discount a file costs {inr(all.inrLiveEquivalent)}.
            </p>
            <p className="tiny muted">
              Time per file was measured live on v1, before pages were straightened. Straightening adds a median{" "}
              {latency.deskewPerPage.toFixed(2)} s a page, measured separately; {data.version} itself was not re-timed.
            </p>
          </div>

          <div>
            <h3>Where each file went</h3>
            <Confusion matrix={all.confusion} />
            <p className="tiny muted">
              Rows are the labelled route and columns the agent&apos;s. Coloured cells are correct; outlined cells are wrong
              routes.
            </p>

            {baseline && (
              <>
                <h3>The same {baseline.files} files, checked by hand</h3>
                <div className="table-wrap">
                  <table>
                    <thead>
                      <tr>
                        <th></th>
                        <th className="n">Me, by hand</th>
                        <th className="n">Agent</th>
                      </tr>
                    </thead>
                    <tbody>
                      <tr>
                        <td>Files routed correctly</td>
                        <RateCell r={baseline.routeAccuracy} />
                        <RateCell r={baseline.agent.routeAccuracy} />
                      </tr>
                      <tr>
                        <td>Defects caught</td>
                        <RateCell r={baseline.defectRecall} />
                        <RateCell r={baseline.agent.defectRecall} />
                      </tr>
                      <tr>
                        <td>False flags</td>
                        <td className="n">{baseline.falseFlags}</td>
                        <td className="n">{baseline.agent.falseFlags}</td>
                      </tr>
                      <tr>
                        <td>Median time per file</td>
                        <td className="n">{seconds(baseline.medianSeconds)}</td>
                        <td className="n">{seconds(latency.median)}*</td>
                      </tr>
                    </tbody>
                  </table>
                </div>
                <p className="tiny muted">
                  Indicative only: {baseline.files} files picked at random by scan difficulty, checked once by me. I am not a
                  trained loan officer. This is not time saved, because an officer still reviews every file. *The agent was timed on{" "}
                  {latency.n} other files.
                </p>
              </>
            )}
          </div>
        </div>

        <h3>More detail</h3>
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
          Every number is read from <code>eval/report.json</code> or <code>eval/human_baseline.csv</code> when the page is
          built. Per-file results are in <a href={`${GITHUB}/blob/main/eval/report.md`}>eval/report.md</a>.
        </p>
      </div>
    </section>
  );
}
