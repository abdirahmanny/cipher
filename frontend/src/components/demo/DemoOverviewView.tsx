"use client";

import React, { useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  ArrowRight,
  ChevronDown,
  ChevronRight,
  FileText,
  Info,
  Search,
  ShieldAlert,
} from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import { Badge, Button, ErrorBanner, Skeleton, statusTone } from "@/components/ui/primitives";
import { demoData } from "@/lib/demo-data";

const REPRESENTATIVE_FLOWS = [
  {
    label: "Conflicting CoA metadata",
    detail: "COA-CONF-2026-101 · Competing dates & assay values",
    href: "/demo/intelligence?q=demo_q_conflict",
  },
  {
    label: "Mixed digital + scanned OCR",
    detail: "SDS-P5-0055 · Page 2 Tesseract extraction",
    href: "/demo/intelligence?q=demo_q_semantic",
  },
  {
    label: "Multi-document comparison",
    detail: "COA-NVB-2026-014 vs. R2 · Hybrid reranked trace",
    href: "/demo/intelligence?q=demo_q_multi_doc",
  },
  {
    label: "Expired vendor certificate",
    detail: "VC-EXP-2020-044 · Deterministic rule triage",
    href: "/demo/compliance",
  },
];

export function DemoOverviewView() {
  const [showDisclosure, setShowDisclosure] = useState(false);

  const overviewQuery = useQuery({
    queryKey: ["demo-overview"],
    queryFn: () => demoData.overview(),
  });

  const evalQuery = useQuery({
    queryKey: ["demo-evaluation"],
    queryFn: () => demoData.evaluation(),
  });

  const data = overviewQuery.data;
  const sm = data?.showcase_metrics;
  const full = data?.full_benchmark_scope;

  const evalP5 = evalQuery.data?.phase5 as Record<string, unknown> | undefined;
  const heldout = evalP5?.heldout_retrieval as Record<string, unknown> | undefined;
  const strategySummaries = heldout?.strategy_summaries as Record<string, Record<string, unknown>> | undefined;
  const rerankAdapt = evalP5?.reranker_and_adaptive as Record<string, unknown> | undefined;
  const heldoutAdaptive = rerankAdapt?.heldout_adaptive as Record<string, unknown> | undefined;

  const retrievalChartData = React.useMemo(() => {
    const out: Array<{ name: string; r5: number; mrr: number }> = [];
    const order = [
      ["keyword", "Keyword"],
      ["vector", "Vector"],
      ["hybrid_rrf", "Hybrid RRF"],
      ["hybrid_rerank", "Hybrid Rerank"],
    ];
    if (strategySummaries) {
      for (const [key, label] of order) {
        const row = strategySummaries[key];
        if (row) {
          out.push({
            name: label,
            r5: Number(row.recall_at_5 ?? 0),
            mrr: Number(row.mrr ?? 0),
          });
        }
      }
    }
    if (heldoutAdaptive) {
      out.push({
        name: "Adaptive",
        r5: Number(heldoutAdaptive.recall_at_5 ?? 0),
        mrr: Number(heldoutAdaptive.mrr ?? 0),
      });
    }
    return out;
  }, [strategySummaries, heldoutAdaptive]);

  const docTypeRows = sm
    ? Object.entries(sm.doc_type_distribution).sort((a, b) => b[1] - a[1])
    : [];

  return (
    <DemoShell title="Overview">
      <div className="space-y-6">
        {/* Product Introduction & Primary Actions */}
        <section className="flex flex-col justify-between gap-4 border-b border-border pb-6 md:flex-row md:items-end">
          <div className="space-y-1.5">
            <h2 className="text-2xl font-semibold tracking-tight text-text-primary">Cipher</h2>
            <p className="text-sm text-text-secondary">
              Document intelligence, compliance analysis, and hybrid retrieval.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2.5">
            <Link href="/demo/intelligence">
              <Button variant="primary" size="md">
                <Search className="h-4 w-4" />
                Explore Intelligence
              </Button>
            </Link>
            <Link href="/demo/documents">
              <Button variant="secondary" size="md">
                <FileText className="h-4 w-4" />
                Browse Documents
              </Button>
            </Link>
          </div>
        </section>

        {/* Compact Showcase Disclosure */}
        <div className="rounded-lg border border-border bg-surface px-3.5 py-2.5 text-xs">
          <button
            type="button"
            onClick={() => setShowDisclosure((v) => !v)}
            className="flex w-full items-center justify-between gap-2 text-left text-text-secondary transition-colors hover:text-text-primary"
          >
            <span className="flex items-center gap-2">
              <Info className="h-3.5 w-3.5 shrink-0 text-accent-muted" />
              <span>
                Public demo running real exported outputs across 9 synthetic PDFs and precomputed traces.
              </span>
            </span>
            <span className="inline-flex shrink-0 items-center gap-1 text-[11px] font-medium text-accent-muted">
              Details
              {showDisclosure ? (
                <ChevronDown className="h-3.5 w-3.5" />
              ) : (
                <ChevronRight className="h-3.5 w-3.5" />
              )}
            </span>
          </button>
          {showDisclosure && (
            <p className="mt-2 border-t border-border pt-2 text-[11px] leading-relaxed text-text-muted">
              PDF viewing, filtering, citation navigation, and benchmark inspection execute in the browser from
              sanitized static exports. RAG answers and 5-strategy retrieval traces are precomputed from Cipher Core
              (zero fabricated responses); live PDF uploads, OCR workers, and auth require the local Docker stack.
            </p>
          )}
        </div>

        {overviewQuery.isError && (
          <ErrorBanner
            message={
              overviewQuery.error instanceof Error
                ? overviewQuery.error.message
                : "Failed to load demo overview fixture."
            }
          />
        )}

        {/* Clean 4-Metric Row (Showcase vs Full Benchmark Clearly Separated) */}
        <section className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <div className="rounded-lg border border-border bg-surface p-4">
            <div className="text-xs text-text-muted">Documents</div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="font-mono text-2xl font-semibold tracking-tight text-text-primary">
                {sm ? `${sm.total_documents}` : "9"}
              </span>
              <span className="text-xs text-text-secondary">showcase</span>
            </div>
            <div className="mt-1 text-[11px] text-text-muted">
              {full ? `${full.phase5_documents} PDFs` : "105 PDFs"} in full benchmark corpus
            </div>
          </div>

          <div className="rounded-lg border border-border bg-surface p-4">
            <div className="text-xs text-text-muted">Indexed Chunks</div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="font-mono text-2xl font-semibold tracking-tight text-text-primary">
                {sm ? `${sm.total_chunks}` : "14"}
              </span>
              <span className="text-xs text-text-secondary">showcase</span>
            </div>
            <div className="mt-1 text-[11px] text-text-muted">
              {full ? `${full.phase5_chunks.toLocaleString()}` : "1,553"} chunks across benchmark corpus
            </div>
          </div>

          <div className="rounded-lg border border-border bg-surface p-4">
            <div className="text-xs text-text-muted">Retrieval Performance</div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="font-mono text-2xl font-semibold tracking-tight text-accent-muted">
                1.000
              </span>
              <span className="text-xs text-text-secondary">Recall@5</span>
            </div>
            <div className="mt-1 text-[11px] text-text-muted">
              0.9964 MRR · Hybrid rerank (vs 0.575 vector)
            </div>
          </div>

          <div className="rounded-lg border border-border bg-surface p-4">
            <div className="text-xs text-text-muted">Compliance Findings</div>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="font-mono text-2xl font-semibold tracking-tight text-text-primary">
                {sm ? `${sm.open_findings}` : "8"}
              </span>
              <span className="text-xs text-text-secondary">
                {sm ? `${sm.high_severity_findings} high` : "3 high"}
              </span>
            </div>
            <div className="mt-1 text-[11px] text-text-muted">
              {full ? `${full.phase5_compliance_cases}` : "105"} labeled benchmark evaluation cases
            </div>
          </div>
        </section>

        {/* Visual Breakdown + Quick Workflows */}
        {overviewQuery.isLoading || !sm ? (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            <Skeleton className="h-64 w-full lg:col-span-7" />
            <Skeleton className="h-64 w-full lg:col-span-5" />
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* Benchmark Retrieval Chart */}
            <div className="rounded-lg border border-border bg-surface p-4 lg:col-span-7">
              <div className="mb-3 flex items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-medium text-text-primary">
                    Retrieval Accuracy by Strategy
                  </h3>
                  <p className="text-xs text-text-muted">
                    Held-out evaluation across 140 answerable queries (1,553 chunks)
                  </p>
                </div>
                <Link
                  href="/demo/evaluation"
                  className="text-xs font-medium text-accent-muted hover:underline"
                >
                  Full benchmarks →
                </Link>
              </div>
              <div className="h-56 w-full">
                {retrievalChartData.length > 0 ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={retrievalChartData}>
                      <CartesianGrid stroke="#262140" strokeDasharray="3 3" vertical={false} />
                      <XAxis dataKey="name" tick={{ fill: "#B8B2D8", fontSize: 11 }} />
                      <YAxis domain={[0, 1]} tick={{ fill: "#837CAE", fontSize: 11 }} />
                      <Tooltip
                        contentStyle={{
                          backgroundColor: "#161428",
                          borderColor: "#38305E",
                          borderRadius: 8,
                          fontSize: 12,
                          color: "#F5F3FF",
                        }}
                      />
                      <Bar
                        dataKey="r5"
                        name="Recall@5"
                        fill="#7C3AED"
                        radius={[4, 4, 0, 0]}
                        isAnimationActive={false}
                      />
                      <Bar
                        dataKey="mrr"
                        name="MRR"
                        fill="#A78BFA"
                        radius={[4, 4, 0, 0]}
                        isAnimationActive={false}
                      />
                    </BarChart>
                  </ResponsiveContainer>
                ) : (
                  <Skeleton className="h-full w-full" />
                )}
              </div>
            </div>

            {/* Corpus Composition & Representative Workflows */}
            <div className="flex flex-col justify-between gap-4 rounded-lg border border-border bg-surface p-4 lg:col-span-5">
              <div>
                <div className="mb-2.5 flex items-center justify-between">
                  <h3 className="text-sm font-medium text-text-primary">Showcase Corpus</h3>
                  <div className="flex items-center gap-1.5 text-xs">
                    <Badge tone={statusTone("high")}>
                      <ShieldAlert className="h-3 w-3" />
                      {sm.compliance_severity_distribution.high ?? 0} High
                    </Badge>
                    <Badge tone={statusTone("medium")}>
                      {sm.compliance_severity_distribution.medium ?? 0} Med
                    </Badge>
                    <Badge tone="neutral">{sm.compliance_severity_distribution.low ?? 0} Low</Badge>
                  </div>
                </div>
                <div className="space-y-1.5">
                  {docTypeRows.slice(0, 5).map(([type, count]) => (
                    <div key={type} className="flex items-center justify-between text-xs">
                      <span className="capitalize text-text-secondary">{type.replace(/_/g, " ")}</span>
                      <span className="font-mono text-text-primary">{count}</span>
                    </div>
                  ))}
                </div>
              </div>

              <div className="border-t border-border pt-3">
                <div className="mb-2 text-xs font-medium text-text-muted">Quick Inspect</div>
                <div className="divide-y divide-border rounded-md border border-border bg-canvas">
                  {REPRESENTATIVE_FLOWS.map((flow) => (
                    <Link
                      key={flow.href}
                      href={flow.href}
                      className="group flex items-center justify-between gap-2 px-3 py-2 text-xs transition-colors hover:bg-surface-elevated"
                    >
                      <div className="min-w-0">
                        <div className="truncate font-medium text-text-primary group-hover:text-accent-muted">
                          {flow.label}
                        </div>
                        <div className="truncate text-[11px] text-text-muted">{flow.detail}</div>
                      </div>
                      <ArrowRight className="h-3.5 w-3.5 shrink-0 text-text-muted transition-transform group-hover:translate-x-0.5 group-hover:text-accent-muted" />
                    </Link>
                  ))}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>
    </DemoShell>
  );
}
