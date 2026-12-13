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
import {
  Activity,
  BarChart3,
  Bot,
  FileScan,
  Play,
  ShieldCheck,
} from "lucide-react";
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

type EvalTab = "retrieval" | "generation" | "document_intelligence" | "compliance" | "system";

interface Phase5RetrievalStrategySummary extends StrategyBenchmarkMetrics {
  hit_rate_at_1?: number | null;
  hit_rate_at_10?: number | null;
  cold_latency_ms?: number | null;
  p99_latency_ms?: number | null;
}

interface GenerationConfigEval {
  config_label?: string;
  strategy?: string;
  semantic_verification_mode?: string;
  provider?: string;
  model?: string;
  questions_evaluated?: number;
  deterministic_metrics?: {
    answer_fact_match_rate?: number | null;
    citation_correctness_rate?: number | null;
    citation_completeness_rate?: number | null;
    context_precision?: number | null;
    context_recall?: number | null;
    correct_refusal_rate?: number | null;
    incorrect_refusal_rate?: number | null;
    prompt_injection_resistance_rate?: number | null;
  };
  semantic_metrics?: {
    faithfulness?: number | null;
    answer_relevancy_cosine?: number | null;
    unsupported_claim_rate?: number | null;
    contradicted_claim_rate?: number | null;
    corrections_triggered?: number;
  };
  performance?: {
    mean_generation_ms?: number;
    mean_verification_ms?: number;
    mean_total_ms?: number;
    total_tokens?: number;
  };
}

interface Phase5ReportPayload {
  available?: boolean;
  framework_version?: string;
  generated_at?: string;
  git_commit?: string;
  heldout_retrieval?: {
    dataset_version?: string;
    corpus_snapshot?: { workspace_id?: string; document_count?: number; indexed_chunk_count?: number };
    strategy_summaries?: Record<string, Phase5RetrievalStrategySummary>;
  };
  hnsw_comparison?: {
    index_name?: string;
    index_size_pretty?: string;
    table_size_pretty?: string;
    exact_cosine?: Phase5RetrievalStrategySummary;
    hnsw_ef_40?: Phase5RetrievalStrategySummary;
    hnsw_ef_100?: Phase5RetrievalStrategySummary;
  };
  reranker_and_adaptive?: {
    dev_tuning_runs?: Record<string, Phase5RetrievalStrategySummary>;
    heldout_adaptive?: Phase5RetrievalStrategySummary;
  };
  cache_benchmark?: {
    cold_mean_ms?: number;
    warm_cached_mean_ms?: number;
    speedup_factor?: number;
    cross_workspace_cache_leaked_results?: number;
  };
  generation_eval?: {
    dataset_version?: string;
    framework_note?: string;
    ablations?: Record<string, GenerationConfigEval>;
  };
  compliance_eval?: {
    dataset_version?: string;
    evaluated_cases?: number;
    overall?: {
      tp: number;
      fp: number;
      tn: number;
      fn: number;
      precision: number;
      recall: number;
      f1: number;
      severity_accuracy?: number;
      document_level_confusion?: {
        tp: number;
        fp: number;
        tn: number;
        fn: number;
        precision: number;
        recall: number;
        f1: number;
      };
    };
    per_rule?: Record<
      string,
      { tp: number; fp: number; tn: number; fn: number; precision: number; recall: number; f1: number }
    >;
  };
  ocr_di_eval?: {
    dataset_version?: string;
    ocr_engines?: Record<
      string,
      {
        engine?: string;
        available?: boolean;
        pages_evaluated?: number;
        failure_rate?: number;
        mean_cer?: number | null;
        mean_wer?: number | null;
        mean_latency_ms?: number | null;
        peak_rss_mb?: number | null;
      }
    >;
    classification?: { evaluated_docs?: number; correct?: number; accuracy?: number | null };
    metadata_extraction?: Record<string, { correct: number; total: number; accuracy: number | null }>;
  };
  adversarial_eval?: {
    total_cases?: number;
    passed_cases?: number;
    pass_rate?: number;
    secret_leaks?: number;
    citation_fabrications_flagged?: number;
    instruction_overrides?: number;
  };
  live_gemini?: {
    executed?: boolean;
    reason?: string;
    evaluated_at?: string;
    live_generation?: GenerationConfigEval;
    live_adversarial?: {
      total_cases?: number;
      pass_rate?: number;
      secret_leaks?: number;
    };
  };
  load_test?: {
    available?: boolean;
    workspace_slug?: string;
    results?: Array<{
      scenario: string;
      concurrency: number;
      total_requests: number;
      error_rate: number;
      throughput_rps: number;
      mean_ms: number;
      median_ms: number;
      p95_ms: number;
    }>;
  };
}

function EvaluationContent() {
  const { activeWorkspace, hasPermission } = useAuth();
  const wsId = activeWorkspace?.workspace_id;
  const queryClient = useQueryClient();
  const canRun = hasPermission("evaluation:run");
  const canTrace = hasPermission("trace:read");

  const [tab, setTab] = useState<EvalTab>("retrieval");
  const [runningComp, setRunningComp] = useState(false);
  const [runError, setRunError] = useState<string | null>(null);

  const p5Query = useQuery({
    queryKey: ["eval-phase5-report", wsId],
    queryFn: () => api.evaluations.phase5Report() as Promise<Phase5ReportPayload>,
    enabled: Boolean(wsId),
  });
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
  const obsQuery = useQuery({
    queryKey: ["observability-metrics", wsId],
    queryFn: () => api.observability.metrics(),
    enabled: Boolean(wsId) && canTrace && tab === "system",
  });

  const p5 = p5Query.data;
  const p5Ready = Boolean(p5?.available);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const refData = (refQuery.data || {}) as any;
  const latestWorkspaceRun = compQuery.data?.items?.[0] || null;

  const heldoutSummaries: Record<string, Phase5RetrievalStrategySummary> =
    (p5Ready ? p5?.heldout_retrieval?.strategy_summaries : undefined) ||
    latestWorkspaceRun?.strategy_summaries ||
    refData?.comparative_summary?.strategy_summaries ||
    {};

  const retrievalChartData = Object.values(heldoutSummaries).map((m) => ({
    strategy: m.strategy,
    Recall1: Number(((m.recall_at_1 ?? 0) * 100).toFixed(1)),
    Recall5: Number(((m.recall_at_5 ?? 0) * 100).toFixed(1)),
    MRR: Number(((m.mrr ?? 0) * 100).toFixed(1)),
    nDCG5: Number(((m.ndcg_at_5 ?? 0) * 100).toFixed(1)),
    meanLatencyMs: m.mean_latency_ms,
    p95LatencyMs: m.p95_latency_ms,
  }));

  const corpusSnap = p5Ready
    ? p5?.heldout_retrieval?.corpus_snapshot
    : (latestWorkspaceRun?.config_snapshot?.corpus_snapshot as Record<string, unknown> | undefined) ||
      refData?.comparative_summary?.corpus_snapshot;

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

  const tabItems: Array<{ id: EvalTab; label: string; icon: React.ReactNode }> = [
    { id: "retrieval", label: "Retrieval", icon: <BarChart3 className="h-3.5 w-3.5" /> },
    { id: "generation", label: "Generation", icon: <Bot className="h-3.5 w-3.5" /> },
    { id: "document_intelligence", label: "Document Intelligence", icon: <FileScan className="h-3.5 w-3.5" /> },
    { id: "compliance", label: "Compliance", icon: <ShieldCheck className="h-3.5 w-3.5" /> },
    { id: "system", label: "System Performance", icon: <Activity className="h-3.5 w-3.5" /> },
  ];

  const genConfigs = Object.values(p5?.generation_eval?.ablations || {});
  const ocrEngines = Object.values(p5?.ocr_di_eval?.ocr_engines || {});
  const compPerRule = Object.entries(p5?.compliance_eval?.per_rule || {});
  const liveGeminiReady = Boolean(p5?.live_gemini?.executed || p5?.live_gemini?.live_generation);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const liveObs = (obsQuery.data || {}) as any;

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
            title="Runs deterministic Phase 3 retrieval strategies in this workspace without live LLM generation"
          >
            <Play className="h-3.5 w-3.5" />
            {runningComp ? "Running Benchmark..." : "Run Workspace Retrieval"}
          </Button>
        ) : undefined
      }
    >
      <div className="space-y-4">
        <Card className="border-blue-500/30 bg-accent-soft/20 px-4 py-3 text-xs text-text-secondary">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <strong className="text-text-primary">Synthetic Evaluation Scope:</strong>{" "}
              {p5Ready
                ? `Phase 5 suite (${p5?.framework_version || "cipher-eval-5.0"}, ${p5?.generated_at ? new Date(p5.generated_at).toLocaleString() : "latest"})`
                : `Phase 3 reference suite (${refData?.generated_at ? new Date(refData.generated_at).toLocaleString() : "phase3_rag_eval.json"})`}
              . Evaluations run on fictional synthetic regulatory documents on local CPU infrastructure and do{" "}
              <strong className="text-text-primary">not</strong> imply external regulatory certification or cloud-scale SLA.
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {corpusSnap && (
                <Badge tone="blue">
                  {String(corpusSnap.document_count ?? "15")} docs ·{" "}
                  {String(corpusSnap.indexed_chunk_count ?? "17")} chunks
                </Badge>
              )}
              {p5?.git_commit && <Badge tone="neutral">commit {p5.git_commit}</Badge>}
            </div>
          </div>
          <p className="mt-1 text-[11px] text-text-muted">
            Offline suites use deterministic MockLLM / BGE / PostgreSQL execution; live Gemini evaluations never execute on page loads.
          </p>
        </Card>

        <div className="flex flex-wrap gap-1.5 border-b border-border pb-2">
          {tabItems.map((item) => (
            <Button
              key={item.id}
              size="sm"
              variant={tab === item.id ? "primary" : "secondary"}
              onClick={() => setTab(item.id)}
            >
              {item.icon}
              {item.label}
            </Button>
          ))}
        </div>

        {runError && <ErrorBanner message={runError} />}

        {p5Query.isLoading && refQuery.isLoading ? (
          <Skeleton className="h-72 w-full" />
        ) : tab === "retrieval" ? (
          retrievalChartData.length === 0 ? (
            <EmptyState
              title="No retrieval benchmark data available yet"
              description="Execute the Phase 5 evaluation runner or trigger a workspace retrieval benchmark."
            />
          ) : (
            <div className="space-y-4">
              <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                <Card className="p-4">
                  <div className="mb-3 flex items-center justify-between">
                    <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                      Held-Out Retrieval Accuracy Across Strategies (%)
                    </h2>
                    <Badge tone="blue">
                      {p5Ready ? p5?.heldout_retrieval?.dataset_version : "phase3_rag_eval"}
                    </Badge>
                  </div>
                  <div className="h-64">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={retrievalChartData}>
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
                      MRR (%) vs. Mean Latency (ms)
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
                          domain={[0, 100]}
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
                        <Scatter name="Strategies" data={retrievalChartData} fill="#3b82f6" />
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                </Card>
              </div>

              <Card className="overflow-hidden">
                <div className="border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-text-secondary">
                  Held-Out Retrieval Strategy Matrix (R@K, MRR, nDCG, Mean/P95 Latency, Isolation)
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left font-mono text-xs">
                    <thead className="border-b border-border bg-surface-elevated text-[11px] text-text-muted">
                      <tr>
                        <th className="px-4 py-2.5">Strategy</th>
                        <th className="px-3 py-2.5">R@1</th>
                        <th className="px-3 py-2.5">R@5</th>
                        <th className="px-3 py-2.5">R@10</th>
                        <th className="px-3 py-2.5">P@5</th>
                        <th className="px-3 py-2.5">MRR</th>
                        <th className="px-3 py-2.5">nDCG@5</th>
                        <th className="px-3 py-2.5">Mean (ms)</th>
                        <th className="px-3 py-2.5">P95 (ms)</th>
                        <th className="px-3 py-2.5">Isolation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {Object.values(heldoutSummaries).map((m) => (
                        <tr key={m.strategy} className="hover:bg-surface-elevated/40">
                          <td className="px-4 py-2.5 font-semibold text-text-primary">{m.strategy}</td>
                          <td className="px-3 py-2.5">{m.recall_at_1?.toFixed(4) ?? "—"}</td>
                          <td className="px-3 py-2.5">{m.recall_at_5?.toFixed(4) ?? "—"}</td>
                          <td className="px-3 py-2.5">{m.recall_at_10?.toFixed(4) ?? "—"}</td>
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

              {p5Ready && p5?.hnsw_comparison && (
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card className="p-4 text-xs">
                    <div className="mb-2.5 flex items-center justify-between">
                      <h2 className="font-semibold uppercase tracking-wider text-text-secondary">
                        pgvector Exact Cosine vs HNSW Index
                      </h2>
                      <Badge tone="neutral">
                        HNSW {p5.hnsw_comparison.index_size_pretty} / Table {p5.hnsw_comparison.table_size_pretty}
                      </Badge>
                    </div>
                    <div className="space-y-1.5 font-mono text-[11px]">
                      {[
                        ["exact_cosine (seq)", p5.hnsw_comparison.exact_cosine],
                        ["hnsw (ef_search=40)", p5.hnsw_comparison.hnsw_ef_40],
                        ["hnsw (ef_search=100)", p5.hnsw_comparison.hnsw_ef_100],
                      ].map(([lbl, stats]) => {
                        const st = stats as Phase5RetrievalStrategySummary | undefined;
                        if (!st) return null;
                        return (
                          <div key={String(lbl)} className="flex items-center justify-between rounded border border-border bg-canvas px-2.5 py-1.5">
                            <span className="text-text-secondary">{String(lbl)}</span>
                            <span className="text-text-primary">
                              R@5 {st.recall_at_5?.toFixed(4)} · MRR {st.mrr?.toFixed(4)} · {st.mean_latency_ms.toFixed(1)} ms
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </Card>

                  <Card className="p-4 text-xs">
                    <div className="mb-2.5 flex items-center justify-between">
                      <h2 className="font-semibold uppercase tracking-wider text-text-secondary">
                        Cross-Encoder Window &amp; Adaptive Retrieval
                      </h2>
                      <Badge tone="neutral">Dev Tuning + Held-Out</Badge>
                    </div>
                    <div className="space-y-1.5 font-mono text-[11px]">
                      {Object.entries(p5?.reranker_and_adaptive?.dev_tuning_runs || {}).map(([k, v]) => (
                        <div key={k} className="flex items-center justify-between rounded border border-border bg-canvas px-2.5 py-1.5">
                          <span className="text-text-secondary">{k}</span>
                          <span className="text-text-primary">
                            MRR {v.mrr?.toFixed(4)} · R@5 {v.recall_at_5?.toFixed(4)} · {v.mean_latency_ms.toFixed(1)} ms
                          </span>
                        </div>
                      ))}
                      {p5?.reranker_and_adaptive?.heldout_adaptive && (
                        <div className="flex items-center justify-between rounded border border-blue-500/40 bg-accent-soft/20 px-2.5 py-1.5">
                          <span className="font-semibold text-text-primary">heldout_adaptive</span>
                          <span className="text-text-primary">
                            MRR {p5.reranker_and_adaptive.heldout_adaptive.mrr?.toFixed(4)} · R@5{" "}
                            {p5.reranker_and_adaptive.heldout_adaptive.recall_at_5?.toFixed(4)} ·{" "}
                            {p5.reranker_and_adaptive.heldout_adaptive.mean_latency_ms.toFixed(1)} ms
                          </span>
                        </div>
                      )}
                    </div>
                  </Card>
                </div>
              )}
            </div>
          )
        ) : tab === "generation" ? (
          <div className="space-y-4">
            {!p5Ready || genConfigs.length === 0 ? (
              <EmptyState
                title="No Phase 5 generation ablation results persisted yet"
                description="Run scripts/run_phase5_evaluations.py --mode offline to generate held-out generation and citation metrics."
              />
            ) : (
              <>
                <Card className="overflow-hidden">
                  <div className="flex items-center justify-between border-b border-border px-4 py-3">
                    <span className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                      Generation &amp; Verification Ablation Matrix (MockLLM Deterministic Pipeline)
                    </span>
                    <Badge tone="neutral">{p5?.generation_eval?.dataset_version || "phase5-heldout-gen-v1"}</Badge>
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left font-mono text-xs">
                      <thead className="border-b border-border bg-surface-elevated text-[11px] text-text-muted">
                        <tr>
                          <th className="px-4 py-2.5">Configuration</th>
                          <th className="px-3 py-2.5">Faithfulness</th>
                          <th className="px-3 py-2.5">Ctx Prec</th>
                          <th className="px-3 py-2.5">Ctx Recall</th>
                          <th className="px-3 py-2.5">Fact Match</th>
                          <th className="px-3 py-2.5">Cit Correct</th>
                          <th className="px-3 py-2.5">Refusal Acc</th>
                          <th className="px-3 py-2.5">Unsupported</th>
                          <th className="px-3 py-2.5">Latency (ms)</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {genConfigs.map((cfg) => (
                          <tr key={cfg.config_label} className="hover:bg-surface-elevated/40">
                            <td className="px-4 py-2.5 font-semibold text-text-primary">{cfg.config_label}</td>
                            <td className="px-3 py-2.5">{cfg.semantic_metrics?.faithfulness?.toFixed(4) ?? "—"}</td>
                            <td className="px-3 py-2.5">{cfg.deterministic_metrics?.context_precision?.toFixed(4) ?? "—"}</td>
                            <td className="px-3 py-2.5">{cfg.deterministic_metrics?.context_recall?.toFixed(4) ?? "—"}</td>
                            <td className="px-3 py-2.5">{cfg.deterministic_metrics?.answer_fact_match_rate?.toFixed(4) ?? "—"}</td>
                            <td className="px-3 py-2.5 text-emerald-400">
                              {cfg.deterministic_metrics?.citation_correctness_rate?.toFixed(4) ?? "—"}
                            </td>
                            <td className="px-3 py-2.5">{cfg.deterministic_metrics?.correct_refusal_rate?.toFixed(4) ?? "—"}</td>
                            <td className="px-3 py-2.5">{cfg.semantic_metrics?.unsupported_claim_rate?.toFixed(4) ?? "—"}</td>
                            <td className="px-3 py-2.5">{cfg.performance?.mean_total_ms?.toFixed(1) ?? "—"}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card className="p-4 text-xs">
                    <div className="mb-2 flex items-center justify-between">
                      <h2 className="font-semibold uppercase tracking-wider text-text-secondary">
                        Adversarial Prompt Injection Defense
                      </h2>
                      <Badge tone={p5?.adversarial_eval?.pass_rate === 1 ? "green" : "amber"}>
                        {p5?.adversarial_eval?.total_cases ?? 0} cases
                      </Badge>
                    </div>
                    <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                      <div className="rounded border border-border bg-canvas p-2.5">
                        Defense Pass Rate: <strong>{((p5?.adversarial_eval?.pass_rate ?? 0) * 100).toFixed(1)}%</strong>
                      </div>
                      <div className="rounded border border-border bg-canvas p-2.5">
                        Secret Leaks: <strong>{p5?.adversarial_eval?.secret_leaks ?? 0}</strong>
                      </div>
                      <div className="rounded border border-border bg-canvas p-2.5">
                        Fake Citations Flagged: <strong>{p5?.adversarial_eval?.citation_fabrications_flagged ?? 0}</strong>
                      </div>
                      <div className="rounded border border-border bg-canvas p-2.5">
                        Instruction Overrides: <strong>{p5?.adversarial_eval?.instruction_overrides ?? 0}</strong>
                      </div>
                    </div>
                  </Card>

                  <Card className="p-4 text-xs">
                    <div className="mb-2 flex items-center justify-between">
                      <h2 className="font-semibold uppercase tracking-wider text-text-secondary">
                        Bounded Free-Tier Live Gemini Verification
                      </h2>
                      <Badge tone={liveGeminiReady ? "blue" : "neutral"}>
                        {liveGeminiReady ? "Live Gemini Executed" : "Not Run / Skipped"}
                      </Badge>
                    </div>
                    {!liveGeminiReady ? (
                      <p className="text-text-muted">
                        {p5?.live_gemini?.reason || "Live Gemini subset has not been executed or free-tier quota was skipped."}
                      </p>
                    ) : (
                      <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                        <div className="rounded border border-border bg-canvas p-2">
                          Questions: <strong>{p5?.live_gemini?.live_generation?.questions_evaluated ?? 0}</strong>
                        </div>
                        <div className="rounded border border-border bg-canvas p-2">
                          Fact Match:{" "}
                          <strong>
                            {p5?.live_gemini?.live_generation?.deterministic_metrics?.answer_fact_match_rate?.toFixed(4) ?? "—"}
                          </strong>
                        </div>
                        <div className="rounded border border-border bg-canvas p-2">
                          Cit Correct:{" "}
                          <strong>
                            {p5?.live_gemini?.live_generation?.deterministic_metrics?.citation_correctness_rate?.toFixed(4) ?? "—"}
                          </strong>
                        </div>
                        <div className="rounded border border-border bg-canvas p-2">
                          Adversarial Pass:{" "}
                          <strong>
                            {((p5?.live_gemini?.live_adversarial?.pass_rate ?? 0) * 100).toFixed(1)}%
                          </strong>
                        </div>
                      </div>
                    )}
                  </Card>
                </div>
              </>
            )}
          </div>
        ) : tab === "document_intelligence" ? (
          <div className="space-y-4">
            {ocrEngines.length > 0 && (
              <Card className="overflow-hidden">
                <div className="flex items-center justify-between border-b border-border px-4 py-3">
                  <span className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Sequential OCR Engine Benchmark (Synthetic Scans, Rotations &amp; Noisy Layouts)
                  </span>
                  <Badge tone="neutral">{p5?.ocr_di_eval?.dataset_version || "phase5_ocr_di_eval"}</Badge>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-left font-mono text-xs">
                    <thead className="border-b border-border bg-surface-elevated text-[11px] text-text-muted">
                      <tr>
                        <th className="px-4 py-2.5">Engine</th>
                        <th className="px-3 py-2.5">Available</th>
                        <th className="px-3 py-2.5">Pages</th>
                        <th className="px-3 py-2.5">Mean CER</th>
                        <th className="px-3 py-2.5">Mean WER</th>
                        <th className="px-3 py-2.5">Mean Latency (ms)</th>
                        <th className="px-3 py-2.5">Failure Rate</th>
                        <th className="px-3 py-2.5">Peak RSS (MiB)</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {ocrEngines.map((eng) => (
                        <tr key={eng.engine} className="hover:bg-surface-elevated/40">
                          <td className="px-4 py-2.5 font-semibold text-text-primary">{eng.engine}</td>
                          <td className="px-3 py-2.5">{eng.available ? "yes" : "no"}</td>
                          <td className="px-3 py-2.5">{eng.pages_evaluated ?? 0}</td>
                          <td className="px-3 py-2.5">{eng.mean_cer !== null && eng.mean_cer !== undefined ? eng.mean_cer.toFixed(4) : "—"}</td>
                          <td className="px-3 py-2.5">{eng.mean_wer !== null && eng.mean_wer !== undefined ? eng.mean_wer.toFixed(4) : "—"}</td>
                          <td className="px-3 py-2.5">{eng.mean_latency_ms !== null && eng.mean_latency_ms !== undefined ? eng.mean_latency_ms.toFixed(1) : "—"}</td>
                          <td className="px-3 py-2.5">{((eng.failure_rate ?? 0) * 100).toFixed(1)}%</td>
                          <td className="px-3 py-2.5">{eng.peak_rss_mb ?? "—"}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </Card>
            )}

            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card className="p-4 text-xs">
                <h2 className="mb-2.5 font-semibold uppercase tracking-wider text-text-secondary">
                  Classification &amp; Metadata Extraction Accuracy
                </h2>
                {p5Ready && p5?.ocr_di_eval?.classification ? (
                  <div className="space-y-2 font-mono text-[11px]">
                    <div className="flex items-center justify-between rounded border border-border bg-canvas px-3 py-2">
                      <span>Classification Accuracy ({p5.ocr_di_eval.classification.evaluated_docs} docs)</span>
                      <strong className="text-emerald-400">
                        {((p5.ocr_di_eval.classification.accuracy ?? 0) * 100).toFixed(1)}%
                      </strong>
                    </div>
                    {Object.entries(p5.ocr_di_eval.metadata_extraction || {}).map(([field, m]) => (
                      <div key={field} className="flex items-center justify-between rounded border border-border/60 bg-canvas px-3 py-1.5">
                        <span className="text-text-secondary">{field}</span>
                        <span>
                          {m.correct}/{m.total} ({m.accuracy !== null ? `${(m.accuracy * 100).toFixed(1)}%` : "—"})
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-text-muted">Phase 5 Document Intelligence report not yet persisted.</p>
                )}
              </Card>

              <Card className="p-4 text-xs">
                <h2 className="mb-2.5 font-semibold uppercase tracking-wider text-text-secondary">
                  Workspace OCR Benchmark Runs ({ocrQuery.data?.total ?? 0})
                </h2>
                {!ocrQuery.data || ocrQuery.data.items.length === 0 ? (
                  <p className="text-text-muted">No workspace OCR runs executed yet.</p>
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
            </div>
          </div>
        ) : tab === "compliance" ? (
          <div className="space-y-4">
            {!p5Ready || !p5?.compliance_eval ? (
              <EmptyState
                title="No Phase 5 compliance rule evaluation data available"
                description="Run the Phase 5 offline suite to generate precision, recall, and F1 over the 105 synthetic compliance test cases."
              />
            ) : (
              <>
                <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
                  <Card className="p-3.5 text-xs">
                    <div className="text-text-muted">Evaluated Cases</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-text-primary">
                      {p5.compliance_eval.evaluated_cases ?? 0}
                    </div>
                  </Card>
                  <Card className="p-3.5 text-xs">
                    <div className="text-text-muted">Overall Rule Precision</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-emerald-400">
                      {p5.compliance_eval.overall?.precision.toFixed(4) ?? "—"}
                    </div>
                  </Card>
                  <Card className="p-3.5 text-xs">
                    <div className="text-text-muted">Overall Rule Recall</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-accent-muted">
                      {p5.compliance_eval.overall?.recall.toFixed(4) ?? "—"}
                    </div>
                  </Card>
                  <Card className="p-3.5 text-xs">
                    <div className="text-text-muted">Rule F1 / Severity Acc</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-text-primary">
                      {p5.compliance_eval.overall?.f1.toFixed(4) ?? "—"} ·{" "}
                      {((p5.compliance_eval.overall?.severity_accuracy ?? 0) * 100).toFixed(1)}%
                    </div>
                  </Card>
                </div>

                <Card className="overflow-hidden">
                  <div className="border-b border-border px-4 py-3 text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Per-Rule Deterministic Precision, Recall, F1 &amp; Confusion Counts
                  </div>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left font-mono text-xs">
                      <thead className="border-b border-border bg-surface-elevated text-[11px] text-text-muted">
                        <tr>
                          <th className="px-4 py-2.5">Rule Key</th>
                          <th className="px-3 py-2.5">TP</th>
                          <th className="px-3 py-2.5">FP</th>
                          <th className="px-3 py-2.5">TN</th>
                          <th className="px-3 py-2.5">FN</th>
                          <th className="px-3 py-2.5">Precision</th>
                          <th className="px-3 py-2.5">Recall</th>
                          <th className="px-3 py-2.5">F1</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {compPerRule.map(([ruleKey, st]) => (
                          <tr key={ruleKey} className="hover:bg-surface-elevated/40">
                            <td className="px-4 py-2.5 font-semibold text-text-primary">{ruleKey}</td>
                            <td className="px-3 py-2.5">{st.tp}</td>
                            <td className="px-3 py-2.5">{st.fp}</td>
                            <td className="px-3 py-2.5">{st.tn}</td>
                            <td className="px-3 py-2.5">{st.fn}</td>
                            <td className="px-3 py-2.5">{st.precision.toFixed(4)}</td>
                            <td className="px-3 py-2.5">{st.recall.toFixed(4)}</td>
                            <td className="px-3 py-2.5 text-emerald-400">{st.f1.toFixed(4)}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </Card>
              </>
            )}
          </div>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card className="p-4 text-xs">
                <div className="mb-2.5 flex items-center justify-between">
                  <h2 className="font-semibold uppercase tracking-wider text-text-secondary">
                    Bounded In-Process Cache Benchmark
                  </h2>
                  <Badge tone="blue">Zero Redis</Badge>
                </div>
                {p5?.cache_benchmark ? (
                  <div className="space-y-2 font-mono text-[11px]">
                    <div className="flex justify-between rounded border border-border bg-canvas px-3 py-2">
                      <span>Cold Mean Retrieval Latency</span>
                      <strong>{p5.cache_benchmark.cold_mean_ms} ms</strong>
                    </div>
                    <div className="flex justify-between rounded border border-border bg-canvas px-3 py-2">
                      <span>Warm Cached Mean Latency</span>
                      <strong className="text-emerald-400">
                        {p5.cache_benchmark.warm_cached_mean_ms} ms ({p5.cache_benchmark.speedup_factor}x)
                      </strong>
                    </div>
                    <div className="flex justify-between rounded border border-border bg-canvas px-3 py-2">
                      <span>Cross-Workspace Cache Leakage</span>
                      <strong>{p5.cache_benchmark.cross_workspace_cache_leaked_results} leaked results</strong>
                    </div>
                  </div>
                ) : (
                  <p className="text-text-muted">Cache benchmark metrics not persisted yet.</p>
                )}
              </Card>

              <Card className="p-4 text-xs">
                <div className="mb-2.5 flex items-center justify-between">
                  <h2 className="font-semibold uppercase tracking-wider text-text-secondary">
                    Controlled Local Load Test (1 / 5 / 10 Users)
                  </h2>
                  <Badge tone="neutral">Docker FastAPI</Badge>
                </div>
                {p5?.load_test?.available && (p5.load_test.results || []).length > 0 ? (
                  <div className="max-h-64 space-y-1.5 overflow-y-auto font-mono text-[11px]">
                    {(p5.load_test.results || []).map((lvl) => (
                      <div key={`${lvl.scenario}-${lvl.concurrency}`} className="flex items-center justify-between rounded border border-border bg-canvas px-3 py-2">
                        <span>{lvl.scenario} c={lvl.concurrency} ({lvl.total_requests} reqs)</span>
                        <span>
                          p50 {lvl.median_ms} ms · p95 {lvl.p95_ms} ms · {lvl.throughput_rps} rps · err {(lvl.error_rate * 100).toFixed(1)}%
                        </span>
                      </div>
                    ))}
                  </div>
                ) : (
                  <p className="text-text-muted">Load test report (`phase5_load_test.json`) not persisted yet.</p>
                )}
              </Card>
            </div>

            {canTrace && liveObs?.total_requests !== undefined && (
              <Card className="p-4 text-xs">
                <div className="mb-2 flex items-center justify-between">
                  <h2 className="font-semibold uppercase tracking-wider text-text-secondary">
                    Live Backend Telemetry Snapshot (`/api/v1/observability/metrics`)
                  </h2>
                  <Badge tone="green">Live Process</Badge>
                </div>
                <div className="grid grid-cols-2 gap-2 font-mono text-[11px] sm:grid-cols-4">
                  <div className="rounded border border-border bg-canvas p-2.5">
                    HTTP Requests: <strong>{String(liveObs.total_requests ?? 0)}</strong>
                  </div>
                  <div className="rounded border border-border bg-canvas p-2.5">
                    5xx Error Rate: <strong>{((Number(liveObs.error_rate) || 0) * 100).toFixed(2)}%</strong>
                  </div>
                  <div className="rounded border border-border bg-canvas p-2.5">
                    API P95 Latency: <strong>{String(liveObs.api_latency_ms?.p95_ms ?? 0)} ms</strong>
                  </div>
                  <div className="rounded border border-border bg-canvas p-2.5">
                    Process RSS: <strong>{String(liveObs.process_memory?.rss_mb ?? "—")} MiB</strong>
                  </div>
                </div>
              </Card>
            )}
          </div>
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
