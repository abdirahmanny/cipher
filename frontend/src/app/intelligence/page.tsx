"use client";

import React, { Suspense, useEffect, useState } from "react";
import { useSearchParams } from "next/navigation";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, History, PlusCircle, Send, SlidersHorizontal } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { AppShell } from "@/components/layout/AppShell";
import { CitationEvidencePanel } from "@/components/rag/CitationEvidencePanel";
import { RetrievalTracePanel } from "@/components/rag/RetrievalTracePanel";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Input,
  Select,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";
import type { RAGQueryResponse, RetrievalStrategy } from "@/types/api";

const STRATEGY_INFO: Record<
  RetrievalStrategy,
  { label: string; tradeOff: string }
> = {
  hybrid_rerank: {
    label: "Hybrid + Cross-Encoder Rerank (Accuracy Default)",
    tradeOff: "Highest ranking precision; adds CPU cross-encoder scoring latency over the candidate window.",
  },
  adaptive: {
    label: "Adaptive Hybrid (RRF + Conditional Rerank, Experimental)",
    tradeOff: "Fast Hybrid RRF when top rank margin is decisive; escalates ambiguous queries to BGE cross-encoder reranking.",
  },
  hybrid_rrf: {
    label: "Hybrid RRF (Fast Interactive Default)",
    tradeOff: "Balanced lexical + vector rank fusion (~68 ms); recommended for rapid interactive exploration.",
  },
  keyword: {
    label: "Keyword Only (PostgreSQL FTS)",
    tradeOff: "Fastest (~13 ms) for exact document IDs and codes; weaker on paraphrased queries.",
  },
  vector: {
    label: "Vector Only (Exact Cosine Baseline)",
    tradeOff: "Semantic similarity (~50 ms); preserves Phase 2 baseline behavior.",
  },
  metadata_filtered: {
    label: "Metadata-Filtered Hybrid",
    tradeOff: "Applies explicit metadata filters and deterministic query hints; can narrow recall if uncertain.",
  },
};

function IntelligenceInner() {
  const { activeWorkspace, hasPermission } = useAuth();
  const wsId = activeWorkspace?.workspace_id;
  const searchParams = useSearchParams();
  const queryClient = useQueryClient();
  const canViewTrace = hasPermission("trace:read");

  const [question, setQuestion] = useState("");
  const [strategy, setStrategy] = useState<RetrievalStrategy>("hybrid_rerank");
  const [rerankWindow, setRerankWindow] = useState(10);
  const [topK, setTopK] = useState(5);
  const [applyInferred, setApplyInferred] = useState(false);
  const [showFilters, setShowFilters] = useState(false);
  const [docType, setDocType] = useState("");
  const [docIdentifier, setDocIdentifier] = useState("");
  const [organization, setOrganization] = useState("");
  const [verificationMode, setVerificationMode] = useState<"hybrid" | "deterministic" | "disabled">("hybrid");

  const [selectedQuery, setSelectedQuery] = useState<RAGQueryResponse | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  const historyQuery = useQuery({
    queryKey: ["rag-history", wsId],
    queryFn: () => api.rag.listQueries(30, 0),
    enabled: Boolean(wsId),
  });

  const requestedQueryId = searchParams.get("queryId");
  useEffect(() => {
    setSelectedQuery(null);
    setSubmitError(null);
    setDocType("");
    setDocIdentifier("");
    setOrganization("");
  }, [wsId]);

  useEffect(() => {
    if (!requestedQueryId || !wsId) return;
    void api.rag
      .getQuery(requestedQueryId)
      .then((res) => setSelectedQuery(res))
      .catch(() => {});
  }, [requestedQueryId, wsId]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = question.trim();
    if (!cleaned) return;
    setSubmitError(null);
    setSubmitting(true);
    try {
      const resp = await api.rag.query({
        question: cleaned,
        strategy,
        top_k: topK,
        rerank_candidates: strategy === "hybrid_rerank" ? rerankWindow : undefined,
        apply_inferred_filters: applyInferred,
        semantic_verification_mode: verificationMode,
        doc_type: docType || undefined,
        doc_identifier: docIdentifier.trim() || undefined,
        organization: organization.trim() || undefined,
      });
      setSelectedQuery(resp);
      await queryClient.invalidateQueries({ queryKey: ["rag-history", wsId] });
      await queryClient.invalidateQueries({ queryKey: ["dashboard", wsId] });
    } catch (err) {
      setSubmitError(
        err instanceof ApiError ? err.message : "Failed to execute intelligence query."
      );
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <AppShell
      title="Intelligence Workspace"
      breadcrumbs={[{ label: activeWorkspace?.workspace_name || "Workspace", href: "/" }, { label: "Intelligence" }]}
      actions={
        <Button
          size="sm"
          variant="secondary"
          onClick={() => {
            setSelectedQuery(null);
            setQuestion("");
            setSubmitError(null);
          }}
        >
          <PlusCircle className="h-3.5 w-3.5" /> New Query
        </Button>
      }
    >
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
        {/* Left Sidebar: Query History */}
        <Card className="flex max-h-[760px] flex-col lg:col-span-3">
          <div className="flex items-center justify-between border-b border-border px-3.5 py-2.5 text-xs font-semibold text-text-secondary">
            <span className="flex items-center gap-1.5">
              <History className="h-3.5 w-3.5" /> Query History
            </span>
            <span className="font-mono text-[11px] text-text-muted">
              {historyQuery.data?.total ?? 0}
            </span>
          </div>
          <div className="flex-1 divide-y divide-border overflow-y-auto">
            {historyQuery.isLoading ? (
              <div className="space-y-2 p-3">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : !historyQuery.data || historyQuery.data.items.length === 0 ? (
              <p className="p-4 text-xs text-text-muted">No workspace queries recorded yet.</p>
            ) : (
              historyQuery.data.items.map((item) => (
                <button
                  key={item.query_id}
                  type="button"
                  onClick={() => {
                    setSelectedQuery(item);
                    setSubmitError(null);
                  }}
                  className={`block w-full px-3.5 py-2.5 text-left text-xs transition-colors hover:bg-surface-elevated ${
                    selectedQuery?.query_id === item.query_id ? "bg-accent-soft/30" : ""
                  }`}
                >
                  <div className="line-clamp-2 font-medium text-text-primary">
                    {item.question}
                  </div>
                  <div className="mt-1 flex items-center justify-between gap-1">
                    <span className="font-mono text-[10px] text-text-muted">
                      {item.strategy}
                    </span>
                    <Badge tone={statusTone(item.answer_status)}>{item.answer_status}</Badge>
                  </div>
                </button>
              ))
            )}
          </div>
        </Card>

        {/* Right Main Workbench */}
        <div className="space-y-4 lg:col-span-9">
          {/* Query Controls Form */}
          <Card className="p-4">
            <form onSubmit={handleSubmit} className="space-y-3">
              <div className="flex flex-col gap-2 sm:flex-row">
                <Input
                  value={question}
                  onChange={(e) => setQuestion(e.target.value)}
                  placeholder="Ask a question grounded strictly in workspace documents (e.g. 'Compare assay purity between COA-NVB-2026-014 and COA-NVB-2026-014-R2')..."
                  maxLength={1500}
                  className="flex-1"
                />
                <Button type="submit" disabled={submitting || !question.trim()}>
                  <Send className="h-3.5 w-3.5" />
                  {submitting ? "Synthesizing..." : "Run Query"}
                </Button>
              </div>

              <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
                <div className="flex flex-wrap items-center gap-2">
                  <label className="text-text-secondary">Strategy:</label>
                  <Select
                    aria-label="Retrieval strategy"
                    value={strategy}
                    onChange={(e) => setStrategy(e.target.value as RetrievalStrategy)}
                    className="h-8 text-xs"
                  >
                    {Object.entries(STRATEGY_INFO).map(([k, info]) => (
                      <option key={k} value={k}>
                        {info.label}
                      </option>
                    ))}
                  </Select>
                  {strategy === "hybrid_rerank" && (
                    <Select
                      aria-label="Rerank candidate window"
                      value={rerankWindow}
                      onChange={(e) => setRerankWindow(Number(e.target.value))}
                      className="h-8 text-xs"
                    >
                      <option value={10}>Rerank Window: 10 (Fast CPU)</option>
                      <option value={15}>Rerank Window: 15</option>
                    </Select>
                  )}
                  <Select
                    aria-label="Semantic verification mode"
                    value={verificationMode}
                    onChange={(e) =>
                      setVerificationMode(e.target.value as "hybrid" | "deterministic" | "disabled")
                    }
                    className="h-8 text-xs"
                  >
                    <option value="hybrid">Verify: Hybrid (Det + LLM)</option>
                    <option value="deterministic">Verify: Deterministic Only</option>
                    <option value="disabled">Verify: Disabled</option>
                  </Select>
                </div>

                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => setShowFilters((s) => !s)}
                >
                  <SlidersHorizontal className="h-3.5 w-3.5" />
                  Metadata Filters
                </Button>
              </div>

              <p className="text-[11px] text-text-muted">{STRATEGY_INFO[strategy].tradeOff}</p>

              {showFilters && (
                <div className="grid grid-cols-1 gap-2.5 rounded border border-border bg-canvas p-3 sm:grid-cols-4">
                  <Select
                    aria-label="Filter document type"
                    value={docType}
                    onChange={(e) => setDocType(e.target.value)}
                    className="h-8 text-xs"
                  >
                    <option value="">All Document Types</option>
                    <option value="certificate_of_analysis">Certificate of Analysis</option>
                    <option value="supplier_data_form">Supplier Data Form</option>
                    <option value="vendor_certificate">Vendor Certificate</option>
                    <option value="compliance_form">Compliance Form</option>
                    <option value="manufacturing_record">Manufacturing Record</option>
                  </Select>
                  <Input
                    value={docIdentifier}
                    onChange={(e) => setDocIdentifier(e.target.value)}
                    placeholder="Doc ID (e.g. COA-NVB-2026-014)"
                    className="h-8 text-xs"
                  />
                  <Input
                    value={organization}
                    onChange={(e) => setOrganization(e.target.value)}
                    placeholder="Organization"
                    className="h-8 text-xs"
                  />
                  <div className="flex items-center justify-between gap-2 text-xs">
                    <label className="flex items-center gap-1.5 text-text-secondary">
                      <input
                        type="checkbox"
                        checked={applyInferred}
                        onChange={(e) => setApplyInferred(e.target.checked)}
                      />
                      Inferred filters
                    </label>
                    <Select
                      aria-label="Top K"
                      value={topK}
                      onChange={(e) => setTopK(Number(e.target.value))}
                      className="h-8 w-20 text-xs"
                    >
                      <option value={3}>Top 3</option>
                      <option value={5}>Top 5</option>
                      <option value={10}>Top 10</option>
                    </Select>
                  </div>
                </div>
              )}
            </form>
          </Card>

          {submitError && <ErrorBanner message={submitError} />}

          {!selectedQuery && !submitting && (
            <EmptyState
              title="Evidence-Grounded Regulatory Intelligence"
              description="Submit a natural-language question or select a previous query on the left. Retrieved excerpts are sandboxed in untrusted delimiters and verified against workspace chunk IDs."
            />
          )}

          {submitting && (
            <Card className="space-y-3 p-6">
              <Skeleton className="h-5 w-48" />
              <Skeleton className="h-4 w-full" />
              <Skeleton className="h-4 w-5/6" />
              <Skeleton className="h-24 w-full" />
            </Card>
          )}

          {selectedQuery && !submitting && (
            <div className="space-y-4">
              <Card className="p-5">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone={statusTone(selectedQuery.answer_status)}>
                      {selectedQuery.answer_status.replace("_", " ").toUpperCase()}
                    </Badge>
                    <Badge tone="blue">{selectedQuery.strategy}</Badge>
                    {selectedQuery.llm_model && (
                      <Badge tone="neutral">LLM: {selectedQuery.llm_model}</Badge>
                    )}
                  </div>
                  <div className="font-mono text-[11px] text-text-muted">
                    Retrieval {selectedQuery.retrieval_latency_ms.toFixed(1)} ms · Gen{" "}
                    {selectedQuery.generation_latency_ms.toFixed(1)} ms · Verify{" "}
                    {selectedQuery.verification_latency_ms.toFixed(1)} ms
                  </div>
                </div>

                {selectedQuery.answer_status === "insufficient_evidence" && (
                  <div className="mb-3 flex items-center gap-2 rounded border border-amber-700/60 bg-amber-950/35 px-3 py-2 text-xs text-amber-200">
                    <AlertTriangle className="h-4 w-4 shrink-0" />
                    <span>
                      Insufficient Evidence: The retrieved workspace excerpts did not contain verifiable support to answer this question completely.
                    </span>
                  </div>
                )}

                <div className="whitespace-pre-wrap text-sm leading-relaxed text-text-primary">
                  {selectedQuery.answer}
                </div>

                {selectedQuery.warnings.length > 0 && (
                  <div className="mt-3 rounded border border-amber-700/40 bg-amber-950/20 px-3 py-2 text-[11px] text-amber-200">
                    {selectedQuery.warnings.join(" · ")}
                  </div>
                )}

                <p className="mt-3 border-t border-border pt-2.5 text-[11px] text-text-muted">
                  {selectedQuery.disclaimer} Valid citations confirm source chunk provenance and bounded checks—never treat AI output as legally authoritative.
                </p>
              </Card>

              <CitationEvidencePanel
                citations={selectedQuery.citations}
                originalAnswer={selectedQuery.original_answer}
                verificationSummary={selectedQuery.verification_summary}
              />

              {canViewTrace && selectedQuery.trace && (
                <RetrievalTracePanel trace={selectedQuery.trace} />
              )}
            </div>
          )}
        </div>
      </div>
    </AppShell>
  );
}

export default function IntelligencePage() {
  return (
    <ProtectedRoute>
      <Suspense fallback={<div className="min-h-screen bg-canvas p-6" />}>
        <IntelligenceInner />
      </Suspense>
    </ProtectedRoute>
  );
}
