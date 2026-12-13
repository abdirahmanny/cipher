"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CheckSquare, ExternalLink, ShieldAlert, Sliders } from "lucide-react";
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
  Modal,
  Select,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";
import type { ComplianceFindingRead } from "@/types/api";

function ComplianceContent() {
  const { activeWorkspace, hasPermission } = useAuth();
  const wsId = activeWorkspace?.workspace_id;
  const queryClient = useQueryClient();

  const canReview = hasPermission("compliance:review");
  const canManageRules = hasPermission("compliance:manage_rules");

  const [tab, setTab] = useState<"findings" | "rules">("findings");
  const [severity, setSeverity] = useState("");
  const [reviewStatus, setReviewStatus] = useState("");
  const [docIdFilter, setDocIdFilter] = useState("");
  const [offset, setOffset] = useState(0);
  const limit = 25;

  const [selectedFinding, setSelectedFinding] = useState<ComplianceFindingRead | null>(null);
  const [nextStatus, setNextStatus] = useState("APPROVED");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    setOffset(0);
    setDocIdFilter("");
    setSelectedFinding(null);
    setNotes("");
    setActionError(null);
  }, [wsId]);

  const findingsQuery = useQuery({
    queryKey: ["compliance-findings", wsId, severity, reviewStatus, docIdFilter, offset],
    queryFn: () =>
      api.compliance.listFindings({
        severity: severity || undefined,
        review_status: reviewStatus || undefined,
        document_id: docIdFilter || undefined,
        limit,
        offset,
      }),
    enabled: Boolean(wsId),
  });

  const docsQuery = useQuery({
    queryKey: ["compliance-docs-lookup", wsId],
    queryFn: () => api.documents.list({ limit: 100 }),
    enabled: Boolean(wsId),
  });

  const rulesQuery = useQuery({
    queryKey: ["compliance-rules", wsId],
    queryFn: () => api.compliance.listRules(),
    enabled: Boolean(wsId) && tab === "rules",
  });

  const docNameMap = new Map(
    (docsQuery.data?.items || []).map((d) => [d.id, d.original_filename])
  );

  const handleReviewSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedFinding) return;
    setActionError(null);
    setSaving(true);
    try {
      await api.compliance.reviewFinding(selectedFinding.id, {
        review_status: nextStatus,
        reviewer_notes: notes.trim() || undefined,
      });
      setSelectedFinding(null);
      setNotes("");
      await queryClient.invalidateQueries({ queryKey: ["compliance-findings", wsId] });
      await queryClient.invalidateQueries({ queryKey: ["dashboard", wsId] });
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Failed to update finding.");
    } finally {
      setSaving(false);
    }
  };

  const handleToggleRule = async (ruleKey: string, enabled: boolean) => {
    setActionError(null);
    try {
      await api.compliance.updateRule(ruleKey, { enabled });
      await rulesQuery.refetch();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Failed to update rule.");
    }
  };

  return (
    <AppShell
      title="Compliance Center"
      breadcrumbs={[{ label: activeWorkspace?.workspace_name || "Workspace", href: "/" }, { label: "Compliance" }]}
      actions={
        <div className="flex gap-1.5">
          <Button
            size="sm"
            variant={tab === "findings" ? "primary" : "secondary"}
            onClick={() => setTab("findings")}
          >
            <ShieldAlert className="h-3.5 w-3.5" /> Findings Queue
          </Button>
          <Button
            size="sm"
            variant={tab === "rules" ? "primary" : "secondary"}
            onClick={() => setTab("rules")}
          >
            <Sliders className="h-3.5 w-3.5" /> Deterministic Rules
          </Button>
        </div>
      }
    >
      <div className="space-y-4">
        <div className="rounded-md border border-blue-500/30 bg-accent-soft/20 px-4 py-2.5 text-xs text-text-secondary">
          <strong className="text-text-primary">Decision-Support Notice:</strong> Cipher&apos;s compliance engine applies configurable deterministic rules (e.g., expiration date, review age, missing metadata). Findings require human review and are{" "}
          <strong className="text-text-primary">NOT legally authoritative regulatory determinations</strong>.
        </div>

        {actionError && <ErrorBanner message={actionError} />}

        {tab === "findings" && (
          <>
            <Card className="p-3">
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3">
                <Select
                  aria-label="Filter by severity"
                  value={severity}
                  onChange={(e) => {
                    setSeverity(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">All Severities</option>
                  <option value="critical">Critical</option>
                  <option value="high">High</option>
                  <option value="medium">Medium</option>
                  <option value="low">Low</option>
                </Select>
                <Select
                  aria-label="Filter by review status"
                  value={reviewStatus}
                  onChange={(e) => {
                    setReviewStatus(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">All Review Statuses</option>
                  <option value="OPEN">Open</option>
                  <option value="APPROVED">Approved</option>
                  <option value="REJECTED">Rejected</option>
                  <option value="CORRECTED">Corrected</option>
                </Select>
                <Select
                  aria-label="Filter by document"
                  value={docIdFilter}
                  onChange={(e) => {
                    setDocIdFilter(e.target.value);
                    setOffset(0);
                  }}
                >
                  <option value="">All Documents</option>
                  {(docsQuery.data?.items || []).map((d) => (
                    <option key={d.id} value={d.id}>
                      {d.original_filename}
                    </option>
                  ))}
                </Select>
              </div>
            </Card>

            <Card className="overflow-hidden">
              {findingsQuery.error && (
                <ErrorBanner
                  className="m-4"
                  message={
                    findingsQuery.error instanceof ApiError
                      ? findingsQuery.error.message
                      : "Failed to load compliance findings."
                  }
                  onRetry={() => void findingsQuery.refetch()}
                />
              )}

              {findingsQuery.isLoading ? (
                <div className="space-y-3 p-4">
                  <Skeleton className="h-12 w-full" />
                  <Skeleton className="h-12 w-full" />
                </div>
              ) : !findingsQuery.data || findingsQuery.data.items.length === 0 ? (
                <div className="p-6">
                  <EmptyState
                    title="No compliance findings match the active filter"
                    description="Deterministic compliance rules automatically populate findings during document processing."
                  />
                </div>
              ) : (
                <>
                  <div className="overflow-x-auto">
                    <table className="w-full text-left text-xs">
                      <thead className="border-b border-border bg-surface-elevated text-[11px] uppercase tracking-wider text-text-muted">
                        <tr>
                          <th className="px-4 py-3">Rule &amp; Origin</th>
                          <th className="px-3 py-3">Document</th>
                          <th className="px-3 py-3">Severity</th>
                          <th className="px-3 py-3">Status</th>
                          <th className="px-3 py-3">Explanation &amp; Evidence</th>
                          <th className="px-4 py-3 text-right">Actions</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-border">
                        {findingsQuery.data.items.map((f) => (
                          <tr key={f.id} className="align-top hover:bg-surface-elevated/40">
                            <td className="px-4 py-3">
                              <div className="font-mono font-semibold text-text-primary">
                                {f.rule_key}
                              </div>
                              <Badge tone="neutral" className="mt-1">
                                {f.is_deterministic ? "Deterministic Rule" : "AI Observation"}
                              </Badge>
                            </td>
                            <td className="px-3 py-3">
                              <Link
                                href={`/documents/${f.document_id}${f.source_page ? `?page=${f.source_page}` : ""}`}
                                className="inline-flex items-center gap-1 font-medium text-accent-muted hover:underline"
                              >
                                <span className="max-w-[160px] truncate">
                                  {docNameMap.get(f.document_id) || f.document_id.slice(0, 8)}
                                </span>
                                <ExternalLink className="h-3 w-3 shrink-0" />
                              </Link>
                              {f.source_page && (
                                <div className="font-mono text-[11px] text-text-muted">
                                  Page {f.source_page}
                                </div>
                              )}
                            </td>
                            <td className="px-3 py-3">
                              <Badge tone={statusTone(f.severity)}>{f.severity}</Badge>
                            </td>
                            <td className="px-3 py-3">
                              <Badge tone={statusTone(f.review_status)}>{f.review_status}</Badge>
                            </td>
                            <td className="max-w-md px-3 py-3">
                              <p className="text-text-primary">{f.explanation}</p>
                              {f.supporting_evidence && (
                                <pre className="mt-1.5 whitespace-pre-wrap rounded border border-border bg-canvas px-2 py-1 font-mono text-[10px] text-text-muted">
                                  {f.supporting_evidence}
                                </pre>
                              )}
                              {f.reviewer_notes && (
                                <p className="mt-1 text-[11px] text-text-secondary">
                                  <strong>Reviewer:</strong> {f.reviewer_notes}
                                </p>
                              )}
                            </td>
                            <td className="px-4 py-3 text-right">
                              {canReview ? (
                                <Button
                                  size="sm"
                                  variant="secondary"
                                  onClick={() => {
                                    setSelectedFinding(f);
                                    setNextStatus(
                                      f.review_status === "OPEN" ? "APPROVED" : f.review_status
                                    );
                                    setNotes(f.reviewer_notes || "");
                                  }}
                                >
                                  <CheckSquare className="h-3.5 w-3.5" /> Review
                                </Button>
                              ) : (
                                <span className="text-[11px] text-text-muted">Read-only</span>
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>

                  <div className="flex items-center justify-between border-t border-border px-4 py-2.5 text-xs text-text-secondary">
                    <span>
                      Total findings: <strong className="font-mono text-text-primary">{findingsQuery.data.total}</strong>
                    </span>
                    <div className="flex gap-2">
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={offset === 0}
                        onClick={() => setOffset(Math.max(0, offset - limit))}
                      >
                        Previous
                      </Button>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={offset + limit >= findingsQuery.data.total}
                        onClick={() => setOffset(offset + limit)}
                      >
                        Next
                      </Button>
                    </div>
                  </div>
                </>
              )}
            </Card>
          </>
        )}

        {tab === "rules" && (
          <Card className="overflow-hidden">
            {rulesQuery.isLoading ? (
              <div className="space-y-2 p-4">
                <Skeleton className="h-10 w-full" />
                <Skeleton className="h-10 w-full" />
              </div>
            ) : (
              <div className="divide-y divide-border">
                {(rulesQuery.data || []).map((rule) => (
                  <div
                    key={rule.id}
                    className="flex flex-wrap items-center justify-between gap-4 p-4 text-xs"
                  >
                    <div className="max-w-2xl">
                      <div className="flex items-center gap-2">
                        <span className="font-mono font-semibold text-text-primary">
                          {rule.rule_key}
                        </span>
                        <Badge tone={statusTone(rule.severity)}>{rule.severity}</Badge>
                        <Badge tone={rule.enabled ? "green" : "neutral"}>
                          {rule.enabled ? "Enabled" : "Disabled"}
                        </Badge>
                      </div>
                      <p className="mt-1 text-text-secondary">{rule.description}</p>
                      <pre className="mt-1 font-mono text-[10px] text-text-muted">
                        Parameters: {JSON.stringify(rule.parameters)}
                      </pre>
                    </div>
                    {canManageRules && (
                      <Button
                        size="sm"
                        variant="secondary"
                        onClick={() => void handleToggleRule(rule.rule_key, !rule.enabled)}
                      >
                        {rule.enabled ? "Disable Rule" : "Enable Rule"}
                      </Button>
                    )}
                  </div>
                ))}
              </div>
            )}
          </Card>
        )}
      </div>

      <Modal
        open={Boolean(selectedFinding)}
        title={`Review Finding: ${selectedFinding?.rule_key || ""}`}
        onClose={() => setSelectedFinding(null)}
      >
        <form onSubmit={handleReviewSubmit} className="space-y-3 text-xs">
          <p className="text-text-secondary">{selectedFinding?.explanation}</p>
          <div>
            <label className="mb-1 block font-medium text-text-secondary">Decision</label>
            <Select
              aria-label="Review status decision"
              value={nextStatus}
              onChange={(e) => setNextStatus(e.target.value)}
              className="w-full"
            >
              <option value="APPROVED">APPROVED (Confirmed issue)</option>
              <option value="REJECTED">REJECTED (False positive / N/A)</option>
              <option value="CORRECTED">CORRECTED (Resolved by documentation)</option>
              <option value="OPEN">OPEN</option>
            </Select>
          </div>
          <div>
            <label className="mb-1 block font-medium text-text-secondary">Reviewer Notes</label>
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              className="w-full rounded border border-border-strong bg-canvas p-2.5 text-xs text-text-primary focus:border-accent focus:outline-none"
              placeholder="Document QA review rationale..."
            />
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" size="sm" onClick={() => setSelectedFinding(null)}>
              Cancel
            </Button>
            <Button type="submit" size="sm" disabled={saving}>
              {saving ? "Saving..." : "Save Review Decision"}
            </Button>
          </div>
        </form>
      </Modal>
    </AppShell>
  );
}

export default function CompliancePage() {
  return (
    <ProtectedRoute>
      <ComplianceContent />
    </ProtectedRoute>
  );
}
