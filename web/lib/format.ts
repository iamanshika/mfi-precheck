import type { Rate } from "./data";

export const pct = (r: Rate) => (r.pct === null ? "—" : `${r.pct.toFixed(1)}%`);
export const frac = (r: Rate) => `${r.k}/${r.n}`;
export const rateText = (r: Rate) => `${frac(r)} = ${pct(r)}`;
export const share = (x: number) => `${(x * 100).toFixed(1)}%`;
export const inr = (x: number, digits = 2) => `₹${x.toFixed(digits)}`;
export const seconds = (x: number) => `${x.toFixed(1)} s`;

export const ROUTE_LABEL = { READY: "Ready for review", RETURN: "Return with reasons", ESCALATE: "Escalate" } as const;
