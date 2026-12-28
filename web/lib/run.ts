// Turns an agent RunResult (a saved v2.1 replay file or a live /api response; same
// shape) into what the page renders. Client-safe: no fs.

export type Route = "READY" | "RETURN" | "ESCALATE";

export const DOC_ORDER = ["application_form", "identity", "address_proof", "passbook", "income_assessment"] as const;
export type DocType = (typeof DOC_ORDER)[number];

export const DOC_LABEL: Record<string, string> = {
  application_form: "Loan application",
  identity: "Identity card",
  address_proof: "Address proof",
  passbook: "Bank passbook",
  income_assessment: "Household income assessment",
  "bureau.json": "Credit bureau record",
  proposed_loan: "Lender system record",
};

const FIELD_LABEL: Record<string, string> = {
  applicant_name: "Applicant name",
  name: "Name",
  account_holder: "Account holder",
  dob: "Date of birth",
  address: "Address",
  loan_amount: "Loan amount",
  signature_present: "Signature / thumb impression",
  id_number: "ID number",
  transactions: "Transactions",
  monthly_inflows: "Monthly inflows",
  household_monthly_income: "Household monthly income",
  members: "Household members",
};

export interface FieldView {
  name: string;
  label: string;
  value: string;
  confidence: number | null;
  sourceHint: string;
}

export interface DocView {
  docType: string;
  label: string;
  fields: FieldView[];
  observations: string[];
  error: string | null;
  missing: boolean;
}

export interface EvidenceView {
  docKey: string;
  doc: string;
  field: string;
  value: string;
  detail: string;
}

export interface FlagView {
  code: string;
  ruleId: string;
  severity: string;
  message: string;
  evidence: EvidenceView[];
}

export interface RuleView {
  ruleId: string;
  passed: boolean | null;
  computed: string;
  threshold: string;
  message: string;
}

export interface NoteView {
  code: string;
  en: string;
  hi: string;
}

export interface RunView {
  model: string;
  promptVersion: string;
  preprocess: string | null;
  batch: boolean;
  latencyS: number | null;
  costInr: number | null;
  docs: DocView[];
  route: Route;
  flags: FlagView[];
  rules: RuleView[];
  notes: NoteView[];
  needsHuman: string[];
  reasons: string[];
}

type Json = Record<string, any>;

export function shortRoute(route: string): Route {
  if (route.startsWith("READY")) return "READY";
  if (route.startsWith("RETURN")) return "RETURN";
  if (route === "ESCALATE") return "ESCALATE";
  throw new Error(`unknown route ${route}`);
}

const inr = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
export const rupees = (n: number) => `₹${inr.format(n)}`;

const MONEY = new Set(["loan_amount", "household_monthly_income"]);

function display(name: string, value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "Present" : "Missing";
  if (typeof value === "number") return MONEY.has(name) ? rupees(value) : String(value);
  if (Array.isArray(value)) {
    if (name === "transactions") return `${value.length} rows read`;
    if (name === "monthly_inflows") return value.map((v) => rupees(Number(v))).join(" · ");
    if (name === "members") {
      return value
        .map((m: Json) => `${m.name} (${m.relation}${m.monthly_income ? `, ${rupees(m.monthly_income)}` : ""})`)
        .join("; ");
    }
    return value.map(String).join(", ");
  }
  return String(value);
}

export function toView(raw: Json): RunView {
  const docs = raw.extraction?.documents ?? {};
  const decision = raw.decision;
  if (!decision) throw new Error("run has no decision");
  return {
    model: raw.model,
    promptVersion: raw.prompt_version,
    preprocess: raw.preprocess ?? null,
    batch: Boolean(raw.batch),
    latencyS: raw.batch ? null : Number(raw.latency_s),
    costInr: raw.cost_inr == null ? null : Number(raw.cost_inr),
    docs: DOC_ORDER.map((dt): DocView => {
      const d: Json | undefined = docs[dt];
      return {
        docType: dt,
        label: DOC_LABEL[dt],
        missing: !d,
        error: d?.error ?? null,
        fields: Object.entries((d?.fields ?? {}) as Json).map(([name, f]: [string, Json]) => ({
          name,
          label: FIELD_LABEL[name] ?? name,
          value: display(name, f.value),
          confidence: typeof f.confidence === "number" ? f.confidence : null,
          sourceHint: f.source_hint ?? "",
        })),
        observations: ((d?.observations ?? []) as Json[])
          .filter((o) => o.kind !== "other")
          .map((o) => o.description),
      };
    }),
    route: shortRoute(decision.route),
    flags: (decision.flags as Json[]).map((f) => ({
      code: f.code,
      ruleId: f.rule_id,
      severity: f.severity,
      message: f.message,
      evidence: (f.evidence as Json[]).map((e) => ({
        docKey: e.source_doc,
        doc: DOC_LABEL[e.source_doc] ?? e.source_doc,
        field: e.field,
        value: String(e.value),
        detail: e.detail ?? "",
      })),
    })),
    rules: (decision.rule_results as Json[]).map((r) => ({
      ruleId: r.rule_id,
      passed: r.passed ?? null,
      computed: r.computed ?? "",
      threshold: r.threshold ?? "",
      message: r.message ?? "",
    })),
    notes: ((decision.officer_notes ?? []) as Json[]).map((n) => ({ code: n.code, en: n.en, hi: n.hi })),
    needsHuman: decision.needs_human_because ?? [],
    reasons: decision.reasons_for_field_officer ?? [],
  };
}

// ---------- plain-language rendering of flags and evidence ----------

export const FLAG_TITLE: Record<string, string> = {
  D1: "A document is missing",
  D2: "Name doesn't match",
  D3: "Date of birth or age problem",
  D4: "Income is above the cap",
  D5: "Repayments too high for the income",
  D6: "Too many lenders",
  D7: "Too much debt",
  D8: "Income doesn't match the passbook",
  D9: "Signature missing",
  D10: "Amount may have been altered",
  D11: "Address doesn't match",
  LOW_CONF: "A field couldn't be read confidently",
};

const SHORT_DOC: Record<string, string> = {
  application_form: "on the application",
  identity: "on the ID card",
  address_proof: "on the address proof",
  passbook: "in the passbook",
  income_assessment: "in the income assessment",
  proposed_loan: "in the lender's system",
  "bureau.json": "in the credit bureau record",
};

/** "loans[0].lender" -> "loan 1 lender"; "applicant_name" -> "applicant name". */
export function fieldLabel(path: string): string {
  const loan = path.match(/^loans\[(\d+)\]\.(\w+)$/);
  if (loan) return `loan ${Number(loan[1]) + 1} ${loan[2]}`;
  const known = FIELD_LABEL[path];
  return (known ?? path.replace(/_/g, " ")).toLowerCase();
}

export interface Difference {
  what: string;
  a: { value: string; where: string };
  b: { value: string; where: string };
}

/** The one thing that differs, for cross-document flags; null when a flag isn't a two-sided comparison. */
export function difference(flag: FlagView): Difference | null {
  const [x, y] = flag.evidence;
  if (!x || !y) return null;
  const where = (e: EvidenceView) => SHORT_DOC[e.docKey] ?? e.doc;
  if (flag.ruleId === "X-ADDR") {
    // the code decides on PIN codes when both are printed; show exactly that
    const pin = x.detail.match(/PIN (\S+) vs (\S+)/);
    if (!pin) return null;
    return { what: "PIN code", a: { value: pin[1], where: where(x) }, b: { value: pin[2], where: where(y) } };
  }
  const WHAT: Record<string, string> = { "X-LOAN-AMT": "Loan amount", "X-NAME": "Name", "X-DOB": "Date of birth" };
  if (!WHAT[flag.ruleId]) return null;
  return { what: WHAT[flag.ruleId], a: { value: x.value, where: where(x) }, b: { value: y.value, where: where(y) } };
}

/** One plain line for a flag that isn't a two-sided comparison, from the rule's own computed result. */
export function flagLine(flag: FlagView, rules: RuleView[]): string {
  const rule = rules.find((r) => r.ruleId === flag.ruleId);
  if (rule && rule.passed === false) return `${rule.computed.split(":")[0]}; limit ${rule.threshold}`;
  return flag.message;
}

/** The one-line answer under the route stamp. */
export function headline(view: RunView): string {
  if (view.route === "READY") {
    return view.rules.every((r) => r.passed === true)
      ? "Every rule passed and the documents agree with each other."
      : "No flags raised.";
  }
  const first = view.route === "ESCALATE" ? view.needsHuman[0] ?? view.reasons[0] : view.reasons[0];
  return first ?? view.flags[0]?.message ?? "";
}
