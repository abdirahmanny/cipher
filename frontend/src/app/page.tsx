"use client";

import React from "react";
import Link from "next/link";
import { useQuery } from "@tanstack/react-query";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import {
  Activity,
  AlertTriangle,
  Database,
  FileCheck2,
  FileText,
  Search,
  ShieldAlert,
  Upload,
} from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { isPublicLiveMode } from "@/lib/demo-data";
import { DemoOverviewView } from "@/components/demo/DemoOverviewView";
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

const SEVERITY_COLORS: Record<string, string> = {
  critical: "#ef4444",
  high: "#f97316",
  medium: "#eab308",
  low: "#3b82f6",
};

function DashboardContent() {
  const { activeWorkspace, hasPermission } = useAuth();
  const wsId = activeWorkspace?.workspace_id;

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: ["dashboard", wsId],
    queryFn: () => api.workspaces.dashboard(wsId!),
    enabled: Boolean(wsId),
  });

  const docStatusData = data
    ? Object.entries(data.status_distribution).map(([name, value]) => ({ name, value }))
    : [];
  const severityData = data
    ? Object.entries(data.compliance_severity_distribution).map(([name, value]) => ({
        name,
        value,
      }))
    : [];

  return (
    <AppShell
      title="Operational Overview"
      breadcrumbs={[{ label: activeWorkspace?.workspace_name || "Workspace" }, { label: "Overview" }]}
      actions={
        <div className="flex items-center gap-2">
          {hasPermission("document:upload") && (
            <Link href="/documents?upload=1">
              <Button size="sm" variant="secondary">
                <Upload className="h-3.5 w-3.5" />
                Upload PDF
              </Button>
            </Link>
          )}
          <Link href="/intelligence">
            <Button size="sm">
              <Search className="h-3.5 w-3.5" />
              Query Workspace
            </Button>
          </Link>
        </div>
      }
    >
      {error && (
        <ErrorBanner
          className="mb-4"
          message={error instanceof ApiError ? error.message : "Failed to load dashboard metrics."}
          onRetry={() => void refetch()}
        />
      )}

      {isLoading || !data ? (
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {Array.from({ length: 4 }).map((_, i) => (
            <Card key={i} className="p-4">
              <Skeleton className="h-4 w-24" />
              <Skeleton className="mt-3 h-8 w-16" />
            </Card>
          ))}
        </div>
      ) : (
        <div className="space-y-6">
          {/* Operational Summary Strip */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border bg-surface/60 px-4 py-2.5 text-xs text-text-secondary">
            <div className="flex items-center gap-2">
              <Badge tone="blue">{data.role.toUpperCase()}</Badge>
              <span>
                Active Workspace: <strong className="text-text-primary">{data.workspace_name}</strong>{" "}
                <span className="font-mono text-text-muted">({data.workspace_slug})</span>
              </span>
            </div>
            <span className="text-[11px] text-text-muted">
              Real-time PostgreSQL workspace aggregates · Non-authoritative review tool
            </span>
          </div>

          {/* KPI Grid */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
            <Card className="p-4">
              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>Total Documents</span>
                <FileText className="h-4 w-4 text-accent-muted" />
              </div>
              <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-text-primary">
                {data.total_documents}
              </div>
              <div className="mt-1 text-[11px] text-text-muted">
                {data.total_segments} logical document segments
              </div>
            </Card>

            <Card className="p-4">
              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>Processed &amp; Indexed</span>
                <Database className="h-4 w-4 text-emerald-400" />
              </div>
              <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-text-primary">
                {data.indexed_documents}{" "}
                <span className="text-sm font-normal text-text-muted">
                  / {data.processed_documents} processed
                </span>
              </div>
              <div className="mt-1 text-[11px] text-text-muted">
                Searchable in vector + FTS store
              </div>
            </Card>

            <Card className="p-4">
              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>Needs Attention</span>
                <AlertTriangle className="h-4 w-4 text-amber-400" />
              </div>
              <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-text-primary">
                {data.needs_attention_documents}
              </div>
              <div className="mt-1 text-[11px] text-text-muted">
                Review flags or pipeline failures
              </div>
            </Card>

            <Card className="p-4">
              <div className="flex items-center justify-between text-xs text-text-secondary">
                <span>Open Compliance Findings</span>
                <ShieldAlert className="h-4 w-4 text-red-400" />
              </div>
              <div className="mt-2 font-mono text-2xl font-semibold tabular-nums text-text-primary">
                {data.open_findings}{" "}
                <span className="text-sm font-normal text-red-400">
                  ({data.high_severity_findings} high/critical)
                </span>
              </div>
              <div className="mt-1 text-[11px] text-text-muted">
                Deterministic rule queue awaiting review
              </div>
            </Card>
          </div>

          {data.total_documents === 0 ? (
            <EmptyState
              title="No documents ingested in this workspace"
              description="Upload synthetic pharmaceutical/regulatory PDFs to trigger OCR extraction, segment splitting, deterministic compliance rules, and vector indexing."
              action={
                hasPermission("document:upload") ? (
                  <Link href="/documents">
                    <Button size="sm">
                      <Upload className="h-3.5 w-3.5" /> Go to Document Library
                    </Button>
                  </Link>
                ) : undefined
              }
            />
          ) : (
            <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
              <Card className="p-4">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Document Processing Distribution
                  </h2>
                  <FileCheck2 className="h-4 w-4 text-text-muted" />
                </div>
                <div className="h-56">
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={docStatusData}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#222b3a" />
                      <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                      <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                      <Tooltip
                        cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
                        contentStyle={{
                          backgroundColor: "#11161d",
                          borderColor: "#2e3a4e",
                          fontSize: "12px",
                          color: "#e6edf7",
                        }}
                      />
                      <Bar dataKey="value" fill="#3b82f6" radius={[3, 3, 0, 0]} isAnimationActive={false} />
                    </BarChart>
                  </ResponsiveContainer>
                </div>
              </Card>

              <Card className="p-4">
                <div className="mb-3 flex items-center justify-between">
                  <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                    Compliance Severity Distribution
                  </h2>
                  <ShieldAlert className="h-4 w-4 text-text-muted" />
                </div>
                {severityData.length === 0 ? (
                  <div className="flex h-56 items-center justify-center text-xs text-text-muted">
                    No compliance findings recorded yet.
                  </div>
                ) : (
                  <div className="h-56">
                    <ResponsiveContainer width="100%" height="100%">
                      <BarChart data={severityData}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#222b3a" />
                        <XAxis dataKey="name" stroke="#94a3b8" fontSize={11} />
                        <YAxis stroke="#94a3b8" fontSize={11} allowDecimals={false} />
                        <Tooltip
                          cursor={{ fill: "rgba(59, 130, 246, 0.08)" }}
                          contentStyle={{
                            backgroundColor: "#11161d",
                            borderColor: "#2e3a4e",
                            fontSize: "12px",
                            color: "#e6edf7",
                          }}
                        />
                        <Bar dataKey="value" radius={[3, 3, 0, 0]} isAnimationActive={false}>
                          {severityData.map((entry) => (
                            <Cell
                              key={entry.name}
                              fill={SEVERITY_COLORS[entry.name.toLowerCase()] || "#60a5fa"}
                            />
                          ))}
                        </Bar>
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                )}
              </Card>
            </div>
          )}

          {/* Activity Feeds */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
            <Card className="p-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                  Recent Processing Jobs
                </h2>
                <Activity className="h-4 w-4 text-text-muted" />
              </div>
              {data.recent_jobs.length === 0 ? (
                <p className="text-xs text-text-muted">No recent pipeline jobs.</p>
              ) : (
                <div className="divide-y divide-border">
                  {data.recent_jobs.map((j) => (
                    <div key={j.job_id} className="flex items-center justify-between gap-3 py-2 text-xs">
                      <div className="min-w-0">
                        <Link
                          href={`/documents/${j.document_id}`}
                          className="block truncate font-medium text-text-primary hover:text-accent-muted"
                        >
                          {j.filename || j.document_id}
                        </Link>
                        <div className="font-mono text-[11px] text-text-muted">
                          Stage: {j.stage}
                        </div>
                      </div>
                      <Badge tone={statusTone(j.status)}>{j.status}</Badge>
                    </div>
                  ))}
                </div>
              )}
            </Card>

            <Card className="p-4">
              <div className="mb-3 flex items-center justify-between">
                <h2 className="text-xs font-semibold uppercase tracking-wider text-text-secondary">
                  Recent Intelligence Queries
                </h2>
                <Search className="h-4 w-4 text-text-muted" />
              </div>
              {data.recent_queries.length === 0 ? (
                <p className="text-xs text-text-muted">No intelligence queries submitted yet.</p>
              ) : (
                <div className="divide-y divide-border">
                  {data.recent_queries.map((q) => (
                    <div key={q.query_id} className="flex items-center justify-between gap-3 py-2 text-xs">
                      <Link
                        href={`/intelligence?queryId=${q.query_id}`}
                        className="min-w-0 flex-1 truncate font-medium text-text-primary hover:text-accent-muted"
                      >
                        {q.question}
                      </Link>
                      <div className="flex shrink-0 items-center gap-1.5">
                        <Badge tone="neutral">{q.strategy}</Badge>
                        <Badge tone={statusTone(q.answer_status)}>{q.answer_status}</Badge>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </Card>
          </div>
        </div>
      )}
    </AppShell>
  );
}

export default function HomePage() {
  if (isPublicLiveMode()) {
    return <DemoOverviewView />;
  }
  return (
    <ProtectedRoute>
      <DashboardContent />
    </ProtectedRoute>
  );
}
