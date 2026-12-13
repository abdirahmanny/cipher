"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowRight,
  BarChart3,
  CheckCircle2,
  Database,
  ExternalLink,
  FileText,
  GitBranch,
  Layers,
  PlaySquare,
  Search,
  ShieldAlert,
} from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import {
  Badge,
  Button,
  Card,
  ErrorBanner,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";
import { demoData, GITHUB_REPO_URL } from "@/lib/demo-data";

const TOUR_STEPS = [
  {
    step: "01",
    title: "Inspect PDF + OCR Provenance",
    href: "/demo/documents",
    detail: "Open 9 synthetic PDFs in PDF.js with page-level extraction method, Tesseract OCR telemetry, and metadata provenance.",
  },
  {
    step: "02",
    title: "Explore Hybrid RAG & Citations",
    href: "/demo/intelligence",
    detail: "Switch between Keyword, Vector, Hybrid RRF, BGE Rerank, and Adaptive traces with direct citation jumps to exact PDF pages.",
  },
  {
    step: "03",
    title: "Audit Deterministic Compliance",
    href: "/demo/compliance",
    detail: "Filter expired certificates, conflicting CoA metadata, and ambiguous classifications with evidence excerpts and page links.",
  },
  {
    step: "04",
    title: "Review Phase 5 Benchmarks",
    href: "/demo/evaluation",
    detail: "Inspect reproducible 105-doc / 1,553-chunk retrieval curves, CPU threading wins, OCR CER/WER, and honest limitations.",
  },
];

export function DemoOverviewView() {
  const overviewQuery = useQuery({
    queryKey: ["demo-overview"],
    queryFn: () => demoData.overview(),
  });

  const data = overviewQuery.data;
  const sm = data?.showcase_metrics;
  const full = data?.full_benchmark_scope;

  const docTypeChartData = sm
    ? Object.entries(sm.doc_type_distribution).map(([name, count]) => ({
        name: name.replace(/_/g, " "),
        count,
      }))
    : [];

  const severityChartData = sm
    ? [
        { name: "High", count: sm.compliance_severity_distribution.high ?? 0, fill: "#ef4444" },
        { name: "Medium", count: sm.compliance_severity_distribution.medium ?? 0, fill: "#f59e0b" },
        { name: "Low", count: sm.compliance_severity_distribution.low ?? 0, fill: "#38bdf8" },
      ]
    : [];

  return (
    <DemoShell
      title="Cipher Live"
      subtitle="Interactive public showcase powered by sanitized Phase 6 exports from Cipher Core."
      actions={
        <div className="flex flex-wrap items-center gap-2">
          <Link href="/demo/walkthrough">
            <Button variant="secondary" size="sm">
              <PlaySquare className="h-3.5 w-3.5" />
              Watch Walkthrough
            </Button>
          </Link>
          <a href={GITHUB_REPO_URL} target="_blank" rel="noreferrer">
            <Button variant="ghost" size="sm">
              <ExternalLink className="h-3.5 w-3.5" />
              GitHub
            </Button>
          </a>
        </div>
      }
    >
      <div className="space-y-5">
        {/* Hero Entry Card */}
        <Card className="border-blue-500/30 bg-surface p-5">
          <div className="grid grid-cols-1 gap-5 lg:grid-cols-12">
            <div className="space-y-3 lg:col-span-8">
              <div className="flex flex-wrap items-center gap-2">
                <Badge tone="blue">Flagship AI Engineering Portfolio</Badge>
                <Badge tone="green">$0 Local Infrastructure</Badge>
                <Badge tone="neutral">Synthetic Regulatory Corpus</Badge>
              </div>
              <h2 className="text-xl font-semibold tracking-tight text-text-primary">
                Verifiable Document Intelligence, Deterministic Compliance &amp; Hybrid RAG
              </h2>
              <p className="max-w-3xl text-xs leading-relaxed text-text-secondary">
                Cipher Core runs as a modular FastAPI + Next.js + PostgreSQL 16 (pgvector) monolith combining
                PyMuPDF/OCR routing, deterministic compliance rule checks, BGE-small local embeddings,
                weighted GIN full-text search, Reciprocal Rank Fusion, BGE cross-encoder reranking, and
                claim-level citation verification. This public showcase lets you inspect real exported PDFs,
                citations, ranking traces, and benchmark artifacts without running Docker.
              </p>
              <div className="flex flex-wrap items-center gap-2.5 pt-1">
                <Link href="/demo/intelligence">
                  <Button variant="primary" size="md">
                    <Search className="h-4 w-4" />
                    Launch Intelligence &amp; Traces
                  </Button>
                </Link>
                <Link href="/demo/documents">
                  <Button variant="secondary" size="md">
                    <FileText className="h-4 w-4" />
                    Inspect 9 Curated PDFs
                  </Button>
                </Link>
                <Link href="/demo/architecture">
                  <Button variant="ghost" size="md">
                    <GitBranch className="h-4 w-4" />
                    Architecture &amp; Core vs Live
                  </Button>
                </Link>
              </div>
            </div>

            <div className="space-y-2 rounded border border-border bg-canvas p-3.5 text-xs lg:col-span-4">
              <div className="font-semibold uppercase tracking-wider text-text-secondary">
                Public Demo Boundary
              </div>
              <div className="space-y-1.5 text-[11px] text-text-secondary">
                <div className="flex items-start gap-2">
                  <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-emerald-400" />
                  <span>
                    <strong className="text-text-primary">Live UI Exploration:</strong> Real PDF.js rendering,
                    citation-to-page navigation, filterable compliance findings, and Phase 5 charts.
                  </span>
                </div>
                <div className="flex items-start gap-2">
                  <Layers className="mt-0.5 h-3.5 w-3.5 shrink-0 text-blue-400" />
                  <span>
                    <strong className="text-text-primary">Precomputed Outputs:</strong> RAG answers and 5-strategy
                    ranking traces are frozen real exports from Cipher Core (zero fabricated responses).
                  </span>
                </div>
                <div className="flex items-start gap-2">
                  <Database className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                  <span>
                    <strong className="text-text-primary">Core-Only Actions:</strong> PDF uploads, live OCR, auth,
                    and Postgres mutations run exclusively in the local Docker stack.
                  </span>
                </div>
              </div>
            </div>
          </div>
        </Card>

        {overviewQuery.isError && (
          <ErrorBanner
            message={
              overviewQuery.error instanceof Error
                ? overviewQuery.error.message
                : "Failed to load demo overview fixture."
            }
          />
        )}

        {/* Phase 5 Verified Benchmark Highlight Strip */}
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Card className="p-4">
            <div className="text-[11px] uppercase tracking-wider text-text-muted">
              Full Benchmark Corpus
            </div>
            <div className="mt-1 font-mono text-2xl font-semibold text-text-primary">
              {full ? `${full.phase5_documents} PDFs` : "105 PDFs"}
            </div>
            <div className="mt-1 text-[11px] text-text-secondary">
              {full
                ? `${full.phase5_chunks.toLocaleString()} indexed chunks · ${full.phase5_heldout_questions} held-out Qs`
                : "1,553 chunks · 166 Qs"}
            </div>
          </Card>

          <Card className="p-4">
            <div className="text-[11px] uppercase tracking-wider text-text-muted">
              Hybrid Rerank Held-Out
            </div>
            <div className="mt-1 font-mono text-2xl font-semibold text-emerald-400">
              1.000 R@5
            </div>
            <div className="mt-1 text-[11px] text-text-secondary">
              MRR 0.9964 · nDCG@5 0.9901 (vs Vector 0.575 R@5)
            </div>
          </Card>

          <Card className="p-4">
            <div className="text-[11px] uppercase tracking-wider text-text-muted">
              Live Gemini Citation Validity
            </div>
            <div className="mt-1 font-mono text-2xl font-semibold text-blue-300">
              100%
            </div>
            <div className="mt-1 text-[11px] text-text-secondary">
              93.75% fact match across 8 live probes (gemini-3.5-flash-lite)
            </div>
          </Card>

          <Card className="p-4">
            <div className="text-[11px] uppercase tracking-wider text-text-muted">
              Showcase Subset Live Here
            </div>
            <div className="mt-1 font-mono text-2xl font-semibold text-text-primary">
              {sm ? `${sm.total_documents} Docs` : "9 Docs"}
            </div>
            <div className="mt-1 text-[11px] text-text-secondary">
              {sm
                ? `${sm.total_chunks} chunks · ${sm.open_findings} findings (${sm.high_severity_findings} high)`
                : "Curated interactive fixtures"}
            </div>
          </Card>
        </div>

        {/* Showcase KPIs + Charts */}
        {overviewQuery.isLoading || !sm ? (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Skeleton className="h-64 w-full" />
            <Skeleton className="h-64 w-full" />
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card className="p-4">
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Showcase Document Types ({sm.total_documents} Curated PDFs)
                  </h3>
                  <p className="text-[11px] text-text-muted">
                    Includes digital CoAs, mixed/scanned OCR docs, conflicting metadata &amp; bundled packet.
                  </p>
                </div>
                <FileText className="h-4 w-4 text-text-muted" />
              </div>
              <div className="h-52 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={docTypeChartData} layout="vertical" margin={{ left: 20, right: 16 }}>
                    <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" horizontal={false} />
                    <XAxis type="number" allowDecimals={false} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <YAxis
                      type="category"
                      dataKey="name"
                      width={130}
                      tick={{ fill: "#cbd5e1", fontSize: 10 }}
                    />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0f172a",
                        borderColor: "#334155",
                        fontSize: 12,
                      }}
                    />
                    <Bar dataKey="count" fill="#3b82f6" radius={[0, 4, 4, 0]} isAnimationActive={false} />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>

            <Card className="p-4">
              <div className="mb-3 flex items-center justify-between">
                <div>
                  <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Showcase Compliance Severity &amp; Status ({sm.open_findings} Findings)
                  </h3>
                  <p className="text-[11px] text-text-muted">
                    Deterministic policy checks across the 9 curated showcase files.
                  </p>
                </div>
                <ShieldAlert className="h-4 w-4 text-text-muted" />
              </div>
              <div className="mb-3 flex flex-wrap gap-2 text-xs">
                {Object.entries(sm.status_distribution).map(([status, count]) => (
                  <Badge key={status} tone={statusTone(status)}>
                    {status}: {count}
                  </Badge>
                ))}
                <Badge tone="neutral">Indexed: {sm.indexed_documents}/{sm.total_documents}</Badge>
              </div>
              <div className="h-44 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={severityChartData}>
                    <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" vertical={false} />
                    <XAxis dataKey="name" tick={{ fill: "#cbd5e1", fontSize: 11 }} />
                    <YAxis allowDecimals={false} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                    <Tooltip
                      contentStyle={{
                        backgroundColor: "#0f172a",
                        borderColor: "#334155",
                        fontSize: 12,
                      }}
                    />
                    <Bar dataKey="count" radius={[4, 4, 0, 0]} isAnimationActive={false}>
                      {severityChartData.map((entry) => (
                        <Cell key={entry.name} fill={entry.fill} />
                      ))}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </Card>
          </div>
        )}

        {/* Reviewer Guided Tour */}
        <Card className="p-4">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
              2-Minute Reviewer Tour
            </h3>
            <BarChart3 className="h-4 w-4 text-text-muted" />
          </div>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-4">
            {TOUR_STEPS.map((item) => (
              <Link
                key={item.step}
                href={item.href}
                className="group flex flex-col justify-between rounded border border-border bg-canvas p-3.5 transition-colors hover:border-blue-500/50 hover:bg-surface-elevated"
              >
                <div>
                  <div className="font-mono text-[10px] font-semibold text-accent-muted">
                    STEP {item.step}
                  </div>
                  <div className="mt-1 text-xs font-semibold text-text-primary group-hover:text-blue-300">
                    {item.title}
                  </div>
                  <p className="mt-1.5 text-[11px] leading-relaxed text-text-secondary">
                    {item.detail}
                  </p>
                </div>
                <div className="mt-3 flex items-center gap-1 text-[11px] font-medium text-accent-muted">
                  Open section
                  <ArrowRight className="h-3 w-3 transition-transform group-hover:translate-x-0.5" />
                </div>
              </Link>
            ))}
          </div>
        </Card>
      </div>
    </DemoShell>
  );
}
