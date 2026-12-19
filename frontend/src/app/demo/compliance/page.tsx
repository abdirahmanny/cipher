"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  CheckSquare,
  ChevronDown,
  ChevronRight,
  ExternalLink,
  Info,
} from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import {
  Badge,
  Button,
  EmptyState,
  ErrorBanner,
  Select,
  Skeleton,
  cn,
  statusTone,
} from "@/components/ui/primitives";
import { demoData } from "@/lib/demo-data";
import type { DemoFindingItem } from "@/types/demo";

function severityDot(sev: string) {
  const s = sev.toLowerCase();
  if (s === "high" || s === "critical") return "bg-red-400";
  if (s === "medium") return "bg-amber-400";
  return "bg-sky-400";
}

export default function DemoCompliancePage() {
  const complianceQuery = useQuery({
    queryKey: ["demo-compliance"],
    queryFn: () => demoData.compliance(),
  });

  const [severityFilter, setSeverityFilter] = useState("");
  const [ruleFilter, setRuleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [showDisclaimer, setShowDisclaimer] = useState(false);
  const [previewOverrides, setPreviewOverrides] = useState<Record<string, string>>({});
  const [selectedId, setSelectedId] = useState<string>("");

  const items = useMemo(() => complianceQuery.data?.items || [], [complianceQuery.data]);

  const ruleKeys = useMemo(
    () => Array.from(new Set(items.map((f) => f.rule_key))).sort(),
    [items]
  );

  const enriched = useMemo(
    () =>
      items.map((f) => ({
        ...f,
        effectiveStatus: previewOverrides[f.id] || f.review_status,
      })),
    [items, previewOverrides]
  );

  const filtered = useMemo(
    () =>
      enriched.filter((f) => {
        if (severityFilter && f.severity.toLowerCase() !== severityFilter) return false;
        if (ruleFilter && f.rule_key !== ruleFilter) return false;
        if (statusFilter && f.effectiveStatus !== statusFilter) return false;
        return true;
      }),
    [enriched, severityFilter, ruleFilter, statusFilter]
  );

  const selectedFinding: (DemoFindingItem & { effectiveStatus: string }) | null = useMemo(
    () => filtered.find((f) => f.id === selectedId) || filtered[0] || null,
    [filtered, selectedId]
  );

  const setPreviewStatus = (id: string, next: string) => {
    setPreviewOverrides((prev) => ({ ...prev, [id]: next }));
  };

  return (
    <DemoShell
      title="Compliance"
      subtitle="Deterministic policy findings separated cleanly from generative analysis."
    >
      <div className="space-y-4">
        {/* Filter Strip + Expandable Policy Scope */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-lg border border-border bg-surface p-3">
          <div className="flex flex-wrap items-center gap-2">
            <Select
              value={severityFilter}
              onChange={(e) => setSeverityFilter(e.target.value)}
              className="text-xs"
              aria-label="Filter by severity"
            >
              <option value="">All severities</option>
              <option value="high">High severity</option>
              <option value="medium">Medium severity</option>
              <option value="low">Low severity</option>
            </Select>
            <Select
              value={ruleFilter}
              onChange={(e) => setRuleFilter(e.target.value)}
              className="text-xs"
              aria-label="Filter by rule"
            >
              <option value="">All deterministic rules</option>
              {ruleKeys.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </Select>
            <Select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="text-xs"
              aria-label="Filter by review status"
            >
              <option value="">All review statuses</option>
              <option value="OPEN">OPEN</option>
              <option value="APPROVED">APPROVED</option>
              <option value="DISMISSED">DISMISSED</option>
            </Select>
          </div>

          <button
            type="button"
            onClick={() => setShowDisclaimer((v) => !v)}
            className="inline-flex items-center gap-1.5 text-xs text-text-secondary hover:text-text-primary"
          >
            <Info className="h-3.5 w-3.5 text-accent-muted" />
            <span>Demonstration Policy Disclaimer</span>
            {showDisclaimer ? (
              <ChevronDown className="h-3.5 w-3.5" />
            ) : (
              <ChevronRight className="h-3.5 w-3.5" />
            )}
          </button>
        </div>

        {showDisclaimer && (
          <p className="rounded-lg border border-border bg-surface px-4 py-2.5 text-xs text-text-muted">
            Deterministic compliance rules inspect extracted document fields against configurable demonstration policies
            and do not establish legally authoritative regulatory determinations. Review status toggles below are
            client-only previews.
          </p>
        )}

        {complianceQuery.isError && (
          <ErrorBanner
            message={
              complianceQuery.error instanceof Error
                ? complianceQuery.error.message
                : "Failed to load compliance fixtures."
            }
          />
        )}

        {complianceQuery.isLoading ? (
          <Skeleton className="h-80 w-full" />
        ) : filtered.length === 0 ? (
          <EmptyState
            title="No compliance findings match these filters"
            description="Reset severity or rule filters to inspect all exported findings."
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            {/* Clean Data Table */}
            <div className="min-w-0 overflow-hidden rounded-lg border border-border bg-surface xl:col-span-7">
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border text-[11px] font-medium text-text-muted">
                    <tr>
                      <th className="px-4 py-2.5">Rule</th>
                      <th className="px-3 py-2.5">Document</th>
                      <th className="px-3 py-2.5">Severity</th>
                      <th className="px-3 py-2.5">Status</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {filtered.map((finding) => {
                      const active = selectedFinding?.id === finding.id;
                      return (
                        <tr
                          key={finding.id}
                          className={cn(
                            "transition-colors duration-150",
                            active ? "bg-violet-500/10" : "hover:bg-surface-elevated/60"
                          )}
                        >
                          <td className="px-4 py-3">
                            <button
                              type="button"
                              onClick={() => setSelectedId(finding.id)}
                              className="text-left focus:outline-none"
                            >
                              <div className="font-mono text-xs font-medium text-text-primary hover:text-accent-muted">
                                {finding.rule_key}
                              </div>
                              <div className="mt-0.5 line-clamp-1 text-[11px] text-text-muted">
                                {finding.explanation}
                              </div>
                            </button>
                          </td>
                          <td className="px-3 py-3 font-mono text-[11px] text-text-secondary">
                            <div>{finding.doc_identifier || finding.document_filename}</div>
                            <div className="text-[10px] text-text-muted">
                              {finding.source_page ? `p.${finding.source_page}` : "doc"}
                            </div>
                          </td>
                          <td className="px-3 py-3">
                            <span className="inline-flex items-center gap-1.5 text-xs capitalize text-text-secondary">
                              <span className={cn("h-1.5 w-1.5 rounded-full", severityDot(finding.severity))} />
                              {finding.severity}
                            </span>
                          </td>
                          <td className="px-3 py-3">
                            <Badge tone={statusTone(finding.effectiveStatus)}>
                              {finding.effectiveStatus}
                            </Badge>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            </div>

            {/* Selected Finding Inspector */}
            {selectedFinding && (
              <div className="h-fit space-y-4 rounded-lg border border-border bg-surface p-4 xl:col-span-5">
                <div className="flex flex-wrap items-start justify-between gap-2 border-b border-border pb-3">
                  <div className="min-w-0">
                    <div className="font-mono text-xs font-semibold text-text-primary">
                      {selectedFinding.rule_key}
                    </div>
                    <div className="mt-0.5 truncate text-xs text-text-muted">
                      {selectedFinding.document_title || selectedFinding.document_filename}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Badge tone={statusTone(selectedFinding.severity)}>
                      {selectedFinding.severity}
                    </Badge>
                    <Badge tone="blue">Deterministic</Badge>
                  </div>
                </div>

                <div className="space-y-1.5 text-xs">
                  <div className="text-[11px] font-medium text-text-muted">Explanation</div>
                  <p className="leading-relaxed text-text-secondary">{selectedFinding.explanation}</p>
                </div>

                {selectedFinding.supporting_evidence && (
                  <div className="space-y-1.5 text-xs">
                    <div className="text-[11px] font-medium text-text-muted">Evidence</div>
                    <pre className="whitespace-pre-wrap rounded-md border border-border bg-canvas p-2.5 font-mono text-[11px] text-text-secondary">
                      {selectedFinding.supporting_evidence}
                    </pre>
                  </div>
                )}

                <div className="space-y-2 rounded-md border border-border bg-canvas p-3 text-xs">
                  <div className="flex items-center gap-1.5 font-medium text-text-primary">
                    <CheckSquare className="h-3.5 w-3.5 text-accent-muted" />
                    Preview Triage State (Client-Only)
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {["OPEN", "APPROVED", "DISMISSED"].map((st) => (
                      <Button
                        key={st}
                        variant={selectedFinding.effectiveStatus === st ? "primary" : "secondary"}
                        size="sm"
                        onClick={() => setPreviewStatus(selectedFinding.id, st)}
                      >
                        {st}
                      </Button>
                    ))}
                  </div>
                </div>

                <Link
                  href={`/demo/documents?doc=${encodeURIComponent(selectedFinding.document_id)}&page=${
                    selectedFinding.source_page || 1
                  }`}
                >
                  <Button variant="secondary" size="sm" className="w-full">
                    <ExternalLink className="h-3.5 w-3.5" />
                    Open Document (p.{selectedFinding.source_page || 1})
                  </Button>
                </Link>
              </div>
            )}
          </div>
        )}
      </div>
    </DemoShell>
  );
}
