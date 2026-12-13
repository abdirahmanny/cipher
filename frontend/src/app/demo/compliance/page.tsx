"use client";

import React, { useMemo, useState } from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  CheckSquare,
  ExternalLink,
  Info,
  ShieldAlert,
} from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import {
  Badge,
  Button,
  Card,
  EmptyState,
  ErrorBanner,
  Select,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";
import { demoData } from "@/lib/demo-data";
import type { DemoFindingItem } from "@/types/demo";

export default function DemoCompliancePage() {
  const complianceQuery = useQuery({
    queryKey: ["demo-compliance"],
    queryFn: () => demoData.compliance(),
  });

  const [severityFilter, setSeverityFilter] = useState("");
  const [ruleFilter, setRuleFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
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
      title="Deterministic Compliance Findings"
      subtitle="Rule-based inspection across synthetic regulatory PDFs, distinct from AI-generated QA text."
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-amber-700/40 bg-amber-950/20 px-3.5 py-2.5 text-xs text-amber-200">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 shrink-0 text-amber-400" />
            <span>
              <strong>Demonstration Policy Disclaimer:</strong> Cipher compliance rules evaluate configurable
              demonstration rules deterministically and are <strong>not</strong> legally authoritative regulatory
              certifications. Public review status toggles below are client-only previews (no database writes).
            </span>
          </div>
          <Badge tone="neutral">{items.length} Showcase Findings</Badge>
        </div>

        {complianceQuery.isError && (
          <ErrorBanner
            message={
              complianceQuery.error instanceof Error
                ? complianceQuery.error.message
                : "Failed to load compliance fixtures."
            }
          />
        )}

        <Card className="p-3.5">
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-3">
            <Select value={severityFilter} onChange={(e) => setSeverityFilter(e.target.value)}>
              <option value="">All severities</option>
              <option value="high">High severity</option>
              <option value="medium">Medium severity</option>
              <option value="low">Low severity</option>
            </Select>
            <Select value={ruleFilter} onChange={(e) => setRuleFilter(e.target.value)}>
              <option value="">All deterministic rules</option>
              {ruleKeys.map((r) => (
                <option key={r} value={r}>
                  {r}
                </option>
              ))}
            </Select>
            <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
              <option value="">All review statuses</option>
              <option value="PENDING">PENDING</option>
              <option value="APPROVED">APPROVED</option>
              <option value="DISMISSED">DISMISSED</option>
            </Select>
          </div>
        </Card>

        {complianceQuery.isLoading ? (
          <Skeleton className="h-80 w-full" />
        ) : filtered.length === 0 ? (
          <EmptyState
            title="No compliance findings match these filters"
            description="Reset severity or rule filters to inspect all exported showcase findings."
          />
        ) : (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            <Card className="overflow-hidden xl:col-span-7">
              <div className="divide-y divide-border">
                {filtered.map((finding) => {
                  const active = selectedFinding?.id === finding.id;
                  return (
                    <button
                      key={finding.id}
                      type="button"
                      onClick={() => setSelectedId(finding.id)}
                      className={`w-full p-3.5 text-left text-xs transition-colors ${
                        active ? "bg-blue-950/25" : "hover:bg-surface-elevated"
                      }`}
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <ShieldAlert className="h-3.5 w-3.5 text-accent-muted" />
                          <span className="font-mono font-semibold text-text-primary">
                            {finding.rule_key}
                          </span>
                        </div>
                        <div className="flex items-center gap-1.5">
                          <Badge tone={statusTone(finding.severity)}>{finding.severity}</Badge>
                          <Badge tone={statusTone(finding.effectiveStatus)}>
                            {finding.effectiveStatus}
                          </Badge>
                        </div>
                      </div>
                      <p className="mt-1.5 text-text-secondary">{finding.explanation}</p>
                      <div className="mt-1.5 font-mono text-[10px] text-text-muted">
                        {finding.document_title || finding.document_filename} ·{" "}
                        {finding.doc_identifier || finding.document_filename} ·{" "}
                        {finding.source_page ? `p.${finding.source_page}` : "document-level"}
                      </div>
                    </button>
                  );
                })}
              </div>
            </Card>

            {selectedFinding && (
              <Card className="h-fit space-y-3 p-4 xl:col-span-5">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
                  <div>
                    <div className="font-mono text-xs font-semibold text-text-primary">
                      {selectedFinding.rule_key}
                    </div>
                    <div className="mt-0.5 text-[11px] text-text-muted">
                      {selectedFinding.document_title || selectedFinding.document_filename}
                    </div>
                  </div>
                  <div className="flex items-center gap-1.5">
                    <Badge tone={statusTone(selectedFinding.severity)}>
                      {selectedFinding.severity}
                    </Badge>
                    <Badge tone="blue">Deterministic Rule</Badge>
                  </div>
                </div>

                <div className="space-y-2 text-xs">
                  <div className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                    Finding Explanation
                  </div>
                  <p className="rounded border border-border bg-canvas p-2.5 text-text-secondary">
                    {selectedFinding.explanation}
                  </p>
                </div>

                {selectedFinding.supporting_evidence && (
                  <div className="space-y-1.5 text-xs">
                    <div className="text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                      Supporting Evidence
                    </div>
                    <pre className="whitespace-pre-wrap rounded border border-border bg-canvas p-2.5 font-mono text-[11px] text-text-secondary">
                      {selectedFinding.supporting_evidence}
                    </pre>
                  </div>
                )}

                <div className="space-y-2 rounded border border-border bg-canvas p-3 text-xs">
                  <div className="flex items-center gap-1.5 font-medium text-text-primary">
                    <CheckSquare className="h-3.5 w-3.5 text-accent-muted" />
                    Preview Review State (Client-Only)
                  </div>
                  <p className="text-[11px] text-text-muted">
                    Test triage state transitions safely in your browser without altering PostgreSQL.
                  </p>
                  <div className="flex flex-wrap gap-1.5">
                    {["PENDING", "APPROVED", "DISMISSED"].map((st) => (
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
                    Open Referenced Document (p.{selectedFinding.source_page || 1})
                  </Button>
                </Link>
              </Card>
            )}
          </div>
        )}
      </div>
    </DemoShell>
  );
}
