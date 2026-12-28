import type { Metadata, Viewport } from "next";
import { Hind, Martel } from "next/font/google";

import "./globals.css";

// Both families cover Latin and Devanagari, so Hindi officer notes set in the same type.
const heading = Martel({ subsets: ["latin", "devanagari"], weight: ["400", "700", "800"], variable: "--font-heading", display: "swap" });
const body = Hind({ subsets: ["latin", "devanagari"], weight: ["400", "500", "600"], variable: "--font-body", display: "swap" });

export const metadata: Metadata = {
  title: "MFI Loan-File Pre-Check",
  description:
    "An AI agent that pre-checks synthetic microfinance borrower files against RBI and MFIN rules and routes each one to a human, with evidence.",
};

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#F6F8F9" },
    { media: "(prefers-color-scheme: dark)", color: "#111A2B" },
  ],
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className={`${heading.variable} ${body.variable}`}>
      <body>{children}</body>
    </html>
  );
}
