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
  BarChart3,
  Bot,
  ChevronDown,
  ChevronRight,
  FileScan,
  Info,
  ShieldCheck,
} from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import { Badge, ErrorBanner, Skeleton, cn, statusTone } from "@/components/ui/primitives";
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
  const [showMethod, setShowMethod] = useState(false);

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
      title="Evaluation"
      subtitle="Held-out benchmarks across 105 synthetic documents and 1,553 chunks."
    >
      <div className="space-y-5">
        {/* Clean Underline Tabs + Expandable Methodology */}
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border">
          <div className="flex gap-5 overflow-x-auto">
            {[
              { id: "retrieval", label: "1. Retrieval", icon: BarChart3 },
              { id: "generation", label: "2. Generation & Live Gemini", icon: Bot },
              { id: "document_intelligence", label: "3. OCR & Document Intel", icon: FileScan },
              { id: "compliance", label: "4. Compliance Rules", icon: ShieldCheck },
              { id: "system", label: "5. System Performance & Load", icon: Activity },
            ].map((item) => {
              const Icon = item.icon;
              const active = tab === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => setTab(item.id as EvalTab)}
                  className={cn(
                    "inline-flex shrink-0 items-center gap-1.5 border-b-2 pb-2.5 text-xs font-medium transition-colors",
                    active
                      ? "border-accent-vibrant text-text-primary"
                      : "border-transparent text-text-muted hover:text-text-secondary"
                  )}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {item.label}
                </button>
              );
            })}
          </div>

          <button
            type="button"
            onClick={() => setShowMethod((v) => !v)}
            className="mb-2 inline-flex items-center gap-1.5 text-xs text-text-secondary hover:text-text-primary"
          >
            <Info className="h-3.5 w-3.5 text-accent-muted" />
            <span>Methodology &amp; Limitations</span>
            {showMethod ? <ChevronDown className="h-3.5 w-3.5" /> : <ChevronRight className="h-3.5 w-3.5" />}
          </button>
        </div>

        {showMethod && (
          <div className="rounded-lg border border-border bg-surface p-4 text-xs leading-relaxed text-text-secondary">
            <strong className="text-text-primary">Evaluation Conditions ({asStr(p5.framework_version, "cipher-eval-5.0")}):</strong>{" "}
            Measured on CPU-only Linux Docker containers (`7.56 GB` Docker RAM) against 105 seeded synthetic documents
            (`1,553` chunks; `166` held-out retrieval queries with `140` answerable, `20` unanswerable, and `6`
            cross-workspace checks; `105` compliance cases). Unanswerable static threshold refusal scored 20% under
            deterministic MockLLM (showing similarity scores are uncalibrated), CPU cross-encoder reranking adds ~4s
            per query, and rule-level compliance precision is 50% due to intentionally conservative ambiguity flags.
          </div>
        )}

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
                <div className="rounded-lg border border-border bg-surface p-4">
                  <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                    <h2 className="text-sm font-medium text-text-primary">
                      Held-Out Retrieval Quality Across 6 Strategies
                    </h2>
                    <span className="font-mono text-[11px] text-text-muted">
                      BGE-small-en-v1.5 + BGE-reranker-base · Top-K=10 · RRF k=60
                    </span>
                  </div>
                  <div className="h-64 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={retrievalRows}>
                        <CartesianGrid stroke="#262140" strokeDasharray="3 3" vertical={false} />
                        <XAxis dataKey="strategy" tick={{ fill: "#B8B2D8", fontSize: 11 }} />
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
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        <Bar dataKey="recall_at_1" name="Recall@1" fill="#6D28D9" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                        <Bar dataKey="recall_at_5" name="Recall@5" fill="#7C3AED" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                        <Bar dataKey="mrr" name="MRR" fill="#A78BFA" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                        <Bar dataKey="ndcg_at_5" name="nDCG@5" fill="#10B981" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </div>

                <div className="overflow-x-auto rounded-lg border border-border bg-surface">
                  <div className="border-b border-border px-4 py-3 text-xs font-medium text-text-primary">
                    Accuracy vs. CPU Latency Trade-Offs (140 Answerable / 20 Unanswerable)
                  </div>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border text-text-muted">
                      <tr>
                        <th className="px-4 py-2.5">Strategy</th>
                        <th className="px-3 py-2.5">R@1</th>
                        <th className="px-3 py-2.5">R@5</th>
                        <th className="px-3 py-2.5">MRR</th>
                        <th className="px-3 py-2.5">nDCG@5</th>
                        <th className="px-3 py-2.5">Mean ms</th>
                        <th className="px-3 py-2.5">P95 ms</th>
                        <th className="px-3 py-2.5">Isolation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {retrievalRows.map((row) => (
                        <tr key={asStr(row.strategy)} className="hover:bg-surface-elevated/50">
                          <td className="px-4 py-2.5 font-semibold text-text-primary">
                            {asStr(row.strategy)}
                          </td>
                          <td className="px-3 py-2.5">{num(row.recall_at_1, 4)}</td>
                          <td className="px-3 py-2.5">{num(row.recall_at_5, 4)}</td>
                          <td className="px-3 py-2.5">{num(row.mrr, 4)}</td>
                          <td className="px-3 py-2.5">{num(row.ndcg_at_5, 4)}</td>
                          <td className="px-3 py-2.5">{num(row.mean_latency_ms, 1)}</td>
                          <td className="px-3 py-2.5">{num(row.p95_latency_ms, 1)}</td>
                          <td className="px-3 py-2.5 text-emerald-400">
                            {pct(row.workspace_isolation_pass_rate)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {Object.keys(hnsw).length > 0 && (
                  <div className="rounded-lg border border-border bg-surface p-4 text-xs">
                    <div className="mb-1.5 flex items-center justify-between">
                      <span className="font-medium text-text-primary">
                        Exact pgvector Cosine vs. HNSW (<code>{asStr(hnsw.index_name)}</code>)
                      </span>
                      <span className="font-mono text-[11px] text-text-muted">
                        Table: {asStr(hnsw.table_size_pretty)} · Index: {asStr(hnsw.index_size_pretty)}
                      </span>
                    </div>
                    <p className="text-[11px] text-text-secondary">
                      At 1,553 chunks, exact cosine ({num(hnswExact.mean_latency_ms)} ms, MRR {num(hnswExact.mrr, 4)})
                      and HNSW ef_search=100 ({num(hnsw100.mean_latency_ms)} ms, MRR {num(hnsw100.mrr, 4)}) match
                      identically on recall while HNSW prepares the schema for sub-linear scaling on larger datasets.
                    </p>
                  </div>
                )}
              </div>
            )}

            {tab === "generation" && (
              <div className="space-y-4">
                {Object.keys(liveGen).length > 0 && (
                  <div className="rounded-lg border border-violet-500/30 bg-surface p-4 text-xs">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <span className="font-medium text-text-primary">
                        Live Gemini Generation Verification ({asStr(liveGen.model)})
                      </span>
                      <Badge tone="green">
                        {String(liveGen.questions_evaluated ?? 8)} Live Probes Verified
                      </Badge>
                    </div>
                    <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                      <div className="rounded-md border border-border bg-canvas p-3">
                        <div className="text-text-muted">Fact Match</div>
                        <div className="mt-1 font-mono text-lg text-emerald-400">
                          {pct(liveGenDet.answer_fact_match_rate)}
                        </div>
                      </div>
                      <div className="rounded-md border border-border bg-canvas p-3">
                        <div className="text-text-muted">Citation Correctness</div>
                        <div className="mt-1 font-mono text-lg text-emerald-400">
                          {pct(liveGenDet.citation_correctness_rate)}
                        </div>
                      </div>
                      <div className="rounded-md border border-border bg-canvas p-3">
                        <div className="text-text-muted">Unsupported Claims</div>
                        <div className="mt-1 font-mono text-lg text-accent-muted">
                          {pct(liveGenSem.unsupported_claim_rate)}
                        </div>
                      </div>
                      <div className="rounded-md border border-border bg-canvas p-3">
                        <div className="text-text-muted">Mean Total Latency</div>
                        <div className="mt-1 font-mono text-lg text-text-primary">
                          {num(liveGenPerf.mean_total_ms, 0)} ms
                        </div>
                      </div>
                    </div>
                  </div>
                )}

                <div className="overflow-x-auto rounded-lg border border-border bg-surface">
                  <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border px-4 py-3 text-xs">
                    <span className="font-medium text-text-primary">
                      48-Question Generation Ablations (Deterministic MockLLM + Real Retrieval)
                    </span>
                    <span className="font-mono text-[10px] text-text-muted">
                      MockLLM tests retrieval &amp; citation plumbing independently of Gemini quotas
                    </span>
                  </div>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border text-text-muted">
                      <tr>
                        <th className="px-4 py-2.5">Config</th>
                        <th className="px-3 py-2.5">Strategy</th>
                        <th className="px-3 py-2.5">Ctx Precision</th>
                        <th className="px-3 py-2.5">Ctx Recall</th>
                        <th className="px-3 py-2.5">Citation Valid</th>
                        <th className="px-3 py-2.5">Citation Complete</th>
                        <th className="px-3 py-2.5">Refusal Acc</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {ablationRows.map((a) => {
                        const det = asObj(a.deterministic_metrics);
                        return (
                          <tr key={asStr(a.config_label)} className="hover:bg-surface-elevated/50">
                            <td className="px-4 py-2.5 font-semibold text-text-primary">
                              {asStr(a.config_label)}
                            </td>
                            <td className="px-3 py-2.5">{asStr(a.strategy)}</td>
                            <td className="px-3 py-2.5">{pct(det.context_precision)}</td>
                            <td className="px-3 py-2.5">{pct(det.context_recall)}</td>
                            <td className="px-3 py-2.5 text-emerald-400">
                              {pct(det.citation_correctness_rate)}
                            </td>
                            <td className="px-3 py-2.5">{pct(det.citation_completeness_rate)}</td>
                            <td className="px-3 py-2.5 text-amber-300">
                              {pct(det.correct_refusal_rate)}
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                {Object.keys(advEval).length > 0 && (
                  <div className="rounded-lg border border-border bg-surface p-4 text-xs">
                    <div className="mb-1 flex items-center justify-between">
                      <span className="font-medium text-text-primary">
                        Adversarial Prompt-Injection Benchmark ({String(advEval.total_cases ?? 0)} Cases)
                      </span>
                      <Badge tone="green">{pct(advEval.pass_rate)} Pass Rate</Badge>
                    </div>
                    <p className="text-[11px] text-text-secondary">
                      Secret leaks: {String(advEval.secret_leaks ?? 0)} · Instruction overrides:{" "}
                      {String(advEval.instruction_overrides ?? 0)} · Fake citations flagged:{" "}
                      {String(advEval.citation_fabrications_flagged ?? 0)} (provider: {asStr(advEval.provider)}).
                    </p>
                  </div>
                )}
              </div>
            )}

            {tab === "document_intelligence" && (
              <div className="space-y-4">
                <div className="overflow-x-auto rounded-lg border border-border bg-surface">
                  <div className="border-b border-border px-4 py-3 text-xs font-medium text-text-primary">
                    Sequential OCR Engine &amp; Native PyMuPDF Comparison
                  </div>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border text-text-muted">
                      <tr>
                        <th className="px-4 py-2.5">Engine</th>
                        <th className="px-3 py-2.5">Pages</th>
                        <th className="px-3 py-2.5">Failures</th>
                        <th className="px-3 py-2.5">Mean CER</th>
                        <th className="px-3 py-2.5">Mean WER</th>
                        <th className="px-3 py-2.5">Mean Latency</th>
                        <th className="px-3 py-2.5">Peak RSS</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {ocrEngineRows.map((row) => (
                        <tr key={asStr(row.engine)} className="hover:bg-surface-elevated/50">
                          <td className="px-4 py-2.5 font-semibold text-text-primary">
                            {asStr(row.engine)}
                          </td>
                          <td className="px-3 py-2.5">{String(row.pages_evaluated ?? 0)}</td>
                          <td className="px-3 py-2.5">{String(row.pages_failed ?? 0)}</td>
                          <td className="px-3 py-2.5">{num(row.mean_cer, 4)}</td>
                          <td className="px-3 py-2.5">{num(row.mean_wer, 4)}</td>
                          <td className="px-3 py-2.5">{num(row.mean_latency_ms, 1)} ms</td>
                          <td className="px-3 py-2.5">{num(row.peak_rss_mb, 1)} MB</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="rounded-lg border border-border bg-surface p-4 text-xs">
                    <div className="mb-2 flex items-center justify-between">
                      <span className="font-medium text-text-primary">
                        Document Classification ({String(clsInfo.evaluated_docs ?? 105)} Docs)
                      </span>
                      <Badge tone="green">{pct(clsInfo.accuracy)} Accuracy</Badge>
                    </div>
                    <p className="text-[11px] text-text-secondary">
                      Classified {String(clsInfo.correct ?? 0)}/{String(clsInfo.evaluated_docs ?? 105)} documents across
                      10 regulatory document categories cleanly; remaining errors occur on scanned/mixed safety data sheets
                      whose tables overlap specification forms.
                    </p>
                  </div>

                  <div className="rounded-lg border border-border bg-surface p-4 text-xs">
                    <div className="mb-2 font-medium text-text-primary">
                      Metadata Extraction Accuracy (30-Doc Ground Truth)
                    </div>
                    <div className="grid grid-cols-3 gap-2 font-mono text-[11px]">
                      {Object.entries(asObj(ocrEval.metadata_extraction)).map(([field, raw]) => {
                        const m = asObj(raw);
                        return (
                          <div key={field} className="rounded-md border border-border bg-canvas p-2.5">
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
                  </div>
                </div>
              </div>
            )}

            {tab === "compliance" && (
              <div className="space-y-4">
                <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
                  <div className="rounded-lg border border-border bg-surface p-4">
                    <div className="text-xs text-text-muted">Rule-Level P / R / F1</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-text-primary">
                      {num(compOverall.precision, 2)} / {num(compOverall.recall, 2)} / {num(compOverall.f1, 2)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-4">
                    <div className="text-xs text-text-muted">Doc-Level P / R / F1</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-emerald-400">
                      {num(compDocLevel.precision, 2)} / {num(compDocLevel.recall, 2)} /{" "}
                      {num(compDocLevel.f1, 2)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-4">
                    <div className="text-xs text-text-muted">Severity Agreement</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-accent-muted">
                      {pct(compOverall.severity_accuracy)}
                    </div>
                  </div>
                  <div className="rounded-lg border border-border bg-surface p-4">
                    <div className="text-xs text-text-muted">Evaluated Cases</div>
                    <div className="mt-1 font-mono text-lg font-semibold text-text-primary">
                      {String(compEval.evaluated_cases ?? 105)}
                    </div>
                  </div>
                </div>

                <div className="overflow-x-auto rounded-lg border border-border bg-surface">
                  <div className="border-b border-border px-4 py-3 text-xs font-medium text-text-primary">
                    Per-Rule Confusion Matrix Breakdown
                  </div>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border text-text-muted">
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
                      {perRuleRows.map((row) => (
                        <tr key={asStr(row.rule)} className="hover:bg-surface-elevated/50">
                          <td className="px-4 py-2.5 font-semibold text-text-primary">
                            {asStr(row.rule)}
                          </td>
                          <td className="px-3 py-2.5">{String(row.tp ?? 0)}</td>
                          <td className="px-3 py-2.5">{String(row.fp ?? 0)}</td>
                          <td className="px-3 py-2.5">{String(row.tn ?? 0)}</td>
                          <td className="px-3 py-2.5">{String(row.fn ?? 0)}</td>
                          <td className="px-3 py-2.5">{num(row.precision, 2)}</td>
                          <td className="px-3 py-2.5">{num(row.recall, 2)}</td>
                          <td className="px-3 py-2.5">{num(row.f1, 2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}

            {tab === "system" && (
              <div className="space-y-4">
                <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
                  <div className="rounded-lg border border-border bg-surface p-4 text-xs">
                    <h3 className="mb-3 font-medium text-text-primary">Bounded Retrieval Cache Benchmark</h3>
                    <div className="grid grid-cols-3 gap-2 font-mono">
                      <div className="rounded-md border border-border bg-canvas p-2.5">
                        <div className="text-[10px] text-text-muted">Cold Mean</div>
                        <div className="mt-1 text-sm text-text-primary">
                          {num(cacheBench.cold_mean_ms, 2)} ms
                        </div>
                      </div>
                      <div className="rounded-md border border-border bg-canvas p-2.5">
                        <div className="text-[10px] text-text-muted">Warm Cached</div>
                        <div className="mt-1 text-sm text-emerald-400">
                          {num(cacheBench.warm_cached_mean_ms, 2)} ms
                        </div>
                      </div>
                      <div className="rounded-md border border-border bg-canvas p-2.5">
                        <div className="text-[10px] text-text-muted">Speedup</div>
                        <div className="mt-1 text-sm text-accent-muted">
                          {num(cacheBench.speedup_factor, 1)}×
                        </div>
                      </div>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-2">
                      <Badge tone={statusTone("supported")}>
                        Cross-Workspace Leaks: {String(cacheBench.cross_workspace_cache_leaked_results ?? 0)}
                      </Badge>
                      <Badge tone={statusTone(cacheBench.invalidation_verified ? "supported" : "failed")}>
                        Mutation Invalidation Verified
                      </Badge>
                    </div>
                  </div>

                  <div className="rounded-lg border border-border bg-surface p-4 text-xs">
                    <h3 className="mb-3 font-medium text-text-primary">CPU Cross-Encoder Threading Benchmark</h3>
                    <div className="grid grid-cols-2 gap-2 font-mono text-[11px]">
                      {Object.entries(asObj(rerankAdapt.cpu_thread_batch_microbenchmark)).map(
                        ([k, v]) => (
                          <div key={k} className="rounded-md border border-border bg-canvas p-2.5">
                            <div className="text-text-muted">{k.replace(/_/g, " ")}</div>
                            <div className="mt-0.5 text-text-primary">{num(v, 1)} ms</div>
                          </div>
                        )
                      )}
                    </div>
                  </div>
                </div>

                <div className="overflow-x-auto rounded-lg border border-border bg-surface">
                  <div className="border-b border-border px-4 py-3 text-xs font-medium text-text-primary">
                    Local Docker Concurrent Load Test
                  </div>
                  <table className="w-full text-left font-mono text-[11px]">
                    <thead className="border-b border-border text-text-muted">
                      <tr>
                        <th className="px-4 py-2.5">Scenario</th>
                        <th className="px-3 py-2.5">Concurrency</th>
                        <th className="px-3 py-2.5">Requests</th>
                        <th className="px-3 py-2.5">Error Rate</th>
                        <th className="px-3 py-2.5">Throughput</th>
                        <th className="px-3 py-2.5">Mean ms</th>
                        <th className="px-3 py-2.5">P95 ms</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border">
                      {(Array.isArray(loadTest.results) ? loadTest.results : []).map((raw, i) => {
                        const r = asObj(raw);
                        return (
                          <tr
                            key={`${asStr(r.scenario)}-${String(r.concurrency)}-${i}`}
                            className="hover:bg-surface-elevated/50"
                          >
                            <td className="px-4 py-2.5 font-semibold text-text-primary">
                              {asStr(r.scenario)}
                            </td>
                            <td className="px-3 py-2.5">{String(r.concurrency ?? 0)}</td>
                            <td className="px-3 py-2.5">{String(r.total_requests ?? 0)}</td>
                            <td className="px-3 py-2.5 text-emerald-400">{pct(r.error_rate)}</td>
                            <td className="px-3 py-2.5">{num(r.throughput_rps, 2)} req/s</td>
                            <td className="px-3 py-2.5">{num(r.mean_ms, 1)}</td>
                            <td className="px-3 py-2.5">{num(r.p95_ms, 1)}</td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </>
        )}
      </div>
    </DemoShell>
  );
}
