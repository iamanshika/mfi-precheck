import { AUTHOR, GITHUB, LINKEDIN } from "@/lib/site";

export function Footer() {
  return (
    <footer style={{ borderTop: "1px solid var(--rule)", padding: "28px 0 40px", color: "var(--muted)" }}>
      <div className="wrap small">
        <p>
          <strong>Synthetic data only.</strong> Every borrower, document and ID number here is generated and watermarked{" "}
          <em>SYNTHETIC SPECIMEN</em>. The demo takes no uploads.
        </p>
        <p style={{ marginBottom: 0 }}>
          Built by {AUTHOR} · <a href={LINKEDIN}>LinkedIn</a> · <a href={GITHUB}>GitHub</a> ·{" "}
          <a href="#about">Limits and rule sources</a>
        </p>
      </div>
    </footer>
  );
}
