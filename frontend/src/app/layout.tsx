import type { Metadata } from "next";
import { Inter, JetBrains_Mono } from "next/font/google";
import { Providers } from "@/components/providers";
import "./globals.css";

const inter = Inter({
  subsets: ["latin"],
  variable: "--font-sans",
  display: "swap",
});

const jetbrainsMono = JetBrains_Mono({
  subsets: ["latin"],
  variable: "--font-mono",
  display: "swap",
});

const isLive = process.env.NEXT_PUBLIC_APP_MODE === "live";
const siteUrl = process.env.NEXT_PUBLIC_SITE_URL?.trim();

export const metadata: Metadata = {
  title: isLive
    ? "Cipher | Document Intelligence & Verifiable Retrieval"
    : "Cipher | Enterprise Document Intelligence & Compliance",
  description:
    "Document intelligence, compliance analysis, and hybrid retrieval over PostgreSQL + pgvector.",
  icons: {
    icon: "/favicon.svg",
  },
  metadataBase: siteUrl ? new URL(siteUrl) : undefined,
  openGraph: {
    title: "Cipher | Intelligence beyond the document.",
    description:
      "Extract, retrieve, and uncover insights from complex documents.",
    type: "website",
    images: ["/cipher-og.svg"],
  },
  twitter: {
    card: "summary_large_image",
    title: "Cipher | Intelligence beyond the document.",
    description:
      "Extract, retrieve, and uncover insights from complex documents.",
    images: ["/cipher-og.svg"],
  },
  robots: isLive ? { index: true, follow: true } : { index: false, follow: false },
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html lang="en" className={`dark ${inter.variable} ${jetbrainsMono.variable}`}>
      <body className="min-h-screen bg-canvas font-sans text-text-primary antialiased">
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
