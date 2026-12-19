"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Play,
  Search,
} from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import { CitationEvidencePanel } from "@/components/rag/CitationEvidencePanel";
import { RetrievalTracePanel } from "@/components/rag/RetrievalTracePanel";
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Input,
  Skeleton,
  cn,
  statusTone,
} from "@/components/ui/primitives";
import { demoData } from "@/lib/demo-data";
import type { DemoIntelligenceItem } from "@/types/demo";

const STRATEGY_ORDER = ["hybrid_rerank", "adaptive", "hybrid_rrf", "keyword", "vector"] as const;

const STRATEGY_LABELS: Record<string, string> = {
  hybrid_rerank: "Hybrid + Rerank",
  adaptive: "Adaptive",
  hybrid_rrf: "Hybrid RRF",
  keyword: "Keyword",
  vector: "Vector",
};

const PIPELINE_STAGES = [
  { id: 1, label: "Query", key: "query_analysis_ms" },
  { id: 2, label: "Embed", key: "embedding_ms" },
  { id: 3, label: "Keyword", key: "keyword_ms" },
  { id: 4, label: "Vector", key: "vector_ms" },
  { id: 5, label: "RRF", key: "fusion_ms" },
  { id: 6, label: "Rerank", key: "rerank_ms" },
  { id: 7, label: "Context", key: "context_assembly_ms" },
  { id: 8, label: "Generate", key: "generation_ms" },
  { id: 9, label: "Verify", key: "verification_ms" },
];

function DemoIntelligenceInner() {
  const searchParams = useSearchParams();
  const initialQId = searchParams.get("q");

  const intelQuery = useQuery({
    queryKey: ["demo-intelligence"],
    queryFn: () => demoData.intelligence(),
  });

  const items = useMemo(() => intelQuery.data?.items || [], [intelQuery.data]);
  const [filterText, setFilterText] = useState("");
  const [selectedQId, setSelectedQId] = useState<string>("");
  const [selectedStrategy, setSelectedStrategy] = useState<string>("hybrid_rerank");
  const [traceOpen, setTraceOpen] = useState(false);
  const [activePipelineStage, setActivePipelineStage] = useState<number>(9);
  const [animating, setAnimating] = useState(false);

  const filteredItems = useMemo(() => {
    const q = filterText.trim().toLowerCase();
    if (!q) return items;
    return items.filter(
      (item) =>
        item.question.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q)
    );
  }, [items, filterText]);

  useEffect(() => {
    if (items.length === 0) return;
    if (initialQId && items.some((x) => x.question_id === initialQId)) {
      const found = items.find((x) => x.question_id === initialQId)!;
      setSelectedQId(found.question_id);
      setSelectedStrategy(found.primary_strategy || "hybrid_rerank");
      return;
    }
    if (!selectedQId || !items.some((x) => x.question_id === selectedQId)) {
      setSelectedQId(items[0].question_id);
      setSelectedStrategy(items[0].primary_strategy || "hybrid_rerank");
    }
  }, [items, initialQId, selectedQId]);

  useEffect(() => {
    if (!animating) return;
    if (activePipelineStage >= 9) {
      setAnimating(false);
      return;
    }
    const t = setTimeout(() => {
      setActivePipelineStage((s) => Math.min(9, s + 1));
    }, 200);
    return () => clearTimeout(t);
  }, [animating, activePipelineStage]);

  const activeItem: DemoIntelligenceItem | null = useMemo(
    () => items.find((x) => x.question_id === selectedQId) || filteredItems[0] || null,
    [items, filteredItems, selectedQId]
  );

  const availableStrategies = useMemo(() => {
    if (!activeItem) return [];
    const keys = Object.keys(activeItem.strategy_comparisons);
    return STRATEGY_ORDER.filter((s) => keys.includes(s));
  }, [activeItem]);

  const activeComparison = activeItem
    ? activeItem.strategy_comparisons[selectedStrategy] ||
      activeItem.strategy_comparisons[activeItem.primary_strategy] ||
      Object.values(activeItem.strategy_comparisons)[0] ||
      null
    : null;

  const qa = activeItem?.qa_response || null;

  const replayPipeline = () => {
    setTraceOpen(true);
    setActivePipelineStage(1);
    setAnimating(true);
  };

  return (
    <DemoShell
      title="Intelligence"
      subtitle="Verified RAG answers, page-level citations, and retrieval traces."
    >
      <div className="space-y-4">
        {intelQuery.isError && (
          <ErrorBanner
            message={
              intelQuery.error instanceof Error
                ? intelQuery.error.message
                : "Failed to load demo intelligence fixtures."
            }
          />
        )}

        <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
          {/* Left Prompt Rail */}
          <aside className="min-w-0 space-y-3 xl:col-span-4">
            <div className="cipher-card-specular rounded-xl border border-violet-300/15 bg-surface/85 p-3.5">
              <div className="mb-2.5 flex items-center justify-between text-xs">
                <span className="font-medium text-text-primary">Curated Prompts</span>
                <span className="font-mono text-[11px] text-text-muted">{items.length} presets</span>
              </div>
              <div className="relative mb-2.5">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-text-muted" />
                <Input
                  value={filterText}
                  onChange={(e) => setFilterText(e.target.value)}
                  placeholder="Filter prompts..."
                  className="pl-8 text-xs"
                />
              </div>

              {intelQuery.isLoading ? (
                <div className="space-y-2">
                  <Skeleton className="h-14 w-full" />
                  <Skeleton className="h-14 w-full" />
                  <Skeleton className="h-14 w-full" />
                </div>
              ) : filteredItems.length === 0 ? (
                <EmptyState
                  title="No matching prompts"
                  description="Clear your filter to view all curated scenarios."
                />
              ) : (
                <div className="divide-y divide-border rounded-md border border-border bg-canvas">
                  {filteredItems.map((item) => {
                    const selected = activeItem?.question_id === item.question_id;
                    const status = item.qa_response?.answer_status || "answered";
                    return (
                      <button
                        key={item.question_id}
                        type="button"
                        onClick={() => {
                          setSelectedQId(item.question_id);
                          setSelectedStrategy(item.primary_strategy || "hybrid_rerank");
                          setActivePipelineStage(9);
                          setAnimating(false);
                        }}
                        className={cn(
                          "relative w-full px-3 py-2.5 text-left transition-colors duration-150",
                          selected
                            ? "bg-violet-500/10"
                            : "hover:bg-surface-elevated"
                        )}
                      >
                        {selected && (
                          <span
                            aria-hidden="true"
                            className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-accent-vibrant"
                          />
                        )}
                        <div className="flex items-center justify-between gap-2 text-[11px]">
                          <span className={cn("font-medium", selected ? "text-accent-muted" : "text-text-muted")}>
                            {item.category}
                          </span>
                          <span
                            className={cn(
                              "h-1.5 w-1.5 rounded-full",
                              status === "answered" ? "bg-emerald-400" : "bg-amber-400"
                            )}
                            title={status}
                          />
                        </div>
                        <p className="mt-1 line-clamp-2 text-xs font-medium text-text-primary">
                          {item.question}
                        </p>
                      </button>
                    );
                  })}
                </div>
              )}

              <p className="mt-2.5 text-[11px] leading-snug text-text-muted">
                Precomputed real inference from Cipher Core. Arbitrary free-text prompts require a local Gemini or Ollama key.
              </p>
            </div>
          </aside>

          {/* Main Workspace Canvas: Answer -> Evidence -> Progressive Retrieval Trace */}
          <div className="min-w-0 space-y-5 xl:col-span-8">
            {qa && activeItem ? (
              <>
                {/* Question & Spacious Grounded Answer */}
                <section className="cipher-card-specular rounded-xl border border-violet-300/20 bg-surface/90 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <Badge tone="blue">{activeItem.category}</Badge>
                      <Badge tone={statusTone(qa.answer_status)}>{qa.answer_status}</Badge>
                    </div>
                    <div className="font-mono text-[11px] text-text-muted">
                      {qa.llm_model || "deterministic"} · {qa.retrieval_latency_ms.toFixed(1)} ms ret ·{" "}
                      {qa.generation_latency_ms.toFixed(0)} ms gen
                    </div>
                  </div>

                  <h2 className="mt-4 text-base font-semibold tracking-tight text-text-primary sm:text-lg">
                    {activeItem.question}
                  </h2>

                  <div className="mt-3.5 text-sm leading-7 text-text-primary">
                    {qa.answer}
                  </div>

                  {/* Inline Citation Quick-Jumps */}
                  {qa.citations.length > 0 && (
                    <div className="mt-4 flex flex-wrap items-center gap-2 border-t border-border pt-3">
                      <span className="text-[11px] text-text-muted">Sources:</span>
                      {qa.citations.map((cit, i) => {
                        const page = cit.start_page || 1;
                        return cit.document_id ? (
                          <Link
                            key={cit.citation_id || `inline-${i}`}
                            href={`/demo/documents?doc=${encodeURIComponent(cit.document_id)}&page=${page}`}
                            className="inline-flex items-center gap-1 rounded-md border border-violet-500/25 bg-violet-500/10 px-2 py-0.5 font-mono text-[11px] text-accent-muted transition-colors hover:border-accent-vibrant hover:bg-violet-500/20"
                          >
                            <span>[{i + 1}]</span>
                            <span className="truncate max-w-[160px]">
                              {cit.doc_identifier || cit.document_title || "Document"}
                            </span>
                            <span>p.{page}</span>
                          </Link>
                        ) : null;
                      })}
                    </div>
                  )}

                  {qa.warnings.length > 0 && (
                    <div className="mt-3 flex items-start gap-2 rounded-md border border-amber-500/25 bg-amber-500/10 px-3 py-2 text-xs text-amber-200">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-400" />
                      <span>{qa.warnings.join(" · ")}</span>
                    </div>
                  )}

                  <p className="mt-3 text-[11px] text-text-muted">{qa.disclaimer}</p>
                </section>

                {/* Supporting Evidence & Claim Verification */}
                <CitationEvidencePanel
                  citations={qa.citations}
                  originalAnswer={qa.original_answer}
                  verificationSummary={qa.verification_summary}
                  buildDocumentHref={(docId, page) =>
                    `/demo/documents?doc=${encodeURIComponent(docId)}&page=${page}`
                  }
                />

                {/* Strategy Controls + Expandable Retrieval Pipeline Trace */}
                <section className="cipher-card-specular rounded-xl border border-violet-300/15 bg-surface/90">
                  <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3">
                    <button
                      type="button"
                      onClick={() => setTraceOpen((v) => !v)}
                      className="inline-flex items-center gap-2 text-left text-xs font-medium text-text-primary hover:text-accent-muted"
                    >
                      {traceOpen ? (
                        <ChevronDown className="h-4 w-4 text-text-muted" />
                      ) : (
                        <ChevronRight className="h-4 w-4 text-text-muted" />
                      )}
                      <Activity className="h-4 w-4 text-accent-muted" />
                      <span>Retrieval Strategy &amp; Pipeline Trace</span>
                    </button>

                    <div className="flex flex-wrap items-center gap-1.5">
                      {availableStrategies.map((strategy) => {
                        const cmp = activeItem.strategy_comparisons[strategy];
                        const active = selectedStrategy === strategy;
                        return (
                          <button
                            key={strategy}
                            type="button"
                            onClick={() => {
                              setSelectedStrategy(strategy);
                              setTraceOpen(true);
                            }}
                            className={cn(
                              "rounded-md border px-2.5 py-1 text-xs font-medium transition-colors duration-150",
                              active
                                ? "border-accent-vibrant/60 bg-violet-500/15 text-text-primary"
                                : "border-border bg-canvas text-text-secondary hover:bg-surface-elevated hover:text-text-primary"
                            )}
                          >
                            {STRATEGY_LABELS[strategy] || strategy}{" "}
                            <span className="ml-1 font-mono text-[10px] text-text-muted">
                              {cmp.retrieval_latency_ms.toFixed(0)}ms
                            </span>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {traceOpen && activeComparison && (
                    <div className="space-y-4 border-t border-border p-4">
                      {/* Connected 9-Stage Visual Flow */}
                      <div className="space-y-2.5">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-xs font-medium text-text-secondary">
                            Execution Progression ({STRATEGY_LABELS[activeComparison.strategy] || activeComparison.strategy})
                          </span>
                          <Button variant="secondary" size="sm" onClick={replayPipeline}>
                            <Play className="h-3 w-3" />
                            Replay Stage Execution
                          </Button>
                        </div>

                        <div className="overflow-x-auto pb-1">
                          <div className="flex min-w-[680px] items-center">
                            {PIPELINE_STAGES.map((stage, idx) => {
                              const latencies = activeComparison.trace?.stage_latencies || {};
                              const ms =
                                stage.id === 8
                                  ? qa.generation_latency_ms
                                  : stage.id === 9
                                    ? qa.verification_latency_ms
                                    : latencies[stage.key];
                              const reached = stage.id <= activePipelineStage;
                              return (
                                <React.Fragment key={stage.id}>
                                  {idx > 0 && (
                                    <div
                                      className={cn(
                                        "h-px flex-1 transition-colors duration-200",
                                        reached
                                          ? "bg-gradient-to-r from-[#8B5CF6] to-[#60A5FA]"
                                          : "bg-border"
                                      )}
                                    />
                                  )}
                                  <div
                                    className={cn(
                                      "flex w-[68px] shrink-0 flex-col rounded-md border px-2 py-1.5 transition-all duration-200",
                                      reached
                                        ? "border-violet-500/40 bg-canvas text-text-primary"
                                        : "border-border bg-canvas/50 text-text-muted opacity-50"
                                    )}
                                  >
                                    <div className="flex items-center justify-between gap-1 text-[10px] font-medium">
                                      <span className="truncate">{stage.label}</span>
                                      {reached && (
                                        <CheckCircle2 className="h-2.5 w-2.5 shrink-0 text-accent-muted" />
                                      )}
                                    </div>
                                    <div className="mt-0.5 font-mono text-[10px] text-text-muted">
                                      {typeof ms === "number" ? `${ms.toFixed(1)}ms` : "—"}
                                    </div>
                                  </div>
                                </React.Fragment>
                              );
                            })}
                          </div>
                        </div>
                      </div>

                      {/* Candidate Ranking Shifts */}
                      <div className="rounded-md border border-border bg-canvas">
                        <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-3 py-2 text-xs">
                          <span className="font-medium text-text-primary">
                            Top Ranked Candidates
                          </span>
                          <span className="text-[11px] text-text-muted">
                            Retrieval &amp; rerank scores are uncalibrated ranking signals, not probabilities.
                          </span>
                        </div>
                        <div className="divide-y divide-border">
                          {activeComparison.top_results.slice(0, 5).map((r, idx) => (
                            <div
                              key={`${r.chunk_id}-${idx}`}
                              className="flex flex-col justify-between gap-2 px-3 py-2.5 text-xs sm:flex-row sm:items-center"
                            >
                              <div className="min-w-0 flex-1">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <span className="font-mono text-[11px] font-semibold text-accent-muted">
                                    #{idx + 1}
                                  </span>
                                  <span className="font-medium text-text-primary">
                                    {r.doc_identifier || r.document_title || "Document"}
                                  </span>
                                  <span className="font-mono text-[11px] text-text-muted">
                                    p.{r.start_page}
                                  </span>
                                </div>
                                <p className="mt-0.5 line-clamp-1 text-[11px] text-text-secondary">
                                  {r.excerpt}
                                </p>
                              </div>
                              <div className="flex shrink-0 items-center gap-3 font-mono text-[11px] text-text-muted">
                                <span>
                                  vec {r.vector_rank ? `#${r.vector_rank}` : "—"} · kw{" "}
                                  {r.keyword_rank ? `#${r.keyword_rank}` : "—"} · rrf{" "}
                                  {r.rrf_rank ? `#${r.rrf_rank}` : "—"}
                                </span>
                                <Link
                                  href={`/demo/documents?doc=${encodeURIComponent(r.document_id)}&page=${r.start_page}`}
                                  className="inline-flex items-center gap-1 font-sans text-xs font-medium text-accent-muted hover:underline"
                                >
                                  Inspect <ArrowRight className="h-3 w-3" />
                                </Link>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>

                      {activeComparison.trace && <RetrievalTracePanel trace={activeComparison.trace} />}
                    </div>
                  )}
                </section>
              </>
            ) : (
              <Skeleton className="h-96 w-full" />
            )}
          </div>
        </div>
      </div>
    </DemoShell>
  );
}

export default function DemoIntelligencePage() {
  return (
    <Suspense
      fallback={
        <DemoShell title="Intelligence">
          <Skeleton className="h-96 w-full" />
        </DemoShell>
      }
    >
      <DemoIntelligenceInner />
    </Suspense>
  );
}
