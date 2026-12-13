"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  GitCompare,
  Info,
  Play,
  Search,
  Sparkles,
} from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import { CitationEvidencePanel } from "@/components/rag/CitationEvidencePanel";
import { RetrievalTracePanel } from "@/components/rag/RetrievalTracePanel";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Input,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";
import { demoData } from "@/lib/demo-data";
import type { DemoIntelligenceItem } from "@/types/demo";

const STRATEGY_ORDER = ["keyword", "vector", "hybrid_rrf", "hybrid_rerank", "adaptive"] as const;

const STRATEGY_LABELS: Record<string, string> = {
  keyword: "Keyword (FTS)",
  vector: "Vector (pgvector)",
  hybrid_rrf: "Hybrid RRF (k=60)",
  hybrid_rerank: "Hybrid + BGE Rerank",
  adaptive: "Adaptive Hybrid",
};

const PIPELINE_STAGES = [
  { id: 1, label: "1. Query Analysis", key: "query_analysis_ms" },
  { id: 2, label: "2. Query Embedding", key: "embedding_ms" },
  { id: 3, label: "3. Keyword FTS", key: "keyword_ms" },
  { id: 4, label: "4. pgvector Search", key: "vector_ms" },
  { id: 5, label: "5. RRF Fusion (k=60)", key: "fusion_ms" },
  { id: 6, label: "6. Cross-Encoder Rerank", key: "rerank_ms" },
  { id: 7, label: "7. Context Assembly", key: "context_assembly_ms" },
  { id: 8, label: "8. LLM Generation", key: "generation_ms" },
  { id: 9, label: "9. Claim Verification", key: "verification_ms" },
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
    }, 320);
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
    setActivePipelineStage(1);
    setAnimating(true);
  };

  return (
    <DemoShell
      title="Intelligence & Retrieval Trace Explorer"
      subtitle="Inspect real precomputed RAG answers, page citations, insufficient-evidence refusals, and multi-strategy rank transitions."
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-blue-500/30 bg-blue-950/20 px-3.5 py-2.5 text-xs text-blue-200">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 shrink-0 text-blue-400" />
            <span>
              <strong>Precomputed Real Inference:</strong> Select any curated benchmark scenario below to inspect
              authentic Cipher Core answers and actual PostgreSQL/BGE retrieval traces without exposing API keys or live
              database credentials.
            </span>
          </div>
          <Badge tone="neutral">7 Curated Scenarios × 5 Strategies</Badge>
        </div>

        {intelQuery.isError && (
          <ErrorBanner
            message={
              intelQuery.error instanceof Error
                ? intelQuery.error.message
                : "Failed to load demo intelligence fixtures."
            }
          />
        )}

        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          {/* Curated Question Selector */}
          <Card className="p-3.5 xl:col-span-4">
            <div className="mb-2.5 flex items-center justify-between">
              <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                Curated Query Scenarios
              </h2>
              <Search className="h-3.5 w-3.5 text-text-muted" />
            </div>
            <Input
              value={filterText}
              onChange={(e) => setFilterText(e.target.value)}
              placeholder="Filter curated questions..."
              className="mb-3"
            />
            {intelQuery.isLoading ? (
              <div className="space-y-2">
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
                <Skeleton className="h-16 w-full" />
              </div>
            ) : filteredItems.length === 0 ? (
              <EmptyState
                title="No matching scenario"
                description="Clear the filter to browse all 7 curated RAG scenarios."
              />
            ) : (
              <div className="space-y-2">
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
                      className={`w-full rounded border p-2.5 text-left text-xs transition-colors ${
                        selected
                          ? "border-blue-500/60 bg-blue-950/25"
                          : "border-border bg-canvas hover:bg-surface-elevated"
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <Badge tone="blue">{item.category}</Badge>
                        <Badge tone={statusTone(status)}>{status}</Badge>
                      </div>
                      <p className="mt-1.5 font-medium text-text-primary">{item.question}</p>
                    </button>
                  );
                })}
              </div>
            )}
          </Card>

          {/* Answer + Citations + Cross-Strategy Rank Visualizer */}
          <div className="space-y-4 xl:col-span-8">
            {qa && activeItem && (
              <>
                <Card className="p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
                    <div>
                      <div className="flex flex-wrap items-center gap-1.5">
                        <Badge tone="blue">{activeItem.category}</Badge>
                        <Badge tone={statusTone(qa.answer_status)}>{qa.answer_status}</Badge>
                        <Badge tone="neutral">
                          {qa.llm_provider || "exported"}/{qa.llm_model || "deterministic"}
                        </Badge>
                      </div>
                      <h3 className="mt-2 text-sm font-semibold text-text-primary">
                        {activeItem.question}
                      </h3>
                    </div>
                    <div className="text-right font-mono text-[11px] text-text-muted">
                      <div>Retrieval: {qa.retrieval_latency_ms.toFixed(1)} ms</div>
                      <div>
                        Gen: {qa.generation_latency_ms.toFixed(1)} ms · Verify:{" "}
                        {qa.verification_latency_ms.toFixed(1)} ms
                      </div>
                    </div>
                  </div>

                  <div className="mt-3 rounded border border-border bg-canvas p-3.5 text-xs leading-relaxed text-text-primary">
                    {qa.answer}
                  </div>

                  {qa.warnings.length > 0 && (
                    <div className="mt-2.5 flex items-start gap-2 rounded border border-amber-700/40 bg-amber-950/25 p-2.5 text-[11px] text-amber-200">
                      <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                      <span>{qa.warnings.join(" · ")}</span>
                    </div>
                  )}

                  <div className="mt-3 text-[11px] text-text-muted">
                    {qa.disclaimer} Click any citation below to inspect the referenced page in the PDF viewer.
                  </div>
                </Card>

                <CitationEvidencePanel
                  citations={qa.citations}
                  originalAnswer={qa.original_answer}
                  verificationSummary={qa.verification_summary}
                  buildDocumentHref={(docId, page) =>
                    `/demo/documents?doc=${encodeURIComponent(docId)}&page=${page}`
                  }
                />

                {/* Strategy Comparison + Interactive 9-Stage Pipeline */}
                <Card className="p-4">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
                    <div className="flex items-center gap-2">
                      <GitCompare className="h-4 w-4 text-accent-muted" />
                      <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                        Retrieval Strategy &amp; 9-Stage Pipeline Inspector
                      </h3>
                    </div>
                    <Button variant="secondary" size="sm" onClick={replayPipeline}>
                      <Play className="h-3 w-3" />
                      Animate Stage Execution
                    </Button>
                  </div>

                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {availableStrategies.map((strategy) => {
                      const cmp = activeItem.strategy_comparisons[strategy];
                      const active = selectedStrategy === strategy;
                      return (
                        <button
                          key={strategy}
                          type="button"
                          onClick={() => setSelectedStrategy(strategy)}
                          className={`rounded border px-2.5 py-1.5 text-left text-xs transition-colors ${
                            active
                              ? "border-blue-500 bg-blue-950/40 text-blue-200"
                              : "border-border bg-canvas text-text-secondary hover:bg-surface-elevated"
                          }`}
                        >
                          <div className="font-medium">{STRATEGY_LABELS[strategy] || strategy}</div>
                          <div className="font-mono text-[10px] text-text-muted">
                            {cmp.retrieval_latency_ms.toFixed(1)} ms
                            {cmp.rerank_fallback_used ? " (fallback)" : ""}
                          </div>
                        </button>
                      );
                    })}
                  </div>

                  {/* 9-Stage Stepper */}
                  {activeComparison && (
                    <div className="mt-4 space-y-3">
                      <div className="grid grid-cols-3 gap-1.5 sm:grid-cols-5 lg:grid-cols-9">
                        {PIPELINE_STAGES.map((stage) => {
                          const latencies = activeComparison.trace?.stage_latencies || {};
                          const ms =
                            stage.id === 8
                              ? qa.generation_latency_ms
                              : stage.id === 9
                                ? qa.verification_latency_ms
                                : latencies[stage.key];
                          const reached = stage.id <= activePipelineStage;
                          return (
                            <div
                              key={stage.id}
                              className={`rounded border p-2 text-[10px] transition-all ${
                                reached
                                  ? "border-blue-500/40 bg-surface-elevated text-text-primary"
                                  : "border-border bg-canvas text-text-muted opacity-50"
                              }`}
                            >
                              <div className="flex items-center justify-between gap-1 font-medium">
                                <span className="truncate">{stage.label}</span>
                                {reached && <CheckCircle2 className="h-3 w-3 shrink-0 text-emerald-400" />}
                              </div>
                              <div className="mt-1 font-mono text-text-muted">
                                {typeof ms === "number" ? `${ms.toFixed(1)} ms` : "—"}
                              </div>
                            </div>
                          );
                        })}
                      </div>

                      <div className="rounded border border-border bg-canvas p-3">
                        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 text-xs">
                          <span className="font-semibold text-text-primary">
                            Top Retrieved Chunks ({STRATEGY_LABELS[activeComparison.strategy] || activeComparison.strategy})
                          </span>
                          <span className="font-mono text-[10px] text-text-muted">
                            Note: Similarity, RRF, and cross-encoder logit scores are ranking signals — not calibrated
                            confidence probabilities.
                          </span>
                        </div>
                        <div className="space-y-2">
                          {activeComparison.top_results.slice(0, 5).map((r, idx) => (
                            <div
                              key={`${r.chunk_id}-${idx}`}
                              className="flex flex-col justify-between gap-2 rounded border border-border bg-surface p-2.5 text-xs sm:flex-row sm:items-center"
                            >
                              <div className="min-w-0 flex-1">
                                <div className="flex flex-wrap items-center gap-1.5">
                                  <Badge tone="blue">#{idx + 1}</Badge>
                                  <span className="font-semibold text-text-primary">
                                    {r.document_title || r.doc_identifier || "Document"}
                                  </span>
                                  {r.doc_identifier && (
                                    <span className="font-mono text-[10px] text-accent-muted">
                                      {r.doc_identifier}
                                    </span>
                                  )}
                                  <span className="font-mono text-[10px] text-text-muted">
                                    pp.{r.start_page}–{r.end_page}
                                  </span>
                                </div>
                                <p className="mt-1 line-clamp-2 text-[11px] text-text-secondary">
                                  {r.excerpt}
                                </p>
                              </div>
                              <div className="flex shrink-0 flex-col items-end gap-1 font-mono text-[10px] text-text-muted">
                                <div>
                                  vec: {r.vector_rank ? `#${r.vector_rank}` : "—"} ({r.similarity_score.toFixed(3)}) · kw:{" "}
                                  {r.keyword_rank ? `#${r.keyword_rank}` : "—"}
                                </div>
                                <div>
                                  rrf: {r.rrf_rank ? `#${r.rrf_rank}` : "—"} · rerank:{" "}
                                  {r.rerank_score !== null && r.rerank_score !== undefined
                                    ? r.rerank_score.toFixed(3)
                                    : "—"}
                                </div>
                                <Link
                                  href={`/demo/documents?doc=${encodeURIComponent(r.document_id)}&page=${r.start_page}`}
                                  className="inline-flex items-center gap-1 text-accent-muted hover:underline"
                                >
                                  Open PDF page <ArrowRight className="h-3 w-3" />
                                </Link>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>

                      {activeComparison.trace && <RetrievalTracePanel trace={activeComparison.trace} />}
                    </div>
                  )}
                </Card>

                <Card className="border-border bg-surface p-3.5 text-xs text-text-secondary">
                  <div className="flex items-center gap-2 font-medium text-text-primary">
                    <Sparkles className="h-3.5 w-3.5 text-accent-muted" />
                    Cross-Strategy Ranking Takeaways
                  </div>
                  <p className="mt-1 text-[11px] text-text-muted">
                    Notice how dense Vector search can miss exact batch or CoA identifiers (`exact_identifier`), whereas
                    PostgreSQL weighted GIN FTS elevates exact matches cleanly and Hybrid Rerank promotes precision into
                    Rank #1 across multi-document and numeric queries.
                  </p>
                </Card>
              </>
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
        <DemoShell title="Intelligence & Retrieval Trace Explorer">
          <Skeleton className="h-96 w-full" />
        </DemoShell>
      }
    >
      <DemoIntelligenceInner />
    </Suspense>
  );
}
