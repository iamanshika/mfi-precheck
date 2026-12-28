import type { PageData } from "@/lib/data";
import { AUTHOR, GITHUB, LINKEDIN, MEMO, MFIN_SOURCE, RBI_SOURCE } from "@/lib/site";

export function Footer({ data }: { data: PageData }) {
  return (
    <footer style={{ borderTop: "1px solid var(--rule)", padding: "40px 0 56px", color: "var(--muted)" }}>
      <div className="wrap small">
        <p>
          <strong>Synthetic data only.</strong> Every borrower, document and ID number here is generated. IDs use the{" "}
          <code>SYN-</code> format, every page is watermarked <em>SYNTHETIC SPECIMEN</em>, and no real person, logo or
          emblem appears. The demo takes no uploads. Identity verification in production would go through Aadhaar eKYC
          and face match, which this agent does not replace.
        </p>
        <p>
          <strong>Regulation.</strong> Income cap and repayment-to-income limit:{" "}
          <a href={RBI_SOURCE}>RBI NBFC Credit Facilities Directions, 2025</a>, paras 51 and 55–56, which replaced the
          2022 Microfinance Loans Directions for NBFCs. Lender count and indebtedness caps:{" "}
          <a href={MFIN_SOURCE}>MFIN Guardrails 2.0</a>, an industry code for members. Age and passbook-divergence checks
          are illustrative lender policy, not regulation.
        </p>
        <p className="muted">
          Report {data.version}, generated {data.generatedAt.slice(0, 10)}. Prices as of {data.pricing.asOf}, ₹
          {data.pricing.usdInr}/USD.
        </p>
        <p>
          Built by {AUTHOR} · <a href={LINKEDIN}>LinkedIn</a> · <a href={GITHUB}>GitHub</a> ·{" "}
          <a href={MEMO}>Deployment memo</a>
        </p>
      </div>
    </footer>
  );
}
