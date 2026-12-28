// Lists every number on the built page that can't be traced to a source file
// (eval/report.json, the human baseline, or the sample files' runs, labels and bureau data).
// Run after `npm run build`. Anything it prints must be a derived value or a label to review by hand.
import fs from "node:fs";
import path from "node:path";

const WEB = path.resolve(import.meta.dirname, "..");
const REPO = path.resolve(WEB, "..");
const html = fs.readFileSync(path.join(WEB, ".next", "server", "app", "index.html"), "utf-8");

// visible text only: drop scripts (the RSC payload repeats everything) and tags
const text = html
  .replace(/<script[\s\S]*?<\/script>/g, " ")
  .replace(/<style[\s\S]*?<\/style>/g, " ")
  .replace(/<[^>]+>/g, " ")
  .replace(/&[a-z]+;|&#\d+;/g, " ");

const allowed = new Set();
const addNumber = (x) => {
  allowed.add(String(x));
  for (const d of [0, 1, 2, 3]) {
    allowed.add(x.toFixed(d));
    allowed.add((x * 100).toFixed(d));
  }
};
const addTokens = (s) => (s.match(/\d[\d,]*(?:\.\d+)?/g) ?? []).forEach((t) => allowed.add(t.replace(/,/g, "")));
const walk = (v) => {
  if (typeof v === "number") addNumber(v);
  else if (typeof v === "string") addTokens(v);
  else if (Array.isArray(v)) v.forEach(walk);
  else if (v && typeof v === "object") for (const [k, x] of Object.entries(v)) (addTokens(k), walk(x));
};

const readJson = (p) => JSON.parse(fs.readFileSync(p, "utf-8"));
walk(readJson(path.join(REPO, "eval", "report.json")));
addTokens(fs.readFileSync(path.join(REPO, "eval", "human_baseline.csv"), "utf-8"));
for (const { file_id, label } of readJson(path.join(WEB, "samples.json"))) {
  addTokens(file_id + " " + label);
  walk(readJson(path.join(REPO, "eval", "results", "claude-haiku-5-5_batch_all_v2_1", `${file_id}.json`)));
  walk(readJson(path.join(REPO, "data", "labels", `${file_id}.json`)));
  walk(readJson(path.join(REPO, "data", "files", file_id, "bureau.json")));
  walk(readJson(path.join(REPO, "data", "files", file_id, "file.json")));
}

const unknown = new Map();
for (const m of text.matchAll(/\d[\d,]*(?:\.\d+)?/g)) {
  const tok = m[0].replace(/,/g, "");
  if (allowed.has(tok)) continue;
  const ctx = text.slice(Math.max(0, m.index - 50), m.index + m[0].length + 30).replace(/\s+/g, " ").trim();
  if (!unknown.has(tok)) unknown.set(tok, ctx);
}
if (unknown.size === 0) console.log("every number on the page traces to a source file");
for (const [tok, ctx] of unknown) console.log(`${tok.padEnd(8)} …${ctx}…`);
