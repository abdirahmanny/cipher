"use client";

import React from "react";
import { Activity, AlertTriangle, ArrowRight, ChevronDown, ChevronRight } from "lucide-react";
import { Badge, Card } from "@/components/ui/primitives";
import type { RetrievalTraceRead } from "@/types/api";

export function RetrievalTracePanel({ trace }: { trace: RetrievalTraceRead }) {
  const [expanded, setExpanded] = React.useState(false);

  const stages: Array<{ label: string; ms?: number }> = [
    { label: "Query", ms: trace.stage_latencies.embedding_ms },
    {
      label: "Retrieval",
      ms:
        (trace.stage_latencies.vector_ms ?? 0) + (trace.stage_latencies.keyword_ms ?? 0) ||
        undefined,
    },
    { label: "Fusion", ms: trace.stage_latencies.fusion_ms },
    { label: "Reranking", ms: trace.stage_latencies.rerank_ms },
    { label: "Context", ms: trace.stage_latencies.context_assembly_ms },
    { label: "Generation", ms: trace.stage_latencies.generation_ms },
    { label: "Verification", ms: trace.stage_latencies.verification_ms },
  ];

  return (
    <Card className="border-border bg-surface text-xs">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between px-4 py-3 text-left transition-colors hover:bg-surface-elevated/60"
      >
        <div className="flex flex-wrap items-center gap-2">
          {expanded ? (
            <ChevronDown className="h-4 w-4 text-text-muted" />
          ) : (
            <ChevronRight className="h-4 w-4 text-text-muted" />
          )}
          <Activity className="h-4 w-4 text-accent-muted" />
          <span className="font-medium text-text-primary">Retrieval Pipeline Inspector</span>
          <Badge tone="blue">{trace.strategy}</Badge>
          {trace.fallback_used && (
            <Badge tone="amber">
              <AlertTriangle className="h-3 w-3" /> Reranker Fallback
            </Badge>
          )}
        </div>
        <span className="font-mono text-[11px] text-text-muted">
          Total retrieval:{" "}
          {trace.stage_latencies.total_retrieval_ms !== undefined
            ? `${trace.stage_latencies.total_retrieval_ms.toFixed(1)} ms`
            : "—"}
        </span>
      </button>

      {expanded && (
        <div className="space-y-4 border-t border-border p-4">
          {/* Pipeline Stage Visualization */}
          <div>
            <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-text-muted">
              Stage Execution &amp; Latencies
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {stages.map((st, idx) => (
                <React.Fragment key={st.label}>
                  {idx > 0 && <ArrowRight className="h-3.5 w-3.5 text-text-muted" />}
                  <div className="rounded border border-border bg-canvas px-2.5 py-1.5">
                    <div className="text-[10px] uppercase text-text-muted">{st.label}</div>
                    <div className="font-mono text-xs text-text-primary">
                      {st.ms !== undefined ? `${st.ms.toFixed(1)} ms` : "—"}
                    </div>
                  </div>
                </React.Fragment>
              ))}
            </div>
          </div>

          {/* Candidate Counts, Models & Filters */}
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div className="rounded border border-border bg-canvas p-2.5">
              <div className="text-[10px] font-semibold uppercase text-text-muted">
                Candidate Counts
              </div>
              <pre className="mt-1 font-mono text-[11px] text-text-secondary">
                {JSON.stringify(trace.candidate_counts, null, 2)}
              </pre>
            </div>
            <div className="rounded border border-border bg-canvas p-2.5">
              <div className="text-[10px] font-semibold uppercase text-text-muted">
                Applied / Inferred Filters
              </div>
              <pre className="mt-1 font-mono text-[11px] text-text-secondary">
                {JSON.stringify(
                  { applied: trace.applied_filters, inferred: trace.inferred_filters },
                  null,
                  2
                )}
              </pre>
            </div>
            <div className="rounded border border-border bg-canvas p-2.5">
              <div className="text-[10px] font-semibold uppercase text-text-muted">
                Models &amp; Context Exclusions
              </div>
              <pre className="mt-1 font-mono text-[11px] text-text-secondary">
                {JSON.stringify(
                  {
                    models: trace.model_versions,
                    excluded_count: trace.excluded_candidates.length,
                  },
                  null,
                  2
                )}
              </pre>
            </div>
          </div>

          {/* Ranking Comparison Table */}
          {trace.ranking_comparison.length > 0 && (
            <div>
              <div className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                Ranking &amp; Score Comparison
              </div>
              <div className="overflow-x-auto rounded border border-border">
                <table className="w-full text-left font-mono text-[11px]">
                  <thead className="border-b border-border bg-surface-elevated text-text-muted">
                    <tr>
                      <th className="px-2.5 py-2">Final</th>
                      <th className="px-2.5 py-2">Doc ID</th>
                      <th className="px-2.5 py-2">Page</th>
                      <th className="px-2.5 py-2">Vec Rank (Sim)</th>
                      <th className="px-2.5 py-2">KW Rank (Score)</th>
                      <th className="px-2.5 py-2">RRF Rank (Score)</th>
                      <th className="px-2.5 py-2">Rerank (Score)</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border bg-canvas">
                    {trace.ranking_comparison.map((row, i) => (
                      <tr key={`${String(row.chunk_id)}-${i}`}>
                        <td className="px-2.5 py-1.5 text-text-primary">
                          {row.final_rank !== null && row.final_rank !== undefined
                            ? `#${row.final_rank}`
                            : "—"}
                        </td>
                        <td className="px-2.5 py-1.5 text-text-secondary">
                          {String(row.doc_identifier || "—")}
                        </td>
                        <td className="px-2.5 py-1.5 text-text-muted">
                          p.{String(row.start_page || "—")}
                        </td>
                        <td className="px-2.5 py-1.5">
                          {row.vector_rank
                            ? `#${row.vector_rank} (${Number(row.similarity_score ?? 0).toFixed(3)})`
                            : "—"}
                        </td>
                        <td className="px-2.5 py-1.5">
                          {row.keyword_rank
                            ? `#${row.keyword_rank} (${Number(row.keyword_score ?? 0).toFixed(2)})`
                            : "—"}
                        </td>
                        <td className="px-2.5 py-1.5">
                          {row.rrf_rank
                            ? `#${row.rrf_rank} (${Number(row.rrf_score ?? 0).toFixed(4)})`
                            : "—"}
                        </td>
                        <td className="px-2.5 py-1.5">
                          {row.rerank_rank
                            ? `#${row.rerank_rank} (${Number(row.rerank_score ?? 0).toFixed(3)})`
                            : "—"}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {(trace.warnings.length > 0 || trace.errors.length > 0) && (
            <div className="rounded border border-amber-700/50 bg-amber-950/30 p-2.5 text-[11px] text-amber-200">
              {trace.warnings.concat(trace.errors).join(" | ")}
            </div>
          )}
        </div>
      )}
    </Card>
  );
}
