// Inline-SVG charts, server-rendered. Hover detail is in <title> tooltips; every chart sits next to
// a table or sentence carrying the same numbers. Colour follows the route a metric is about.
import type { ModelPoint, Rate, VersionMetric } from "@/lib/data";
import { frac, inr, pct } from "@/lib/format";

import styles from "./Charts.module.css";

export type Tone = "ready" | "return" | "escalate" | "ink";

export function ModelScatter({ points }: { points: ModelPoint[] }) {
  // a narrow viewBox keeps the text legible when the chart shrinks to phone width
  const W = 380;
  const H = 250;
  const m = { t: 24, r: 16, b: 44, l: 50 };
  const xs = points.map((p) => p.inrMean);
  const ys = points.map((p) => p.routeAccuracy.pct ?? 0);
  const x0 = Math.log10(Math.min(...xs) / 2);
  const x1 = Math.log10(Math.max(...xs) * 2);
  const y0 = Math.max(0, Math.floor((Math.min(...ys) - 5) / 5) * 5);
  const y1 = 100;
  const sx = (v: number) => m.l + ((Math.log10(v) - x0) / (x1 - x0)) * (W - m.l - m.r);
  const sy = (v: number) => H - m.b - ((v - y0) / (y1 - y0)) * (H - m.t - m.b);
  const xticks: number[] = [];
  for (let e = Math.floor(x0); e <= Math.ceil(x1); e++)
    for (const k of [1, 2, 5]) {
      const v = k * 10 ** e;
      if (Math.log10(v) >= x0 && Math.log10(v) <= x1) xticks.push(v);
    }
  const yticks: number[] = [];
  for (let v = y0; v <= y1; v += 5) yticks.push(v);
  const marks = [styles.markInk, styles.markMuted];

  return (
    <figure className={styles.figure}>
      <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label="Route accuracy against cost per file, Haiku and Sonnet">
        {yticks.map((v) => (
          <g key={v}>
            <line x1={m.l} x2={W - m.r} y1={sy(v)} y2={sy(v)} className={styles.grid} />
            <text x={m.l - 8} y={sy(v)} className={styles.tick} textAnchor="end" dominantBaseline="middle">
              {v}%
            </text>
          </g>
        ))}
        {xticks.map((v) => (
          <text key={v} x={sx(v)} y={H - m.b + 18} className={styles.tick} textAnchor="middle">
            ₹{v < 1 ? v.toFixed(1) : v}
          </text>
        ))}
        <line x1={m.l} x2={W - m.r} y1={H - m.b} y2={H - m.b} className={styles.axis} />
        <text x={(m.l + W - m.r) / 2} y={H - 6} className={styles.axisLabel} textAnchor="middle">
          ₹ per file, batch (log scale)
        </text>
        <text x={12} y={(m.t + H - m.b) / 2} className={styles.axisLabel} textAnchor="middle" transform={`rotate(-90 12 ${(m.t + H - m.b) / 2})`}>
          Files routed correctly
        </text>
        {points.map((p, i) => {
          const cx = sx(p.inrMean);
          const cy = sy(p.routeAccuracy.pct ?? 0);
          const right = cx < W / 2;
          return (
            <g key={p.model}>
              <title>{`${p.model}: ${frac(p.routeAccuracy)} routed right (${pct(p.routeAccuracy)}), ${inr(p.inrMean, 3)} per file`}</title>
              <circle cx={cx} cy={cy} r={14} fill="transparent" />
              <circle cx={cx} cy={cy} r={6} className={marks[i]} />
              <text x={right ? cx + 12 : cx - 12} y={cy - 12} textAnchor={right ? "start" : "end"} className={styles.label}>
                {p.model.replace(/^claude-/, "")}
              </text>
              <text x={right ? cx + 12 : cx - 12} y={cy + 4} textAnchor={right ? "start" : "end"} className={styles.sublabel}>
                {frac(p.routeAccuracy)} · {inr(p.inrMean)}
              </text>
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

export function VersionSteps({ metrics, tones }: { metrics: VersionMetric[]; tones: Record<string, Tone> }) {
  const W = 240;
  const H = 140;
  const m = { t: 24, r: 22, b: 26, l: 22 };
  return (
    <div className={styles.multiples}>
      {metrics.map((metric) => {
        const n = metric.values.length;
        const sx = (i: number) => m.l + (i / (n - 1)) * (W - m.l - m.r);
        const sy = (v: number) => H - m.b - (v / 100) * (H - m.t - m.b);
        const pts = metric.values.map((v, i) => [sx(i), sy(v.rate.pct ?? 0)] as const);
        const tone = styles[`tone_${tones[metric.label] ?? "ink"}`];
        return (
          <figure key={metric.label} className={`${styles.mini} ${tone}`}>
            <figcaption>
              {metric.display} <span className="muted">({metric.higherIsBetter ? "higher" : "lower"} is better)</span>
            </figcaption>
            <svg viewBox={`0 0 ${W} ${H}`} role="img" aria-label={`${metric.display} by agent version`}>
              {[0, 50, 100].map((v) => (
                <line key={v} x1={m.l} x2={W - m.r} y1={sy(v)} y2={sy(v)} className={v === 0 ? styles.axis : styles.grid} />
              ))}
              <polyline points={pts.map((p) => p.join(",")).join(" ")} className={styles.line} />
              {metric.values.map((v, i) => (
                <g key={v.version}>
                  <title>{`${v.version}: ${frac(v.rate)} = ${pct(v.rate)}`}</title>
                  <circle cx={pts[i][0]} cy={pts[i][1]} r={12} fill="transparent" />
                  <circle cx={pts[i][0]} cy={pts[i][1]} r={4.5} className={styles.dot} />
                  <text x={pts[i][0]} y={pts[i][1] - 10} textAnchor="middle" className={styles.label}>
                    {pct(v.rate)}
                  </text>
                  <text x={pts[i][0]} y={H - 8} textAnchor="middle" className={styles.tick}>
                    {v.version}
                  </text>
                </g>
              ))}
            </svg>
          </figure>
        );
      })}
    </div>
  );
}

/** Horizontal bars of k/n, one per row; the highlighted row is what shipped. */
export function Bars({ rows, highlight }: { rows: { label: string; rate: Rate }[]; highlight: string }) {
  return (
    <div className={styles.bars} role="img" aria-label={rows.map((r) => `${r.label}: ${frac(r.rate)}`).join("; ")}>
      {rows.map((r) => (
        <div key={r.label} className={`${styles.bar} ${r.label === highlight ? styles.barOn : ""}`} title={`${r.label}: ${frac(r.rate)}`}>
          <span className={styles.barLabel}>
            {r.label}
            {r.label === highlight && <span className="tiny muted"> (shipped)</span>}
          </span>
          <span className={styles.barTrack}>
            <span style={{ width: `${(100 * r.rate.k) / r.rate.n}%` }} />
          </span>
          <span className={styles.barValue}>{frac(r.rate)}</span>
        </div>
      ))}
    </div>
  );
}

export function Confusion({ matrix }: { matrix: Record<string, Record<string, number>> }) {
  const routes = Object.keys(matrix);
  return (
    <div className="table-wrap">
      <table className={styles.confusion}>
        <thead>
          <tr>
            <th>Expected ↓ / agent →</th>
            {routes.map((r) => (
              <th key={r} className="n">
                {r}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {routes.map((e) => (
            <tr key={e}>
              <th>{e}</th>
              {routes.map((a) => {
                const v = matrix[e][a];
                const cls = e === a ? styles[`diag_${a}`] : v > 0 ? styles.offDiag : styles.zero;
                return (
                  <td key={a} className={`n ${styles.cell} ${cls}`} title={`expected ${e}, agent ${a}: ${v} files`}>
                    {v}
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function RateCell({ r }: { r: Rate }) {
  return (
    <td className="n">
      {pct(r)} <span className="muted tiny">{frac(r)}</span>
    </td>
  );
}
