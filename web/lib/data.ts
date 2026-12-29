// Build-time data for the page. Every number shown comes from eval/report.json or
// eval/human_baseline.csv (via this module); a missing key fails the build.
import fs from "node:fs";
import path from "node:path";

import samplesList from "@/samples.json";
import { DOC_ORDER, shortRoute, toView, type DocType, type Route, type RunView } from "./run";

const REPO = path.resolve(process.cwd(), "..");
const REPORT_PATH = process.env.REPORT_PATH ?? path.join(REPO, "eval", "report.json");
const BASELINE_PATH = process.env.HUMAN_BASELINE_PATH ?? path.join(REPO, "eval", "human_baseline.csv");
const REPLAY_DIR = path.join(REPO, "eval", "results", "claude-haiku-5-5_batch_all_v2_1");
const LABELS_DIR = path.join(REPO, "data", "labels");
const FILES_DIR = path.join(REPO, "data", "files");

export interface Rate {
  k: number;
  n: number;
  pct: number | null;
}

type Json = Record<string, any>;

// The page is prerendered, so these reads only run at build; turbopackIgnore stops the
// whole repo being traced into the server bundle.
const readJson = (p: string): Json => JSON.parse(fs.readFileSync(/*turbopackIgnore: true*/ p, "utf-8"));

/** report["a"]["b"]..., throwing with the full path if any key is missing. */
function need(obj: Json, ...keys: string[]): any {
  let cur: any = obj;
  for (const [i, key] of keys.entries()) {
    if (cur === null || typeof cur !== "object" || !(key in cur)) {
      throw new Error(`eval/report.json is missing ${keys.slice(0, i + 1).join(".")}`);
    }
    cur = cur[key];
  }
  return cur;
}

function rate(obj: Json, ...keys: string[]): Rate {
  const r = need(obj, ...keys);
  if (typeof r?.k !== "number" || typeof r?.n !== "number") throw new Error(`${keys.join(".")} is not a k/n rate`);
  return { k: r.k, n: r.n, pct: r.pct ?? null };
}

function num(obj: Json, ...keys: string[]): number {
  const v = need(obj, ...keys);
  if (typeof v !== "number") throw new Error(`${keys.join(".")} is not a number`);
  return v;
}

// ---------- human baseline (Stage 5) ----------

export interface Baseline {
  files: number;
  medianSeconds: number;
  routeAccuracy: Rate;
  defectRecall: Rate;
  falseFlags: number;
  /** the agent's saved run on the same files */
  agent: { routeAccuracy: Rate; defectRecall: Rate; falseFlags: number };
}

function median(xs: number[]): number {
  const s = [...xs].sort((a, b) => a - b);
  const m = Math.floor(s.length / 2);
  return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
}

function readBaseline(report: Json): Baseline | null {
  if (!fs.existsSync(/*turbopackIgnore: true*/ BASELINE_PATH)) return null;
  const lines = fs.readFileSync(/*turbopackIgnore: true*/ BASELINE_PATH, "utf-8").split(/\r?\n/).filter((l) => l.trim());
  if (lines.length < 2) return null; // header only: Stage 5 not done, so nothing is shown
  const header = lines[0].split(",").map((h) => h.trim());
  const col = (name: string) => {
    const i = header.indexOf(name);
    if (i < 0) throw new Error(`human_baseline.csv has no ${name} column`);
    return i;
  };
  const [iFile, iSec, iRoute, iDef] = ["file_id", "seconds", "route", "defects_found"].map(col);
  const rows = lines.slice(1).map((line) => {
    // defects_found may be quoted and contain commas ("D4,D10")
    const cells = line.match(/("([^"]*)"|[^,]*)(,|$)/g)!.map((c) => c.replace(/,$/, "").replace(/^"|"$/g, "").trim());
    return { fileId: cells[iFile], seconds: Number(cells[iSec]), route: cells[iRoute], defects: cells[iDef] ?? "" };
  });
  const perFile = new Map<string, Json>((need(report, "haiku", "per_file") as Json[]).map((p) => [p.file_id, p]));
  const human = { routeOk: 0, caught: 0, falseFlags: 0 };
  const agent = { routeOk: 0, caught: 0, falseFlags: 0 };
  let expected = 0;
  for (const row of rows) {
    if (!Number.isFinite(row.seconds)) throw new Error(`human_baseline.csv: bad seconds for ${row.fileId}`);
    const label = readJson(path.join(LABELS_DIR, `${row.fileId}.json`));
    const pf = perFile.get(row.fileId);
    if (!pf) throw new Error(`human_baseline.csv: ${row.fileId} is not in report.haiku.per_file`);
    const truth = new Set<string>((label.defects as Json[]).map((d) => d.code));
    expected += truth.size;
    const score = (who: typeof human, route: string, codes: string[]) => {
      if (shortRoute(route) === shortRoute(label.expected_route)) who.routeOk++;
      // LOW_CONF is an escalation reason, not a defect
      for (const code of new Set(codes.filter((c) => /^D\d+$/.test(c)))) truth.has(code) ? who.caught++ : who.falseFlags++;
    };
    score(human, row.route.toUpperCase(), row.defects.toUpperCase().split(/[^A-Z0-9]+/));
    score(agent, pf.agent, pf.flags);
  }
  const r = (k: number, n: number): Rate => ({ k, n, pct: n ? Math.round((1000 * k) / n) / 10 : null });
  return {
    files: rows.length,
    medianSeconds: median(rows.map((r) => r.seconds)),
    routeAccuracy: r(human.routeOk, rows.length),
    defectRecall: r(human.caught, expected),
    falseFlags: human.falseFlags,
    agent: {
      routeAccuracy: r(agent.routeOk, rows.length),
      defectRecall: r(agent.caught, expected),
      falseFlags: agent.falseFlags,
    },
  };
}

// ---------- report sections ----------

export interface Headline {
  files: number;
  routeAccuracy: Rate;
  defectRecall: Rate;
  cleanAnyFlag: Rate;
  cleanNotReady: Rate;
  d2vFalse: Rate;
  returnPrecision: Rate;
  escalation: Rate;
  escalationLowConf: Rate;
  inrMean: number;
  inrP90: number;
  inrLiveEquivalent: number;
  confusion: Record<Route, Record<Route, number>>;
  perDefect: { code: string; recall: Rate; precision: Rate }[];
}

function headline(h: Json): Headline {
  const routes: Route[] = ["READY", "RETURN", "ESCALATE"];
  const confusion = Object.fromEntries(
    routes.map((e) => [e, Object.fromEntries(routes.map((a) => [a, num(h, "confusion", e, a)]))]),
  ) as Headline["confusion"];
  return {
    files: num(h, "files"),
    routeAccuracy: rate(h, "route_accuracy"),
    defectRecall: rate(h, "defect_recall_overall"),
    cleanAnyFlag: rate(h, "clean_files", "any_defect_flag"),
    cleanNotReady: rate(h, "clean_files", "not_routed_ready"),
    d2vFalse: rate(h, "clean_files", "d2v_trap_false_d2"),
    returnPrecision: rate(h, "return_precision", "strict"),
    escalation: rate(h, "escalation_rate"),
    escalationLowConf: rate(h, "escalation_low_conf_only"),
    inrMean: num(h, "cost", "inr_per_file", "mean"),
    inrP90: num(h, "cost", "inr_per_file", "p90"),
    inrLiveEquivalent: num(h, "cost", "live_equivalent_inr_per_file_mean"),
    confusion,
    perDefect: Object.keys(need(h, "per_defect")).map((code) => ({
      code,
      recall: rate(h, "per_defect", code, "recall"),
      precision: rate(h, "per_defect", code, "precision"),
    })),
  };
}

export interface ModelPoint {
  model: string;
  files: number;
  routeAccuracy: Rate;
  defectRecall: Rate;
  escalation: Rate;
  cleanNotReady: Rate;
  inrMean: number;
  preprocess: string;
}

export interface VersionMetric {
  /** the report's row name (the key the value is read from) */
  label: string;
  /** what the page calls it */
  display: string;
  higherIsBetter: boolean;
  values: { version: string; rate: Rate }[];
}

export interface Sample {
  fileId: string;
  label: string;
  /** which picker filter the file is under */
  group: string;
  /** the applicant's (synthetic) name */
  name: string;
  /** whether the live function carries this file's scans */
  live: boolean;
  hero: boolean;
  difficulty: string;
  language: string;
  expected: Route;
  expectedDefects: { code: string; note: string }[];
  d2vTrap: boolean;
  agentCorrect: boolean;
  failures: { kind: string; code: string; cause: string; evidence: string }[];
  docs: string[];
  bureau: { lender: string; type: string; outstanding: number; instalment: number; frequency: string }[];
  proposed: { amount: number; instalment: number; frequency: string };
  replay: RunView;
}

const CAUSE_LABEL_KEY = "label";

function loadSamples(report: Json): Sample[] {
  const perFile = new Map<string, Json>((need(report, "haiku", "per_file") as Json[]).map((p) => [p.file_id, p]));
  const items = need(report, "failures", "haiku", "items") as Json[];
  const causes = need(report, "failures", "haiku", "by_cause") as Json;
  type Entry = { file_id: string; label: string; group: string; hero?: boolean; live?: boolean };
  return (samplesList as Entry[]).map(({ file_id, label: display, group, hero, live }) => {
    const label = readJson(path.join(LABELS_DIR, `${file_id}.json`));
    const pf = perFile.get(file_id);
    if (!pf) throw new Error(`${file_id} is not in report.haiku.per_file`);
    if (pf.dev) throw new Error(`${file_id} is a development file; pick a held-out file for the demo`);
    const file = readJson(path.join(FILES_DIR, file_id, "file.json"));
    const bureau = readJson(path.join(FILES_DIR, file_id, "bureau.json"));
    const docs = fs
      .readdirSync(/*turbopackIgnore: true*/ path.join(process.cwd(), "public", "samples", file_id))
      .filter((f) => f.endsWith(".thumb.webp"))
      .map((f) => f.replace(".thumb.webp", ""))
      .sort((a, b) => DOC_ORDER.indexOf(a as DocType) - DOC_ORDER.indexOf(b as DocType));
    return {
      fileId: file_id,
      label: display,
      group,
      // the ID card is in Latin script; fall back to the form when the ID is missing
      name: label.true_fields.identity?.name ?? need(label, "true_fields", "application_form", "applicant_name"),
      live: live !== false,
      hero: Boolean(hero),
      difficulty: label.difficulty,
      language: label.language,
      expected: shortRoute(label.expected_route),
      expectedDefects: (label.defects as Json[]).map((d) => ({ code: d.code, note: d.note ?? "" })),
      d2vTrap: Boolean(label.d2v_trap),
      agentCorrect: Boolean(pf.correct),
      failures: items
        .filter((i) => i.file_id === file_id)
        .map((i) => ({
          kind: i.kind,
          code: i.code,
          cause: causes[i.cause]?.[CAUSE_LABEL_KEY] ?? i.cause,
          // the report repeats one misread once per document it was compared against
          evidence: [...new Set(String(i.evidence).split("; "))].join("; "),
        })),
      docs,
      bureau: (bureau.loans as Json[]).map((l) => ({
        lender: l.lender,
        type: l.lender_type,
        outstanding: Number(l.outstanding),
        instalment: Number(l.instalment),
        frequency: l.frequency,
      })),
      proposed: {
        amount: Number(file.proposed_loan.amount),
        instalment: Number(file.proposed_loan.instalment),
        frequency: file.proposed_loan.frequency,
      },
      replay: toView(readJson(path.join(REPLAY_DIR, `${file_id}.json`))),
    };
  });
}

function modelPoint(c: Json, key: string, model: string, preprocess: string): ModelPoint {
  const m = need(c, key);
  return {
    model,
    files: num(m, "files"),
    routeAccuracy: rate(m, "route_accuracy"),
    defectRecall: rate(m, "defect_recall_overall"),
    escalation: rate(m, "escalation_rate"),
    cleanNotReady: rate(m, "clean_files", "not_routed_ready"),
    inrMean: num(m, "cost", "inr_per_file", "mean"),
    preprocess,
  };
}

function versions(report: Json): { metrics: VersionMetric[]; inr: { version: string; value: number }[] } {
  // v1_vs_v2 holds v1 and v2; v2_vs_head holds v2 (key "v1") and v2.1 (key "v2").
  const a = need(report, "v1_vs_v2", "all");
  const b = need(report, "v2_vs_head", "all");
  const rows: [string, boolean][] = [
    ["Route accuracy", true],
    ["Escalation rate", false],
    ["Low-confidence-only escalations", false],
    ["Clean files not routed READY", false],
    ["Defect recall", true],
  ];
  const DISPLAY: Record<string, string> = {
    "Route accuracy": "Files routed correctly",
    "Escalation rate": "Sent to a senior reviewer",
    "Low-confidence-only escalations": "Escalated for low confidence alone",
    "Clean files not routed READY": "Clean files held back unnecessarily",
    "Defect recall": "Defects caught",
  };
  const metrics = rows.map(([label, higherIsBetter]) => ({
    label,
    display: DISPLAY[label] ?? label,
    higherIsBetter,
    values: [
      { version: "v1", rate: rate(a, "rows", label, "v1") },
      { version: "v2", rate: rate(a, "rows", label, "v2") },
      { version: "v2.1", rate: rate(b, "rows", label, "v2") },
    ],
  }));
  const v2a = rate(a, "rows", "Route accuracy", "v2");
  const v2b = rate(b, "rows", "Route accuracy", "v1");
  if (v2a.k !== v2b.k || v2a.n !== v2b.n) throw new Error("v1_vs_v2.v2 and v2_vs_head.v1 disagree; check the report");
  return {
    metrics,
    inr: [
      { version: "v1", value: num(a, "inr_per_file", "v1") },
      { version: "v2", value: num(a, "inr_per_file", "v2") },
      { version: "v2.1", value: num(b, "inr_per_file", "v2") },
    ],
  };
}

const ARMS = ["v1 Haiku", "high-res only", "deskew only", "high-res + deskew"] as const;

/** The numbers behind the Results sequence: v1, its root cause, the passbook ablation, and the model gap. */
function story(report: Json) {
  const v1 = need(report, "v1_vs_v2", "all", "rows");
  const arms = need(report, "offline", "passbook_arms");
  const hard = (arm: string) => need(arms, "passbook_reading", arm, "by_difficulty", "hard");
  const hybrid = need(report, "offline", "c_hybrid");
  const sameFiles = JSON.stringify(need(hybrid, "files")) === JSON.stringify(need(report, "comparison", "files"));
  if (!sameFiles) throw new Error("offline.c_hybrid and comparison are on different files; the v1 gap is not comparable");
  const routed = (o: Json): Rate => {
    const k = num(o, "route_correct");
    const n = num(o, "files");
    return { k, n, pct: Math.round((1000 * k) / n) / 10 };
  };
  const v1Hard = hard("v1 Haiku");
  return {
    v1: {
      routeAccuracy: rate(v1, "Route accuracy", "v1"),
      escalation: rate(v1, "Escalation rate", "v1"),
      returnPrecision: rate(v1, "Return precision (strict)", "v1"),
      lowConfOnly: rate(v1, "Low-confidence-only escalations", "v1"),
    },
    v1HardPassbooks: {
      passbooks: num(v1Hard, "passbooks"),
      right: num(v1Hard, "right"),
      rowShift: num(v1Hard, "date_shift_explains"),
      wrongUnflagged: num(v1Hard, "wrong, passed unflagged"),
    },
    ablation: ARMS.map((arm) => ({
      arm,
      hardRight: { k: num(hard(arm), "right"), n: num(hard(arm), "passbooks"), pct: null } as Rate,
      routed: routed(need(arms, "spliced_routes", arm)),
      inrPerPassbook: num(arms, "inr_per_passbook_request", arm),
    })),
    gapV1: { haiku: routed(need(hybrid, "haiku_as_run")), sonnet: routed(need(hybrid, "sonnet_all_documents")) },
  };
}

export function loadPageData() {
  const report = readJson(REPORT_PATH);
  const haiku = need(report, "haiku");
  const latency = need(haiku, "latency");
  const comparison = need(report, "comparison");
  const calibration = need(report, "calibration");
  const failures = need(report, "failures", "haiku");
  const runs = need(report, "runs");

  const sonnetLatency = need(comparison, "sonnet_latency");

  return {
    version: need(report, "version") as string,
    generatedAt: need(report, "generated_at") as string,
    pricing: { asOf: need(report, "pricing", "as_of") as string, usdInr: num(report, "pricing", "usd_inr") },
    profile: need(report, "config", "profile") as string,
    threshold: num(report, "config", "confidence_threshold"),
    devFiles: need(report, "dev_files") as string[],
    headModel: need(runs, "haiku_batch", "models", "0") as string,
    all: headline(need(haiku, "headline", "all")),
    exclDev: headline(need(haiku, "headline", "excl_dev")),
    latency: {
      n: num(latency, "n"),
      median: num(latency, "median_s"),
      p90: num(latency, "p90_s"),
      // the live timing predates deskew, so the page states deskew's own time next to it
      deskewPerPage: num(report, "offline", "deskew_check", "seconds_per_page", "median"),
    },
    baseline: readBaseline(report),
    comparison: {
      files: num(comparison, "haiku", "files"),
      haiku: modelPoint(comparison, "haiku", need(runs, "haiku_batch", "models", "0"), need(runs, "haiku_batch", "preprocess", "0")),
      sonnet: modelPoint(comparison, "sonnet", need(runs, "sonnet_batch", "models", "0"), need(runs, "sonnet_batch", "preprocess", "0")),
      sonnetLatency: { n: num(sonnetLatency, "n"), median: num(sonnetLatency, "median_s") },
    },
    versions: versions(report),
    failures: {
      counts: need(failures, "counts") as Record<string, number>,
      causes: Object.values(need(failures, "by_cause") as Json)
        .map((c: Json) => ({
          label: c.label as string,
          items: c.items as number,
          wrongRoutes: c.wrong_routes as number,
          example: c.example ? `${c.example.file_id}: ${c.example.code}, ${c.example.evidence}` : null,
        })),
      cross: Object.entries(need(failures, "cross_table") as Json).map(([group, r]: [string, Json]) => ({
        group,
        files: r.files as number,
        wrongRoutes: r.wrong_routes as number,
        misread: { k: r.misread_fields as number, n: r.fields as number },
      })),
    },
    calibration: {
      fields: {
        k: num(calibration, "fields", "correct"),
        n: num(calibration, "fields", "n"),
        pct: Math.round(num(calibration, "fields", "accuracy") * 1000) / 10,
      } as Rate,
      target: num(calibration, "target_accuracy"),
      buckets: (need(calibration, "buckets") as Json[]).map((b) => ({
        bucket: b.bucket as string,
        n: b.n as number,
        correct: b.correct as number,
        accuracy: b.accuracy as number | null,
      })),
      kept: num(calibration, "decision", "kept"),
      rulePick: num(calibration, "decision", "rule_pick"),
      tradeoff: (need(calibration, "tradeoff") as Json[]).map((t) => ({
        threshold: t.threshold as number,
        escalation: t.escalation_rate as number,
        routeAccuracy: t.route_accuracy as number,
        silentErrors: t.silent_errors as number,
      })),
    },
    story: story(report),
    samples: loadSamples(report),
  };
}

export type PageData = ReturnType<typeof loadPageData>;
