"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import type { Sample } from "@/lib/data";
import { ROUTE_LABEL } from "@/lib/format";
import { DOC_LABEL, FLAG_TITLE, difference, fieldLabel, headline, rupees, toView, type RunView } from "@/lib/run";

import { Picker } from "./Picker";
import { TabList } from "./Tabs";
import styles from "./TryIt.module.css";

type Mode = "replay" | "live";
type Status = "loading" | "revealing" | "done";

const STEP_MS = 420;
const LANG = { en: "English", hi: "Hindi" } as Record<string, string>;

export function TryIt({ samples, threshold, model }: { samples: Sample[]; threshold: number; model: string }) {
  const [index, setIndex] = useState(0);
  // the gallery first; picking a file swaps it for that file's decision
  const [open, setOpen] = useState(false);
  const [detail, setDetail] = useState("flags");
  const [mode, setMode] = useState<Mode>("replay");
  const [status, setStatus] = useState<Status>("done");
  const [view, setView] = useState<RunView>(samples[0].replay);
  const [step, setStep] = useState(0);
  const [runKey, setRunKey] = useState(0);
  const [notice, setNotice] = useState<string | null>(null);
  const [liveAvailable, setLiveAvailable] = useState(false);
  const [zoom, setZoom] = useState<string | null>(null);
  const abort = useRef<AbortController | null>(null);
  const opener = useRef<HTMLElement | null>(null);

  const sample = samples[index];
  const docCount = view.docs.length;
  const totalSteps = docCount + 1; // read each document, then the answer

  useEffect(() => {
    fetch("/api/precheck", { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : { live: false }))
      .then((j) => setLiveAvailable(Boolean(j.live)))
      .catch(() => setLiveAvailable(false));
  }, []);

  // the streaming reveal; restarts whenever runKey changes, and is cancelled by the next click
  useEffect(() => {
    if (status !== "revealing") return;
    setStep(0);
    const id = setInterval(() => setStep((s) => s + 1), STEP_MS);
    return () => clearInterval(id);
  }, [runKey, status]);

  useEffect(() => {
    if (status === "revealing" && step >= totalSteps) setStatus("done");
  }, [status, step, totalSteps]);

  const replay = useCallback(
    (i: number, message: string | null = null) => {
      abort.current?.abort();
      setIndex(i);
      setMode("replay");
      setView(samples[i].replay);
      setNotice(message);
      setStatus("revealing");
      setRunKey((k) => k + 1);
    },
    [samples],
  );

  const runLive = useCallback(async () => {
    abort.current?.abort();
    const ctrl = new AbortController();
    abort.current = ctrl;
    const i = index;
    setMode("live");
    setNotice(null);
    setStatus("loading");
    try {
      const res = await fetch("/api/precheck", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ file_id: samples[i].fileId }),
        signal: ctrl.signal,
      });
      const body = await res.json().catch(() => ({}));
      if (ctrl.signal.aborted) return;
      if (!res.ok) throw new Error(body.error ?? "The live run failed; showing the saved run instead.");
      setView(toView(body));
      setStatus("revealing");
      setRunKey((k) => k + 1);
    } catch (err) {
      if (ctrl.signal.aborted) return;
      const msg = err instanceof Error && err.message ? err.message : "The live run failed.";
      replay(i, `${msg.replace(/;? ?showing the saved run instead\.?$/, "")}. Showing the saved run instead.`);
    }
  }, [index, samples, replay]);

  useEffect(() => () => abort.current?.abort(), []);

  const heading = useRef<HTMLHeadingElement>(null);
  const pick = useCallback(
    (i: number) => {
      setOpen(true);
      setDetail("flags");
      replay(i);
      window.scrollTo({ top: 0, behavior: "instant" });
      requestAnimationFrame(() => heading.current?.focus({ preventScroll: true }));
    },
    [replay],
  );
  const backToGallery = () => {
    abort.current?.abort();
    setOpen(false);
    // return to the card the visitor came from
    requestAnimationFrame(() => {
      const card = document.querySelector<HTMLElement>(`button[data-file="${samples[index].fileId}"]`);
      card?.focus();
    });
  };

  // the hero's "open this file" link lands here with the hero file selected
  useEffect(() => {
    const onClick = (e: MouseEvent) => {
      if (!(e.target as HTMLElement).closest("a[data-open-hero]")) return;
      const h = samples.findIndex((s) => s.hero);
      if (h >= 0) pick(h);
    };
    document.addEventListener("click", onClick);
    return () => document.removeEventListener("click", onClick);
  }, [samples, pick]);

  // lightbox: Esc closes, focus returns to the thumbnail, the page behind doesn't scroll
  const openZoom = (doc: string, el: HTMLElement) => {
    opener.current = el;
    setZoom(doc);
  };
  const closeZoom = useCallback(() => {
    setZoom(null);
    opener.current?.focus();
  }, []);
  useEffect(() => {
    if (!zoom) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && closeZoom();
    document.addEventListener("keydown", onKey);
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    return () => {
      document.removeEventListener("keydown", onKey);
      document.body.style.overflow = overflow;
    };
  }, [zoom, closeZoom]);

  const shown = (n: number) => status === "done" || (status === "revealing" && step > n);
  const answered = shown(docCount);
  const lowConf = (c: number | null) => c !== null && c < threshold;
  const flagged = new Set(view.flags.map((f) => f.code));
  const meta = (s: Sample) => `${LANG[s.language] ?? s.language} · ${s.difficulty}`;
  const fieldCount = view.docs.reduce((n, d) => n + d.fields.length, 0);

  if (!open)
    return (
      <section className={styles.section}>
        <div className="wrap">
          <h2>Choose a loan application</h2>
          <p className="lede">
            Pick a file and see how the agent checks it. Each one shows the saved {model} run from the evaluation. All the
            borrowers are synthetic, and nothing can be uploaded.
          </p>
          <Picker samples={samples} onPick={pick} />
        </div>
      </section>
    );

  return (
    <section className={styles.section}>
      <div className="wrap">
        <div className={styles.nav}>
          <button type="button" className={styles.back} onClick={backToGallery}>
            ← All applications
          </button>
          <button type="button" className={styles.back} onClick={() => pick((index + 1) % samples.length)}>
            Next application →
          </button>
        </div>
        <div>
          <div className={styles.decision}>
            <div className={styles.head}>
              <div>
                <h2 ref={heading} tabIndex={-1} className={styles.fileTitle}>
                  {sample.name}, {rupees(sample.proposed.amount)} loan
                </h2>
                <div className="small muted">
                  {sample.label} · {sample.fileId} · {meta(sample)} scan ·{" "}
                  {mode === "replay" ? "replay of the saved run" : status === "loading" ? "running live…" : "live run"}
                </div>
              </div>
              <div className={styles.buttons}>
                <button className="btn" onClick={() => replay(index)} disabled={status === "loading"}>
                  Replay
                </button>
                {liveAvailable && sample.live && (
                  <button className="btn btn-primary" onClick={runLive} disabled={status === "loading"}>
                    Run live
                  </button>
                )}
              </div>
            </div>
            {notice && <p className={styles.notice}>{notice}</p>}

            {/* 1. the answer: route, why, and what goes to whom */}
            <div className={styles.answer} aria-live="polite">
              {status === "loading" ? (
                <ol className={styles.progress}>
                  {view.docs.map((d) => (
                    <li key={d.docType}>
                      <span className={styles.spinner} aria-hidden /> Reading the {d.label.toLowerCase()}…
                    </li>
                  ))}
                </ol>
              ) : !answered ? (
                <ol className={styles.progress}>
                  {view.docs.map((d, i) => (
                    <li key={d.docType} className={shown(i) ? styles.doneItem : ""}>
                      {shown(i) ? "✓" : <span className={styles.spinner} aria-hidden />}{" "}
                      {d.missing ? `${d.label}: not in the file` : `Read the ${d.label.toLowerCase()}`}
                    </li>
                  ))}
                </ol>
              ) : (
                <>
                  <div className={styles.verdict}>
                    <span className={`stamp stamp-${view.route} ${styles.bigStamp} ${status === "revealing" ? styles.landed : ""}`}>
                      {ROUTE_LABEL[view.route]}
                    </span>
                    <p className={styles.reason}>{headline(view)}</p>
                  </div>
                  <p className={`tiny muted ${styles.truth}`}>
                    Ground truth: {ROUTE_LABEL[sample.expected].toLowerCase()}{" "}
                    {view.route === sample.expected ? "✓ matches" : "✕ does not match"}. Injected defects:{" "}
                    {sample.expectedDefects.length
                      ? sample.expectedDefects.map((d) => `${d.code}${flagged.has(d.code) ? " ✓" : " ✕"} (${d.note})`).join("; ")
                      : sample.d2vTrap
                        ? "none; the name differs by a legitimate variant and must not be flagged"
                        : "none"}
                  </p>
                  {sample.failures.length > 0 && mode === "replay" && (
                    <div className={styles.aside}>
                      <strong>Why the agent got this wrong</strong>
                      <ul>
                        {sample.failures.map((f, i) => (
                          <li key={i}>
                            {f.kind.replace("_", " ")} {f.code}: {f.cause}. {f.evidence}
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}
                  {view.needsHuman.length > 0 && (
                    <div className={styles.aside}>
                      <strong>For the senior reviewer</strong>
                      <ul>
                        {view.needsHuman.map((n, i) => (
                          <li key={i}>{n}</li>
                        ))}
                      </ul>
                    </div>
                  )}
                  <OfficerNote notes={view.notes} />
                </>
              )}
            </div>

            {/* 2. the scans */}
            <div className={styles.pages} aria-label="Scanned pages">
              {sample.docs.map((d) => (
                <button
                  key={d}
                  className={styles.thumb}
                  onClick={(e) => openZoom(d, e.currentTarget)}
                  aria-label={`Open the ${(DOC_LABEL[d] ?? d).toLowerCase()} full size`}
                >
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={`/samples/${sample.fileId}/${d}.thumb.webp`} alt="" loading="lazy" />
                  <span>{DOC_LABEL[d] ?? d}</span>
                </button>
              ))}
              {view.docs
                .filter((d) => !sample.docs.includes(d.docType))
                .map((d) => (
                  <div key={d.docType} className={`${styles.thumb} ${styles.thumbMissing}`}>
                    <div className={styles.missingBox}>Not in file</div>
                    <span>{d.label}</span>
                  </div>
                ))}
            </div>

            {/* 3. the detail, one tab at a time */}
            {answered && (
              <TabList
                className={styles.detailTabs}
                label="Details of the decision"
                active={detail}
                onSelect={setDetail}
                tabs={[
                  { id: "flags", label: `Flags (${view.flags.length})` },
                  { id: "rules", label: "Rules" },
                  { id: "read", label: "What the agent read" },
                ]}
              />
            )}
            {answered && detail === "flags" && (
              <div className={styles.block} id="panel-flags" role="tabpanel" aria-labelledby="tab-flags">
                {view.flags.length === 0 && <p className="small muted">No flags raised.</p>}
                {view.flags.map((f, i) => {
                  const diff = difference(f);
                  return (
                    <div key={i} className={`${styles.flag} ${styles[`sev_${f.severity}`] ?? ""}`}>
                      <div className={styles.flagHead}>
                        <strong>{FLAG_TITLE[f.code] ?? f.code}</strong>
                        <span className="tiny muted">
                          {f.code} · rule {f.ruleId} · sends the file to {f.severity}
                        </span>
                      </div>
                      {diff && (
                        <div className={styles.diff}>
                          <span className="muted">{diff.what}</span>
                          <span className={styles.side}>
                            <mark>{diff.a.value}</mark>
                            <span className={styles.where}>{diff.a.where}</span>
                          </span>
                          <span className={styles.side}>
                            <mark>{diff.b.value}</mark>
                            <span className={styles.where}>{diff.b.where}</span>
                          </span>
                        </div>
                      )}
                      <p className={styles.flagMsg}>{f.message}</p>
                      {diff && f.ruleId === "X-ADDR" ? (
                        <p className="tiny muted">Both full addresses are under &ldquo;What the agent read&rdquo;.</p>
                      ) : f.evidence.length > 0 && (
                        <ul className={styles.evidence}>
                          {f.evidence.map((e, j) => (
                            <li key={j}>
                              <span className={styles.evDoc}>{e.doc}</span>, {fieldLabel(e.field)}: <strong>{e.value}</strong>
                              {e.detail && <span className="muted"> ({e.detail})</span>}
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  );
                })}
              </div>
            )}

            {/* 4. rules */}
            {answered && detail === "rules" && (
              <div className={styles.block} id="panel-rules" role="tabpanel" aria-labelledby="tab-rules">
                <p className="small muted">Computed in code from the values the agent read and the credit bureau record.</p>
                <table className={styles.rules}>
                  <tbody>
                    {view.rules.map((r) => (
                      <tr key={r.ruleId}>
                        <th scope="row">{r.ruleId}</th>
                        <td>
                          <span className={r.passed === false ? styles.fail : r.passed ? styles.pass : "muted"}>
                            {r.passed === false ? "✕ breach" : r.passed ? "✓ pass" : "– not evaluated"}
                          </span>
                        </td>
                        <td>
                          {r.computed} <span className="muted">({r.threshold})</span>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {/* 5. what the agent read */}
            {answered && detail === "read" && (
              <div className={`${styles.block} ${styles.read}`} id="panel-read" role="tabpanel" aria-labelledby="tab-read">
                <p className="small muted">{fieldCount} fields from the scans, plus the credit bureau record.</p>
                <p className={styles.confHelp}>
                  <span className={styles.confBar} aria-hidden>
                    <span style={{ width: "88%" }} />
                    <i style={{ left: `${threshold * 100}%` }} />
                  </span>{" "}
                  Each bar is the model&apos;s own confidence in the value it read, from 0 to 1. The tick marks the{" "}
                  {threshold} threshold: a required field below it sends the file to a person.
                </p>

                <div className={styles.bureau}>
                  <h5>Credit bureau record <span className="muted">(structured data; the model never reads it)</span></h5>
                  <ul className={styles.loans}>
                    {sample.bureau.length === 0 && <li className="muted">No existing loans on the bureau report.</li>}
                    {sample.bureau.map((l, i) => (
                      <li key={i}>
                        <span>
                          Loan {i + 1}: {l.lender} <span className="muted">· {l.type}</span>
                        </span>
                        <span>
                          {rupees(l.outstanding)} outstanding · {rupees(l.instalment)} {l.frequency}
                        </span>
                      </li>
                    ))}
                    <li>
                      <span>
                        <strong>Proposed loan</strong> <span className="muted">· this lender</span>
                      </span>
                      <span>
                        {rupees(sample.proposed.amount)} · {rupees(sample.proposed.instalment)} {sample.proposed.frequency}
                      </span>
                    </li>
                  </ul>
                </div>

                <div className={styles.docs}>
                  {view.docs.map((d) => (
                    <div key={d.docType} className={styles.doc}>
                      <h5>{d.label}</h5>
                      {d.missing ? (
                        <div className="small muted">Not in the file.</div>
                      ) : d.error ? (
                        <div className="small">Extraction error: {d.error}</div>
                      ) : (
                        <dl className={styles.fields}>
                          {d.fields.map((f) => (
                            <div key={f.name} className={`${styles.field} ${lowConf(f.confidence) ? styles.low : ""}`}>
                              <dt>{f.label}</dt>
                              <dd>
                                <span className={styles.fieldValue}>{f.value}</span>
                                {f.confidence !== null && (
                                  <span
                                    className={styles.conf}
                                    title={`model confidence ${f.confidence.toFixed(2)}; threshold ${threshold}`}
                                  >
                                    <span className={styles.confBar} aria-hidden>
                                      <span style={{ width: `${f.confidence * 100}%` }} />
                                      <i style={{ left: `${threshold * 100}%` }} />
                                    </span>
                                    {f.confidence.toFixed(2)}
                                    {lowConf(f.confidence) && " below threshold"}
                                  </span>
                                )}
                              </dd>
                            </div>
                          ))}
                        </dl>
                      )}
                      {d.observations.length > 0 && (
                        <ul className={styles.obs}>
                          {d.observations.map((o, i) => (
                            <li key={i}>Noted: {o}</li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ))}
                </div>
              </div>
            )}

            {!liveAvailable && <p className="tiny muted">Live mode is off right now, so replays show the saved evaluation runs.</p>}
            <p className="tiny muted">
              {view.model} · {view.preprocess ?? "no preprocessing"}
              {view.costInr !== null && ` · ${rupees(view.costInr)}${view.batch ? " (batch)" : ""}`}
              {view.latencyS !== null && ` · ${view.latencyS.toFixed(1)} s`}
            </p>
          </div>
        </div>
      </div>

      {zoom && (
        <div
          className={styles.lightbox}
          role="dialog"
          aria-modal="true"
          aria-label={`${DOC_LABEL[zoom] ?? zoom}, full size`}
          onClick={(e) => e.target === e.currentTarget && closeZoom()}
        >
          <button className={`btn ${styles.close}`} onClick={closeZoom} autoFocus>
            Close <span className="tiny muted">(Esc)</span>
          </button>
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={`/samples/${sample.fileId}/${zoom}.view.webp`} alt={`${DOC_LABEL[zoom] ?? zoom}, scanned page`} />
        </div>
      )}
    </section>
  );
}

function OfficerNote({ notes }: { notes: RunView["notes"] }) {
  if (notes.length === 0) return <p className="small muted">Nothing to send back to the field officer.</p>;
  return (
    <div className={styles.note}>
      <strong>Note for the field officer</strong>
      <div className={styles.noteCols}>
        <div lang="en">
          <div className="tiny muted">English</div>
          <ul>
            {notes.map((n, i) => (
              <li key={i}>{n.en}</li>
            ))}
          </ul>
        </div>
        <div lang="hi">
          <div className="tiny muted">हिन्दी</div>
          <ul>
            {notes.map((n, i) => (
              <li key={i}>{n.hi}</li>
            ))}
          </ul>
        </div>
      </div>
    </div>
  );
}
