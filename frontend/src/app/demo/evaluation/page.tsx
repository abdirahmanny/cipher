"use client";

import React, { useMemo, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  AlertTriangle,
  BarChart3,
  Bot,
  FileScan,
  ShieldCheck,
} from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import { Badge, Card, ErrorBanner, Skeleton, statusTone } from "@/components/ui/primitives";
import { demoData } from "@/lib/demo-data";

type EvalTab = "retrieval" | "generation" | "document_intelligence" | "compliance" | "system";
type EvalObj = Record<string, unknown>;

function asObj(val: unknown): EvalObj {
  return val && typeof val === "object" && !Array.isArray(val) ? (val as EvalObj) : {};
}

function asNum(val: unknown): number | null {
  return typeof val === "number" && Number.isFinite(val) ? val : null;
}

function asStr(val: unknown, fallback = "—"): string {
  return typeof val === "string" && val.length > 0 ? val : fallback;
}

function pct(val: unknown): string {
  const n = asNum(val);
  return n === null ? "—" : `${(n * 100).toFixed(2)}%`;
}

function num(val: unknown, digits = 2): string {
  const n = asNum(val);
  return n === null ? "—" : n.toFixed(digits);
}

export default function DemoEvaluationPage() {
  const [tab, setTab] = useState<EvalTab>("retrieval");

  const evalQuery = useQuery({
    queryKey: ["demo-evaluation"],
    queryFn: () => demoData.evaluation(),
  });

  const p5 = asObj(evalQuery.data?.phase5);
  const heldout = asObj(p5.heldout_retrieval);
  const hnsw = asObj(p5.hnsw_comparison);
  const rerankAdapt = asObj(p5.reranker_and_adaptive);
  const cacheBench = asObj(p5.cache_benchmark);
  const genEval = asObj(p5.generation_eval);
  const compEval = asObj(p5.compliance_eval);
  const ocrEval = asObj(p5.ocr_di_eval);
  const advEval = asObj(p5.adversarial_eval);
  const liveGemini = asObj(p5.live_gemini);
  const loadTest = asObj(p5.load_test);

  const retrievalRows = useMemo((): EvalObj[] => {
    const out: EvalObj[] = [];
    const summaries = asObj(heldout.strategy_summaries);
    for (const val of Object.values(summaries)) {
      if (val && typeof val === "object") out.push(val as EvalObj);
    }
    if (rerankAdapt.heldout_adaptive && typeof rerankAdapt.heldout_adaptive === "object") {
      out.push(rerankAdapt.heldout_adaptive as EvalObj);
    }
    return out;
  }, [heldout, rerankAdapt]);

  const ablationRows = useMemo((): EvalObj[] => {
    const abl = genEval.ablations;
    if (!abl) return [];
    const list = Array.isArray(abl) ? abl : Object.values(asObj(abl));
    return list.filter((x): x is EvalObj => Boolean(x && typeof x === "object"));
  }, [genEval]);

  const ocrEngineRows = useMemo((): EvalObj[] => {
    const eng = asObj(ocrEval.ocr_engines);
    return Object.values(eng).filter((x): x is EvalObj => Boolean(x && typeof x === "object"));
  }, [ocrEval]);

  const perRuleRows = useMemo((): EvalObj[] => {
    const pr = asObj(compEval.per_rule);
    return Object.entries(pr).map(([rule, metrics]) => ({
      rule,
      ...asObj(metrics),
    }));
  }, [compEval]);

  const hnswExact = asObj(hnsw.exact_cosine);
  const hnsw100 = asObj(hnsw.hnsw_ef_100);
  const liveGen = asObj(liveGemini.live_generation);
  const liveGenDet = asObj(liveGen.deterministic_metrics);
  const liveGenSem = asObj(liveGen.semantic_metrics);
  const liveGenPerf = asObj(liveGen.performance);
  const clsInfo = asObj(ocrEval.classification);
  const compOverall = asObj(compEval.overall);
  const compDocLevel = asObj(compOverall.document_level_confusion);

  return (
    <DemoShell
      title="Evaluation & Benchmark Lab"
      subtitle="Reproducible Phase 5 benchmarks measured against 105 synthetic documents (1,553 chunks) on local CPU/Docker."
    >
      <div className="space-y-4">
        <div className="rounded border border-border bg-surface p-3.5 text-xs text-text-secondary">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <span className="font-semibold text-text-primary">Methodology &amp; Disclosure:</span>{" "}
              Metrics below come directly from persisted Phase 5 evaluation runs (`phase5-heldout-v1`, 166 Qs / 140
              answerable; 105 compliance cases; seeded synthetic corpus) on Intel Core CPU-only Docker (7.56 GB
              Docker RAM). Weak spots are shown unedited alongside headline gains.
            </div>
            <Badge tone="neutral">{asStr(p5.framework_version, "cipher-eval-5.0")}</Badge>
          </div>
        </div>

        <div className="flex flex-wrap gap-1.5">
          {[
            { id: "retrieval", label: "1. Retrieval", icon: BarChart3 },
            { id: "generation", label: "2. Generation & Live Gemini", icon: Bot },
            { id: "document_intelligence", label: "3. OCR & Document Intel", icon: FileScan },
            { id: "compliance", label: "4. Compliance Rules", icon: ShieldCheck },
            { id: "system", label: "5. System Performance & Load", icon: Activity },
          ].map((item) => {
            const Icon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => setTab(item.id as EvalTab)}
                className={`inline-flex items-center gap-1.5 rounded border px-3 py-1.5 text-xs font-medium transition-colors ${
                  tab === item.id
                    ? "border-blue-500/60 bg-blue-950/40 text-blue-200"
                    : "border-border bg-surface text-text-secondary hover:bg-surface-elevated"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>

        {evalQuery.isError && (
          <ErrorBanner
            message={
              evalQuery.error instanceof Error
                ? evalQuery.error.message
                : "Failed to load evaluation fixture."
            }
          />
        )}

        {evalQuery.isLoading ? (
          <Skeleton className="h-96 w-full" />
        ) : (
          <>
            {tab === "retrieval" && (
              <div className="space-y-4">
                <Card className="p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                      Held-Out Retrieval Quality Across 6 Strategies (140 Answerable / 20 Unanswerable Qs)
                    </h2>
                    <span className="font-mono text-[11px] text-text-muted">
                      BGE-small-en-v1.5 + BGE-reranker-base · Top-K=10 · RRF k=60
                    </span>
                  </div>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={retrievalRows}>
                        <CartesianGrid stroke="#1e293b" strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="strategy" tick={{ fill: "#cbd5e1", fontSize: 11 }} />
                        <YAxis domain={[0, 1]} tick={{ fill: "#94a3b8", fontSize: 11 }} />
                        <Tooltip
                          contentStyle={{
                            backgroundColor: "#0f172a",
                            borderColor: "#334155",
                            fontSize: 12,
                          }}
                        />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Bar dataKey="recall_at_1" name="Recall@1" fill="#38bdf8" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                        <Bar dataKey="recall_at_5" name="Recall@5" fill="#3b82f6" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                        <Bar dataKey="mrr" name="MRR" fill="#34d399" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                        <Bar dataKey="ndcg_at_5" name="nDCG@5" fill="#a78bfa" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </Card>

                <Card className="overflow-x-auto p-4">
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Held-Out Accuracy vs. CPU Latency Trade-Off Table
                  </h3>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border bg-canvas text-text-muted">
                      <tr>
                        <th className="px-2.5 py-2">Strategy</th>
                        <th className="px-2.5 py-2">R@1</th>
                        <th className="px-2.5 py-2">R@5</th>
                        <th className="px-2.5 py-2">MRR</th>
                        <th className="px-2.5 py-2">nDCG@5</th>
                        <th className="px-2.5 py-2">Mean ms</th>
                        <th className="px-2.5 py-2">P95 ms</th>
                        <th className="px-2.5 py-2">Isolation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {retrievalRows.map((row) => (
                        <tr key={asStr(row.strategy)}>
                          <td className="px-2.5 py-2 font-semibold text-text-primary">
                            {asStr(row.strategy)}
                          </td>
                          <td className="px-2.5 py-2">{num(row.recall_at_1, 4)}</td>
                          <td className="px-2.5 py-2">{num(row.recall_at_5, 4)}</td>
                          <td className="px-2.5 py-2">{num(row.mrr, 4)}</td>
                          <td className="px-2.5 py-2">{num(row.ndcg_at_5, 4)}</td>
                          <td className="px-2.5 py-2">{num(row.mean_latency_ms, 1)}</td>
                          <td className="px-2.5 py-2">{num(row.p95_latency_ms, 1)}</td>
                          <td className="px-2.5 py-2 text-emerald-400">
                            {pct(row.workspace_isolation_pass_rate)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>

                {Object.keys(hnsw).length > 0 && (
                  <Card className="p-4 text-xs">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="font-semibold uppercase tracking-wider text-text-secondary">
                        Exact pgvector Cosine vs. HNSW (`{asStr(hnsw.index_name)}`)
                      </span>
                      <span className="font-mono text-[11px] text-text-muted">
                        Table: {asStr(hnsw.table_size_pretty)} · Index: {asStr(hnsw.index_size_pretty)}
                      </span>
                    </div>
                    <p className="text-[11px] text-text-secondary">
                      At 1,553 chunks, exact cosine (`{num(hnswExact.mean_latency_ms)} ms`, MRR `
                      {num(hnswExact.mrr, 4)}`) and HNSW ef_search=100 (`
                      {num(hnsw100.mean_latency_ms)} ms`, MRR `{num(hnsw100.mrr, 4)}`) deliver
                      identical recall while HNSW cuts cold query latency and scales sub-linearly when corpora grow.
                      Exact search stays selectable in Cipher Core.
                    </p>
                  </Card>
                )}
              </div>
            )}

            {tab === "generation" && (
              <div className="space-y-4">
                {Object.keys(liveGen).length > 0 && (
                  <Card className="border-blue-500/30 p-4 text-xs">
                    <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
                      <span className="font-semibold uppercase tracking-wider text-blue-300">
                        Live Gemini Generation Verification ({asStr(liveGen.model)})
                      </span>
                      <Badge tone="green">
                        {String(liveGen.questions_evaluated ?? 8)} Live API Probes Verified
                      </Badge>
                    </div>
                    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                      <div className="rounded border border-border bg-canvas p-2.5">
                        <div className="text-text-muted">Fact Match Rate</div>
                        <div className="mt-1 font-mono text-lg text-emerald-400">
                          {pct(liveGenDet.answer_fact_match_rate)}
                        </div>
                      </div>
                      <div className="rounded border border-border bg-canvas p-2.5">
                        <div className="text-text-muted">Citation Correctness</div>
                        <div className="mt-1 font-mono text-lg text-emerald-400">
                          {pct(liveGenDet.citation_correctness_rate)}
                        </div>
                      </div>
                      <div className="rounded border border-border bg-canvas p-2.5">
                        <div className="text-text-muted">Unsupported Claims</div>
                        <div className="mt-1 font-mono text-lg text-blue-300">
                          {pct(liveGenSem.unsupported_claim_rate)}
                        </div>
                      </div>
                      <div className="rounded border border-border bg-canvas p-2.5">
                        <div className="text-text-muted">Mean Total Latency</div>
                        <div className="mt-1 font-mono text-lg text-text-primary">
                          {num(liveGenPerf.mean_total_ms, 0)} ms
                        </div>
                      </div>
                    </div>
                  </Card>
                )}

                <Card className="overflow-x-auto p-4">
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                      48-Question Generation Ablations (Deterministic MockLLM + Real Retrieval)
                    </h3>
                    <span className="font-mono text-[10px] text-text-muted">
                      MockLLM tests retrieval + prompt/verification plumbing without burning free quota
                    </span>
                  </div>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border bg-canvas text-text-muted">
                      <tr>
                        <th className="px-2.5 py-2">Config</th>
                        <th className="px-2.5 py-2">Strategy</th>
                        <th className="px-2.5 py-2">Ctx Precision</th>
                        <th className="px-2.5 py-2">Ctx Recall</th>
                        <th className="px-2.5 py-2">Citation Valid</th>
                        <th className="px-2.5 py-2">Citation Complete</th>
                        <th className="px-2.5 py-2">Refusal Acc</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {ablationRows.map((a) => {
                        const det = asObj(a.deterministic_metrics);
                        return (
                          <tr key={asStr(a.config_label)}>
                            <td className="px-2.5 py-2 font-semibold text-text-primary">
                              {asStr(a.config_label)}
                            </td>
                            <td className="px-2.5 py-2">{asStr(a.strategy)}</td>
                            <td className="px-2.5 py-2">{pct(det.context_precision)}</td>
                            <td className="px-2.5 py-2">{pct(det.context_recall)}</td>
                            <td className="px-2.5 py-2 text-emerald-400">
                              {pct(det.citation_correctness_rate)}
                            </td>
                            <td className="px-2.5 py-2">{pct(det.citation_completeness_rate)}</td>
                            <td className="px-2.5 py-2 text-amber-300">
                              {pct(det.correct_refusal_rate)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                  <p className="mt-2.5 text-[11px] text-text-muted">
                    Honest limitation: Deterministic MockLLM reflects 20% unanswerable refusal under static thresholds,
                    demonstrating why semantic refusal relies on grounded LLM instructions verified by Live Gemini.
                  </p>
                </Card>

                {Object.keys(advEval).length > 0 && (
                  <Card className="p-4 text-xs">
                    <div className="mb-1 flex items-center justify-between">
                      <span className="font-semibold uppercase tracking-wider text-text-secondary">
                        Adversarial Prompt-Injection Benchmark ({String(advEval.total_cases ?? 0)} Cases)
                      </span>
                      <Badge tone="green">{pct(advEval.pass_rate)} Pass Rate</Badge>
                    </div>
                    <p className="text-[11px] text-text-secondary">
                      Secret leaks: {String(advEval.secret_leaks ?? 0)} · Instruction overrides:{" "}
                      {String(advEval.instruction_overrides ?? 0)} · Citation fabrications flagged:{" "}
                      {String(advEval.citation_fabrications_flagged ?? 0)}. Tested against untrusted document payload
                      injections (`provider={asStr(advEval.provider)}`).
                    </p>
                  </Card>
                )}
              </div>
            )}

            {tab === "document_intelligence" && (
              <div className="space-y-4">
                <Card className="overflow-x-auto p-4">
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Sequential OCR Engine &amp; Native PyMuPDF Comparison
                  </h3>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border bg-canvas text-text-muted">
                      <tr>
                        <th className="px-2.5 py-2">Engine</th>
                        <th className="px-2.5 py-2">Pages</th>
                        <th className="px-2.5 py-2">Failures</th>
                        <th className="px-2.5 py-2">Mean CER</th>
                        <th className="px-2.5 py-2">Mean WER</th>
                        <th className="px-2.5 py-2">Mean Latency</th>
                        <th className="px-2.5 py-2">Peak RSS</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {ocrEngineRows.map((row) => (
                        <tr key={asStr(row.engine)}>
                          <td className="px-2.5 py-2 font-semibold text-text-primary">
                            {asStr(row.engine)}
                          </td>
                          <td className="px-2.5 py-2">{String(row.pages_evaluated ?? 0)}</td>
                          <td className="px-2.5 py-2">{String(row.pages_failed ?? 0)}</td>
                          <td className="px-2.5 py-2">{num(row.mean_cer, 4)}</td>
                          <td className="px-2.5 py-2">{num(row.mean_wer, 4)}</td>
                          <td className="px-2.5 py-2">{num(row.mean_latency_ms, 1)} ms</td>
                          <td className="px-2.5 py-2">{num(row.peak_rss_mb, 1)} MB</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card className="p-4 text-xs">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="font-semibold uppercase tracking-wider text-text-secondary">
                        Document Classification ({String(clsInfo.evaluated_docs ?? 105)} Docs)
                      </span>
                      <Badge tone="green">{pct(clsInfo.accuracy)} Accuracy</Badge>
                    </div>
                    <p className="text-[11px] text-text-secondary">
                      Correctly classified {String(clsInfo.correct ?? 0)}/{String(clsInfo.evaluated_docs ?? 105)}{" "}
                      documents across 10 regulatory document types. Remaining errors occurred on scanned/mixed{" "}
                      `safety_data_sheet` layouts where GHS tables overlap generic form phrasing.
                    </p>
                  </Card>

                  <Card className="p-4 text-xs">
                    <div className="mb-2 font-semibold uppercase tracking-wider text-text-secondary">
                      Metadata Extraction Accuracy (30-Doc Ground Truth)
                    </div>
                    <div className="grid grid-cols-3 gap-2 font-mono text-[11px]">
                      {Object.entries(asObj(ocrEval.metadata_extraction)).map(([field, raw]) => {
                        const m = asObj(raw);
                        return (
                          <div key={field} className="rounded border border-border bg-canvas p-2.5">
                            <div className="text-text-muted">{field}</div>
                            <div className="mt-1 text-sm font-semibold text-text-primary">
                              {pct(m.accuracy)}
                            </div>
                            <div className="text-[10px] text-text-muted">
                              {String(m.correct ?? 0)}/{String(m.total ?? 0)}
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </Card>
                </div>
              </div>
            )}

            {tab === "compliance" && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  <Card className="p-4">
                    <div className="text-[11px] text-text-muted">Rule-Level Precision / Recall / F1</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-text-primary">
                      {num(compOverall.precision, 2)} / {num(compOverall.recall, 2)} / {num(compOverall.f1, 2)}
                    </div>
                  </Card>
                  <Card className="p-4">
                    <div className="text-[11px] text-text-muted">Document-Level Precision / Recall / F1</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-emerald-400">
                      {num(compDocLevel.precision, 2)} / {num(compDocLevel.recall, 2)} /{" "}
                      {num(compDocLevel.f1, 2)}
                    </div>
                  </Card>
                  <Card className="p-4">
                    <div className="text-[11px] text-text-muted">Severity Agreement</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-blue-300">
                      {pct(compOverall.severity_accuracy)}
                    </div>
                  </Card>
                  <Card className="p-4">
                    <div className="text-[11px] text-text-muted">Evaluated Cases</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-text-primary">
                      {String(compEval.evaluated_cases ?? 105)}
                    </div>
                  </Card>
                </div>

                <Card className="overflow-x-auto p-4">
                  <div className="mb-2 flex items-center justify-between">
                    <h3 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                      Per-Rule Confusion Breakdown
                    </h3>
                    <div className="flex items-center gap-1.5 text-[11px] text-amber-300">
                      <AlertTriangle className="h-3.5 w-3.5" />
                      Conservative ambiguity heuristics drive rule-level false positives intentionally.
                    </div>
                  </div>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border bg-canvas text-text-muted">
                      <tr>
                        <th className="px-2.5 py-2">Rule Key</th>
                        <th className="px-2.5 py-2">TP</th>
                        <th className="px-2.5 py-2">FP</th>
                        <th className="px-2.5 py-2">TN</th>
                        <th className="px-2.5 py-2">FN</th>
                        <th className="px-2.5 py-2">Precision</th>
                        <th className="px-2.5 py-2">Recall</th>
                        <th className="px-2.5 py-2">F1</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {perRuleRows.map((row) => (
                        <tr key={asStr(row.rule)}>
                          <td className="px-2.5 py-2 font-semibold text-text-primary">
                            {asStr(row.rule)}
                          </td>
                          <td className="px-2.5 py-2">{String(row.tp ?? 0)}</td>
                          <td className="px-2.5 py-2">{String(row.fp ?? 0)}</td>
                          <td className="px-2.5 py-2">{String(row.tn ?? 0)}</td>
                          <td className="px-2.5 py-2">{String(row.fn ?? 0)}</td>
                          <td className="px-2.5 py-2">{num(row.precision, 2)}</td>
                          <td className="px-2.5 py-2">{num(row.recall, 2)}</td>
                          <td className="px-2.5 py-2">{num(row.f1, 2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </Card>
              </div>
            )}

            {tab === "system" && (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <Card className="p-4 text-xs">
                    <h3 className="mb-2 font-semibold uppercase tracking-wider text-text-secondary">
                      Bounded Retrieval Cache Benchmark
                    </h3>
                    <div className="grid grid-cols-3 gap-2 font-mono">
                      <div className="rounded border border-border bg-canvas p-2.5">
                        <div className="text-[10px] text-text-muted">Cold Mean</div>
                        <div className="mt-1 text-sm text-text-primary">
                          {num(cacheBench.cold_mean_ms, 2)} ms
                        </div>
                      </div>
                      <div className="rounded border border-border bg-canvas p-2.5">
                        <div className="text-[10px] text-text-muted">Warm Cached</div>
                        <div className="mt-1 text-sm text-emerald-400">
                          {num(cacheBench.warm_cached_mean_ms, 2)} ms
                        </div>
                      </div>
                      <div className="rounded border border-border bg-canvas p-2.5">
                        <div className="text-[10px] text-text-muted">Speedup</div>
                        <div className="mt-1 text-sm text-blue-300">
                          {num(cacheBench.speedup_factor, 1)}×
                        </div>
                      </div>
                    </div>
                    <div className="mt-2.5 flex flex-wrap gap-2">
                      <Badge tone={statusTone("supported")}>
                        Cross-Workspace Leaks: {String(cacheBench.cross_workspace_cache_leaked_results ?? 0)}
                      </Badge>
                      <Badge tone={statusTone(cacheBench.invalidation_verified ? "supported" : "failed")}>
                        Mutation Invalidation Verified
                      </Badge>
                    </div>
                  </Card>

                  <Card className="p-4 text-xs">
                    <h3 className="mb-2 font-semibold uppercase tracking-wider text-text-secondary">
                      CPU Cross-Encoder Threading Microbenchmark
                    </h3>
                    <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                      {Object.entries(asObj(rerankAdapt.cpu_thread_batch_microbenchmark)).map(
                        ([k, v]) => (
                          <div key={k} className="rounded border border-border bg-canvas p-2">
                            <div className="text-text-muted">{k.replace(/_/g, " ")}</div>
                            <div className="mt-0.5 text-text-primary">{num(v, 1)} ms</div>
                          </div>
                        )
                      )}
                    </div>
                    <p className="mt-2 text-[11px] text-text-muted">
                      On WSL2 Docker CPU inference, pinning fewer Torch threads outperforms oversubscribing 8 threads.
                    </p>
                  </Card>
                </div>

                <Card className="overflow-x-auto p-4">
                  <h3 className="mb-2 text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Local Docker Concurrent Load Test Summary
                  </h3>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border bg-canvas text-text-muted">
                      <tr>
                        <th className="px-2.5 py-2">Scenario</th>
                        <th className="px-2.5 py-2">Concurrency</th>
                        <th className="px-2.5 py-2">Requests</th>
                        <th className="px-2.5 py-2">Error Rate</th>
                        <th className="px-2.5 py-2">Throughput</th>
                        <th className="px-2.5 py-2">Mean ms</th>
                        <th className="px-2.5 py-2">P95 ms</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {(Array.isArray(loadTest.results) ? loadTest.results : []).map((raw, i) => {
                        const r = asObj(raw);
                        return (
                          <tr key={`${asStr(r.scenario)}-${String(r.concurrency)}-${i}`}>
                            <td className="px-2.5 py-2 font-semibold text-text-primary">
                              {asStr(r.scenario)}
                            </td>
                            <td className="px-2.5 py-2">{String(r.concurrency ?? 0)}</td>
                            <td className="px-2.5 py-2">{String(r.total_requests ?? 0)}</td>
                            <td className="px-2.5 py-2 text-emerald-400">{pct(r.error_rate)}</td>
                            <td className="px-2.5 py-2">{num(r.throughput_rps, 2)} req/s</td>
                            <td className="px-2.5 py-2">{num(r.mean_ms, 1)}</td>
                            <td className="px-2.5 py-2">{num(r.p95_ms, 1)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </Card>
              </div>
            )}
          </>
        )}
      </div>
    </DemoShell>
  );
}
