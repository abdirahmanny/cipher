"use client";

import React, { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Scatter,
  ScatterChart,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";
import { BarChart3, Play } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { AppShell } from "@/components/layout/AppShell";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";
import type { StrategyBenchmarkMetrics } from "@/types/api";

function EvaluationContent() {
  const { activeWorkspace, hasPermission } = useAuth();
  const wsId = activeWorkspace?.workspace_id;
  const queryClient = useQueryClient();
  const canRun = hasPermission("evaluation:run");

  const [runningComp, setRunningComp] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  const refQuery = useQuery({
    queryKey: ["eval-ref-report", wsId],
    queryFn: () => api.evaluations.referenceReport(),
    enabled: Boolean(wsId),
  });
  const compQuery = useQuery({
    queryKey: ["eval-comp-runs", wsId],
    queryFn: () => api.evaluations.listComparative(10),
    enabled: Boolean(wsId),
  });
  const ocrQuery = useQuery({
    queryKey: ["eval-ocr-runs", wsId],
    queryFn: () => api.evaluations.listOCR(10),
    enabled: Boolean(wsId),
  });

  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const refData = (refQuery.data || {}) as any;
  const latestWorkspaceRun = compQuery.data?.items?.[0] || null;
  const activeSummaries: Record<string, StrategyBenchmarkMetrics> =
    latestWorkspaceRun?.strategy_summaries ||
    refData?.comparative_summary?.strategy_summaries ||
    {};

  const chartData = Object.values(activeSummaries).map((m) => ({
    strategy: m.strategy,
    Recall1: Number(((m.recall_at_1 ?? 0) * 100).toFixed(1)),
    Recall5: Number(((m.recall_at_5 ?? 0) * 100).toFixed(1)),
    MRR: Number(((m.mrr ?? 0) * 100).toFixed(1)),
    nDCG5: Number(((m.ndcg_at_5 ?? 0) * 100).toFixed(1)),
    meanLatencyMs: m.mean_latency_ms,
    p95LatencyMs: m.p95_latency_ms,
  }));

  const corpusSnap =
    (latestWorkspaceRun?.config_snapshot?.corpus_snapshot as Record<string, unknown> | undefined) ||
    refData?.comparative_summary?.corpus_snapshot;

  const failureAnalysis =
    (latestWorkspaceRun?.summary_metrics?.failure_analysis as Record<string, unknown> | undefined) ||
    refData?.comparative_summary?.failure_analysis;

  const ablations = refData?.ablations as Record<string, StrategyBenchmarkMetrics> | undefined;
  const geminiLive = refData?.gemini_live_evaluation as
    | {
        executed?: boolean;
        model?: string;
        requests_used?: Record<string, number>;
        cases?: Array<{
          question_id: string;
          category: string;
          answer_status: string;
          structural_citation_validity: number;
          semantic_supported_count: number;
          citation_count: number;
          generation_latency_ms: number;
        }>;
      }
    | undefined;

  const handleRunFastComparative = async () => {
    setRunError(null);
    setRunningComp(true);
    try {
      await api.evaluations.runComparative({
        strategies: ["keyword", "vector", "metadata_filtered", "hybrid_rrf"],
        final_top_k: 5,
      });
      await queryClient.invalidateQueries({ queryKey: ["eval-comp-runs", wsId] });
    } catch (err) {
      setRunError(err instanceof ApiError ? err.message : "Failed to run comparative benchmark.");
    } finally {
      setRunningComp(false);
    }
  };

  return (
    <AppShell
      title="AI Evaluation Lab"
      breadcrumbs={[{ label: activeWorkspace?.workspace_name || "Workspace", href: "/" }, { label: "Evaluation" }]}
      actions={
        canRun ? (
          <Button
            size="sm"
            variant="secondary"
            disabled={runningComp}
            onClick={() => void handleRunFastComparative()}
            title="Runs deterministic retrieval strategies without live LLM generation"
          >
            <Play className="h-3.5 w-3.5" />
            {runningComp ? "Running Benchmark..." : "Run Retrieval Benchmark"}
          </Button>
        ) : undefined
      }
    >
      <div className="space-y-4">
        <Card className="border-blue-500/30 bg-accent-soft/20 px-4 py-3 text-xs text-text-secondary">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <strong className="text-text-primary">Synthetic Benchmark Scope:</strong>{" "}
              {latestWorkspaceRun
                ? `Showing workspace run (${latestWorkspaceRun.dataset_version}, ${new Date(latestWorkspaceRun.created_at).toLocaleString()})`
                : `Showing persisted Phase 3 reference evaluation (${refData?.generated_at ? new Date(refData.generated_at).toLocaleString() : "phase3_rag_eval.json"})`}
              . Results measure synthetic test documents only and do{" "}
              <strong className="text-text-primary">not</strong> represent production-scale corpus latency.
            </div>
            {corpusSnap && (
              <Badge tone="blue">
                {String(corpusSnap.document_count ?? "15")} docs ·{" "}
                {String(corpusSnap.indexed_chunk_count ?? "17")} chunks
              </Badge>
            )}
          </div>
          <p className="mt-1 text-[11px] text-text-muted">
            Live LLM evaluations are never triggered automatically by page loads; retrieval benchmarks run strictly on local PostgreSQL + BGE embeddings.
          </p>
        </Card>

        {runError && <ErrorBanner message={runError} />}

        {refQuery.isLoading ? (
          <Skeleton className="h-72 w-full" />
        ) : chartData.length === 0 ? (
          <EmptyState
            title="No comparative evaluation data available yet"
            description="Run the Phase 3 benchmark script or trigger a retrieval benchmark in this workspace."
          />
        ) : (
          <>
            {/* Charts Row */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card className="p-4">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Retrieval Accuracy Across Strategies (%)
                  </h2>
                  <BarChart3 className="h-4 w-4 text-text-muted" />
                </div>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={chartData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#222b3a" />
                      <XAxis dataKey="strategy" stroke="#94a3b8" fontSize={11} />
                      <YAxis domain={[0, 100]} stroke="#94a3b8" fontSize={11} />
                      <Tooltip
                        cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
                        contentStyle={{
                          backgroundColor: "#11161d",
                          borderColor: "#2e3a4e",
                          fontSize: "12px",
                          color: "#e6edf7",
                        }}
                      />
                      <Legend wrapperStyle={{ fontSize: "11px" }} />
                      <Bar dataKey="Recall1" name="Recall@1 %" fill="#60a5fa" isAnimationActive={false} />
                      <Bar dataKey="MRR" name="MRR %" fill="#3b82f6" isAnimationActive={false} />
                      <Bar dataKey="nDCG5" name="nDCG@5 %" fill="#10b981" isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card className="p-4">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Accuracy (MRR %) vs. Mean Latency (ms)
                  </h2>
                  <Badge tone="neutral">CPU Inference</Badge>
                </div>
                <div className="h-64">
                  <ResponsiveContainer width="100%" height="100%">
                    <ScatterChart>
                      <CartesianGrid strokeDasharray="3 3" stroke="#222b3a" />
                      <XAxis
                        type="number"
                        dataKey="meanLatencyMs"
                        name="Mean Latency"
                        unit=" ms"
                        stroke="#94a3b8"
                        fontSize={11}
                      />
                      <YAxis
                        type="number"
                        dataKey="MRR"
                        name="MRR"
                        unit="%"
                        domain={[70, 100]}
                        stroke="#94a3b8"
                        fontSize={11}
                      />
                      <ZAxis dataKey="strategy" name="Strategy" />
                      <Tooltip
                        cursor={{ strokeDasharray: "3 3" }}
                        contentStyle={{
                          backgroundColor: "#11161d",
                          borderColor: "#2e3a4e",
                          fontSize: "12px",
                          color: "#e6edf7",
                        }}
                      />
                      <Scatter name="Strategies" data={chartData} fill="#3b82f6" />
                    </ScatterChart>
                  </ResponsiveContainer>
                </div>
              </Card>
            </div>

            {/* Strategy Summary Metrics Table */}
            <Card className="overflow-hidden">
              <div className="border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-text-secondary">
                Strategy Benchmark Matrix
              </div>
              <div className="overflow-x-auto">
                <table className="w-full text-left font-mono text-xs">
                  <thead className="border-b border-border bg-surface-elevated text-[11px] text-text-muted">
                    <tr>
                      <th className="px-4 py-2.5">Strategy</th>
                      <th className="px-3 py-2.5">R@1</th>
                      <th className="px-3 py-2.5">R@5</th>
                      <th className="px-3 py-2.5">P@5</th>
                      <th className="px-3 py-2.5">MRR</th>
                      <th className="px-3 py-2.5">nDCG@5</th>
                      <th className="px-3 py-2.5">Mean (ms)</th>
                      <th className="px-3 py-2.5">P95 (ms)</th>
                      <th className="px-3 py-2.5">Isolation</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {Object.values(activeSummaries).map((m) => (
                      <tr key={m.strategy} className="hover:bg-surface-elevated/40">
                        <td className="px-4 py-2.5 font-semibold text-text-primary">
                          {m.strategy}
                        </td>
                        <td className="px-3 py-2.5">{m.recall_at_1?.toFixed(4) ?? "—"}</td>
                        <td className="px-3 py-2.5">{m.recall_at_5?.toFixed(4) ?? "—"}</td>
                        <td className="px-3 py-2.5">{m.precision_at_5?.toFixed(4) ?? "—"}</td>
                        <td className="px-3 py-2.5 text-accent-muted">{m.mrr?.toFixed(4) ?? "—"}</td>
                        <td className="px-3 py-2.5">{m.ndcg_at_5?.toFixed(4) ?? "—"}</td>
                        <td className="px-3 py-2.5">{m.mean_latency_ms.toFixed(1)}</td>
                        <td className="px-3 py-2.5">{m.p95_latency_ms.toFixed(1)}</td>
                        <td className="px-3 py-2.5 text-emerald-400">
                          {m.workspace_isolation_pass_rate !== null && m.workspace_isolation_pass_rate !== undefined
                            ? `${(m.workspace_isolation_pass_rate * 100).toFixed(0)}%`
                            : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </Card>

            {/* Ablations, Failure Analysis & Gemini Live Verification */}
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card className="p-4 text-xs">
                <h2 className="mb-2.5 font-semibold uppercase tracking-wider text-text-secondary">
                  Ablation &amp; Failure Analysis
                </h2>
                {failureAnalysis && (
                  <div className="mb-3 grid grid-cols-2 gap-2 font-mono text-[11px]">
                    <div className="rounded border border-border bg-canvas p-2">
                      Keyword &gt; Vector:{" "}
                      <strong>{String(failureAnalysis.keyword_outperforms_vector_count ?? 0)}</strong>
                    </div>
                    <div className="rounded border border-border bg-canvas p-2">
                      Vector &gt; Keyword:{" "}
                      <strong>{String(failureAnalysis.vector_outperforms_keyword_count ?? 0)}</strong>
                    </div>
                    <div className="rounded border border-border bg-canvas p-2">
                      Reranker Improves:{" "}
                      <strong className="text-emerald-400">
                        {String(failureAnalysis.reranker_improves_count ?? 0)}
                      </strong>
                    </div>
                    <div className="rounded border border-border bg-canvas p-2">
                      Reranker Regressions:{" "}
                      <strong>{String(failureAnalysis.reranker_worsens_count ?? 0)}</strong>
                    </div>
                  </div>
                )}
                {ablations && (
                  <div className="space-y-1.5 font-mono text-[11px]">
                    {Object.entries(ablations)
                      .filter(([k]) => k !== "context_dedup_comparison")
                      .map(([label, stats]) => (
                        <div
                          key={label}
                          className="flex items-center justify-between rounded border border-border bg-canvas px-2.5 py-1.5"
                        >
                          <span className="text-text-secondary">{label}</span>
                          <span className="text-text-primary">
                            MRR {stats.mrr?.toFixed(4)} · {stats.mean_latency_ms?.toFixed(1)} ms
                          </span>
                        </div>
                      ))}
                  </div>
                )}
              </Card>

              <Card className="p-4 text-xs">
                <div className="mb-2.5 flex items-center justify-between">
                  <h2 className="font-semibold uppercase tracking-wider text-text-secondary">
                    Bounded Gemini Live Verification Subset
                  </h2>
                  {geminiLive?.model && <Badge tone="blue">{geminiLive.model} (Free Tier)</Badge>}
                </div>
                {!geminiLive?.executed ? (
                  <p className="text-text-muted">No live Gemini evaluation records persisted.</p>
                ) : (
                  <div className="max-h-60 divide-y divide-border overflow-y-auto">
                    {(geminiLive.cases || []).map((c) => (
                      <div key={c.question_id} className="flex items-center justify-between py-1.5">
                        <div className="min-w-0 pr-2">
                          <div className="truncate font-mono text-[11px] text-text-primary">
                            {c.question_id}
                          </div>
                          <div className="text-[10px] text-text-muted">
                            {c.category} · {c.semantic_supported_count}/{c.citation_count} semantic supported
                          </div>
                        </div>
                        <Badge tone={statusTone(c.answer_status)}>{c.answer_status}</Badge>
                      </div>
                    ))}
                  </div>
                )}
              </Card>
            </div>

            {/* OCR Benchmark History */}
            <Card className="p-4 text-xs">
              <div className="mb-2 flex items-center justify-between">
                <h2 className="font-semibold uppercase tracking-wider text-text-secondary">
                  Workspace OCR Benchmark Runs ({ocrQuery.data?.total ?? 0})
                </h2>
              </div>
              {!ocrQuery.data || ocrQuery.data.items.length === 0 ? (
                <p className="text-text-muted">
                  No OCR benchmark runs recorded in this workspace yet.
                </p>
              ) : (
                <div className="divide-y divide-border">
                  {ocrQuery.data.items.map((r) => (
                    <div key={r.id} className="flex items-center justify-between py-2 font-mono text-[11px]">
                      <span>
                        {r.dataset_version} · {new Date(r.created_at).toLocaleString()}
                      </span>
                      <Badge tone={statusTone(r.status)}>{r.status}</Badge>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </>
        )}
      </div>
    </AppShell>
  );
}

export default function EvaluationPage() {
  return (
    <ProtectedRoute>
      <EvaluationContent />
    </ProtectedRoute>
  );
}
