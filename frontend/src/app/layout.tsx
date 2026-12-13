import type { Metadata } from "next";
import { Providers } from "@/components/providers";
import "./globals.css";

const isLive = process.env.NEXT_PUBLIC_APP_MODE === "live";
const siteUrl = process.env.NEXT_PUBLIC_SITE_URL?.trim();

export const metadata: Metadata = {
  title: isLive
    ? "Cipher Live | Regulatory Document Intelligence & Verifiable RAG"
    : "Cipher | Enterprise Document Intelligence & Compliance",
  description:
    "Zero-cost modular monolith document intelligence, deterministic compliance rules, hybrid RRF + cross-encoder RAG, and verifiable claim citations built on PostgreSQL + pgvector.",
  icons: {
    icon: "/favicon.svg",
  },
  metadataBase: siteUrl ? new URL(siteUrl) : undefined,
  openGraph: {
    title: "Cipher | Regulatory Document Intelligence & Verifiable RAG",
    description:
      "Hybrid keyword + pgvector retrieval, BGE cross-encoder reranking, claim-level citation verification, and deterministic compliance analytics.",
    type: "website",
    images: ["/demo-walkthrough-poster.svg"],
  },
  twitter: {
    card: "summary_large_image",
    title: "Cipher | Regulatory Document Intelligence & Verifiable RAG",
    description:
      "Inspect real hybrid retrieval traces, PDF page citations, deterministic compliance findings, and reproducible Phase 5 benchmarks.",
    images: ["/demo-walkthrough-poster.svg"],
  },
  robots: isLive ? { index: true, follow: true } : { index: false, follow: false },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className="dark">
      <body className="min-h-screen bg-canvas text-text-primary font-sans antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
