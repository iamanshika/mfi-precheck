import type { PageData } from "@/lib/data";
import { AUTHOR, GITHUB, LINKEDIN } from "@/lib/site";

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
          <strong>Regulation.</strong> RBI Master Direction, Regulatory Framework for Microfinance Loans, 2022 (updated
          July 17, 2025): income cap and repayment-to-income limit. MFIN guardrails (effective April 1, 2025): lender
          count and indebtedness caps. Age and passbook-divergence checks are illustrative lender policy, not regulation.
        </p>
        <p className="muted">
          Report {data.version}, generated {data.generatedAt.slice(0, 10)}. Prices as of {data.pricing.asOf}, ₹
          {data.pricing.usdInr}/USD.
        </p>
        <p>
          Built by {AUTHOR} · <a href={LINKEDIN}>LinkedIn</a> · <a href={GITHUB}>GitHub</a>
        </p>
      </div>
    </footer>
  );
}
