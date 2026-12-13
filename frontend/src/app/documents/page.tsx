"use client";

import React, { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  CheckCircle2,
  Database,
  Eye,
  FileUp,
  RefreshCw,
  Search,
  Trash2,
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
  Input,
  Modal,
  Select,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";
import type { DocumentRead, DocumentUploadItemResult } from "@/types/api";

const MAX_MB = 25;

function DocumentsContent() {
  const { activeWorkspace, hasPermission } = useAuth();
  const wsId = activeWorkspace?.workspace_id;
  const queryClient = useQueryClient();
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [docTypeFilter, setDocTypeFilter] = useState("");
  const [complianceFilter, setComplianceFilter] = useState("");
  const [sortBy, setSortBy] = useState("created_at");
  const [sortDir, setSortDir] = useState("desc");
  const [offset, setOffset] = useState(0);
  const limit = 15;

  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadNotice, setUploadNotice] = useState<{
    error?: string;
    items?: DocumentUploadItemResult[];
  } | null>(null);
  const [activeJobIds, setActiveJobIds] = useState<string[]>([]);
  const [deleteTarget, setDeleteTarget] = useState<DocumentRead | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);

  useEffect(() => {
    setOffset(0);
    setActiveJobIds([]);
    setDeleteTarget(null);
    setUploadNotice(null);
    setActionError(null);
  }, [wsId]);

  const canUpload = hasPermission("document:upload");
  const canProcess = hasPermission("document:process");
  const canDelete = hasPermission("document:delete");

  const { data, isLoading, error, refetch } = useQuery({
    queryKey: [
      "documents",
      wsId,
      search,
      statusFilter,
      docTypeFilter,
      complianceFilter,
      sortBy,
      sortDir,
      offset,
    ],
    queryFn: () =>
      api.documents.list({
        search: search.trim() || undefined,
        status: statusFilter || undefined,
        doc_type: docTypeFilter || undefined,
        compliance_status: complianceFilter || undefined,
        sort_by: sortBy,
        sort_dir: sortDir,
        limit,
        offset,
      }),
    enabled: Boolean(wsId),
    refetchInterval: activeJobIds.length > 0 ? 1500 : false,
  });

  // Poll active jobs accurately by stage instead of fabricated percentages
  const jobsQuery = useQuery({
    queryKey: ["active-jobs", wsId, activeJobIds],
    queryFn: async () => {
      const results = await Promise.all(activeJobIds.map((id) => api.jobs.get(id)));
      const stillActive = results
        .filter((j) => j.status === "QUEUED" || j.status === "RUNNING")
        .map((j) => j.id);
      if (stillActive.length !== activeJobIds.length) {
        setActiveJobIds(stillActive);
        void queryClient.invalidateQueries({ queryKey: ["documents", wsId] });
        void queryClient.invalidateQueries({ queryKey: ["dashboard", wsId] });
      }
      return results;
    },
    enabled: Boolean(wsId) && activeJobIds.length > 0,
    refetchInterval: 1500,
  });

  const handleFiles = async (fileList: FileList | File[]) => {
    const files = Array.from(fileList);
    if (files.length === 0) return;
    setUploadNotice(null);
    setActionError(null);

    for (const f of files) {
      if (!f.name.toLowerCase().endsWith(".pdf")) {
        setUploadNotice({ error: `Unsupported file '${f.name}'. Only PDF files are accepted.` });
        return;
      }
      if (f.size > MAX_MB * 1024 * 1024) {
        setUploadNotice({ error: `File '${f.name}' exceeds the ${MAX_MB} MB limit.` });
        return;
      }
    }

    setUploading(true);
    try {
      const res = await api.documents.upload(files);
      setUploadNotice({ items: res.results });
      const newJobs = res.results
        .map((r) => r.job_id)
        .filter((id): id is string => Boolean(id));
      if (newJobs.length > 0) {
        setActiveJobIds((prev) => Array.from(new Set([...prev, ...newJobs])));
      }
      await queryClient.invalidateQueries({ queryKey: ["documents", wsId] });
    } catch (err) {
      setUploadNotice({
        error: err instanceof ApiError ? err.message : "Upload failed.",
      });
    } finally {
      setUploading(false);
    }
  };

  const handleReprocess = async (docId: string) => {
    setActionError(null);
    try {
      const job = await api.documents.reprocess(docId);
      setActiveJobIds((prev) => Array.from(new Set([...prev, job.id])));
      await refetch();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Failed to queue reprocessing.");
    }
  };

  const handleIndex = async (docId: string) => {
    setActionError(null);
    try {
      const job = await api.documents.index(docId, true);
      setActiveJobIds((prev) => Array.from(new Set([...prev, job.id])));
      await refetch();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Failed to queue indexing.");
    }
  };

  const handleDeleteConfirm = async () => {
    if (!deleteTarget) return;
    setActionError(null);
    try {
      await api.documents.delete(deleteTarget.id);
      setDeleteTarget(null);
      await queryClient.invalidateQueries({ queryKey: ["documents", wsId] });
      await queryClient.invalidateQueries({ queryKey: ["dashboard", wsId] });
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Failed to delete document.");
      setDeleteTarget(null);
    }
  };

  return (
    <AppShell
      title="Document Library"
      breadcrumbs={[{ label: activeWorkspace?.workspace_name || "Workspace", href: "/" }, { label: "Documents" }]}
    >
      <div className="space-y-4">
        {canUpload && (
          <Card
            className={`border-dashed p-5 transition-colors ${
              dragActive ? "border-accent bg-accent-soft/20" : "border-border-strong bg-surface/70"
            }`}
          >
            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={(e) => {
                e.preventDefault();
                setDragActive(false);
                if (e.dataTransfer.files) void handleFiles(e.dataTransfer.files);
              }}
              className="flex flex-col items-center justify-between gap-3 sm:flex-row"
            >
              <div className="flex items-center gap-3">
                <div className="flex h-10 w-10 items-center justify-center rounded border border-border-strong bg-canvas text-accent-muted">
                  <FileUp className="h-5 w-5" />
                </div>
                <div>
                  <div className="text-sm font-medium text-text-primary">
                    Upload Regulatory &amp; Quality PDFs
                  </div>
                  <div className="text-xs text-text-secondary">
                    Drag and drop PDF files here (max {MAX_MB} MB each). SHA-256 deduplicated per workspace.
                  </div>
                </div>
              </div>
              <div className="flex items-center gap-2">
                <input
                  ref={fileInputRef}
                  type="file"
                  multiple
                  accept=".pdf,application/pdf"
                  className="hidden"
                  onChange={(e) => {
                    if (e.target.files) void handleFiles(e.target.files);
                    e.target.value = "";
                  }}
                />
                <Button
                  size="sm"
                  disabled={uploading}
                  onClick={() => fileInputRef.current?.click()}
                >
                  {uploading ? "Uploading..." : "Select PDF Files"}
                </Button>
              </div>
            </div>

            {uploadNotice?.error && (
              <div className="mt-3 rounded border border-red-800 bg-red-950/60 px-3 py-2 text-xs text-red-200">
                {uploadNotice.error}
              </div>
            )}
            {uploadNotice?.items && (
              <div className="mt-3 space-y-1">
                {uploadNotice.items.map((it, idx) => (
                  <div
                    key={`${it.filename}-${idx}`}
                    className="flex items-center justify-between rounded border border-border bg-canvas px-3 py-1.5 text-xs"
                  >
                    <span className="truncate font-mono">{it.filename}</span>
                    <div className="flex items-center gap-2">
                      <Badge tone={it.status === "queued" ? "green" : it.status === "duplicate" ? "amber" : "red"}>
                        {it.status}
                      </Badge>
                      {it.error && <span className="text-text-muted">{it.error}</span>}
                    </div>
                  </div>
                ))}
              </div>
            )}
          </Card>
        )}

        {/* Active Stage-Based Pipeline Tracking */}
        {jobsQuery.data && jobsQuery.data.length > 0 && (
          <Card className="border-blue-500/30 bg-accent-soft/20 p-3">
            <div className="mb-2 text-xs font-semibold text-accent-muted">
              Active Background Pipeline Jobs
            </div>
            <div className="grid gap-2 sm:grid-cols-2">
              {jobsQuery.data.map((j) => (
                <div
                  key={j.id}
                  className="flex items-center justify-between rounded border border-border bg-canvas px-3 py-2 text-xs"
                >
                  <span className="font-mono text-[11px] text-text-secondary">
                    Stage: <strong className="text-text-primary">{j.stage}</strong>
                  </span>
                  <Badge tone={statusTone(j.status)}>{j.status}</Badge>
                </div>
              ))}
            </div>
          </Card>
        )}

        {actionError && <ErrorBanner message={actionError} />}
        {error && (
          <ErrorBanner
            message={error instanceof ApiError ? error.message : "Failed to load documents."}
            onRetry={() => void refetch()}
          />
        )}

        {/* Filters & Sorting */}
        <Card className="p-3">
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-6">
            <div className="relative md:col-span-2">
              <Search className="absolute left-2.5 top-2.5 h-4 w-4 text-text-muted" />
              <Input
                value={search}
                onChange={(e) => {
                  setSearch(e.target.value);
                  setOffset(0);
                }}
                placeholder="Search title, ID, org, or filename..."
                className="pl-8"
              />
            </div>
            <Select
              aria-label="Filter by processing status"
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">All Statuses</option>
              <option value="PROCESSED">Processed</option>
              <option value="NEEDS_REVIEW">Needs Review</option>
              <option value="QUEUED">Queued</option>
              <option value="FAILED">Failed</option>
            </Select>
            <Select
              aria-label="Filter by document type"
              value={docTypeFilter}
              onChange={(e) => {
                setDocTypeFilter(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">All Types</option>
              <option value="certificate_of_analysis">Certificate of Analysis</option>
              <option value="supplier_data_form">Supplier Data Form</option>
              <option value="vendor_certificate">Vendor Certificate</option>
              <option value="compliance_form">Compliance Form</option>
              <option value="manufacturing_record">Manufacturing Record</option>
            </Select>
            <Select
              aria-label="Filter by compliance status"
              value={complianceFilter}
              onChange={(e) => {
                setComplianceFilter(e.target.value);
                setOffset(0);
              }}
            >
              <option value="">All Compliance</option>
              <option value="open_findings">Has Open Findings</option>
              <option value="high_severity">High / Critical Open</option>
              <option value="clean">No Open Findings</option>
            </Select>
            <Select
              aria-label="Sort documents"
              value={`${sortBy}:${sortDir}`}
              onChange={(e) => {
                const [col, dir] = e.target.value.split(":");
                setSortBy(col);
                setSortDir(dir);
                setOffset(0);
              }}
            >
              <option value="created_at:desc">Newest First</option>
              <option value="created_at:asc">Oldest First</option>
              <option value="filename:asc">Filename (A-Z)</option>
              <option value="status:asc">Status</option>
            </Select>
          </div>
        </Card>

        {/* Table */}
        <Card className="overflow-hidden">
          {isLoading ? (
            <div className="space-y-3 p-4">
              {Array.from({ length: 5 }).map((_, i) => (
                <Skeleton key={i} className="h-10 w-full" />
              ))}
            </div>
          ) : !data || data.items.length === 0 ? (
            <div className="p-6">
              <EmptyState
                title="No matching documents found"
                description="Try clearing search filters or upload a synthetic PDF document to begin processing."
              />
            </div>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="border-b border-border bg-surface-elevated text-[11px] uppercase tracking-wider text-text-muted">
                    <tr>
                      <th className="px-4 py-3 font-medium">Document</th>
                      <th className="px-3 py-3 font-medium">Type</th>
                      <th className="px-3 py-3 font-medium">ID / Rev</th>
                      <th className="px-3 py-3 font-medium">Processing</th>
                      <th className="px-3 py-3 font-medium">Indexing</th>
                      <th className="px-3 py-3 font-medium">Compliance</th>
                      <th className="px-3 py-3 font-medium">Uploaded</th>
                      <th className="px-4 py-3 text-right font-medium">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {data.items.map((doc) => (
                      <tr key={doc.id} className="hover:bg-surface-elevated/50">
                        <td className="px-4 py-3">
                          <Link
                            href={`/documents/${doc.id}`}
                            className="font-medium text-text-primary hover:text-accent-muted"
                          >
                            {doc.title || doc.original_filename}
                          </Link>
                          <div className="font-mono text-[11px] text-text-muted">
                            {doc.original_filename} · {doc.page_count}p
                          </div>
                        </td>
                        <td className="px-3 py-3 font-mono text-[11px] text-text-secondary">
                          {doc.doc_type || "—"}
                        </td>
                        <td className="px-3 py-3 font-mono text-[11px] text-text-secondary">
                          <div>{doc.doc_identifier || "—"}</div>
                          {doc.revision_number && (
                            <div className="text-text-muted">Rev {doc.revision_number}</div>
                          )}
                        </td>
                        <td className="px-3 py-3">
                          <Badge tone={statusTone(doc.status)}>{doc.status}</Badge>
                          {doc.error_message && (
                            <div className="mt-1 max-w-[160px] truncate text-[10px] text-red-400" title={doc.error_message}>
                              {doc.error_message}
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-3">
                          <Badge tone={statusTone(doc.indexing_status)}>{doc.indexing_status}</Badge>
                        </td>
                        <td className="px-3 py-3">
                          {doc.open_finding_count === 0 ? (
                            <Badge tone="green">
                              <CheckCircle2 className="h-3 w-3" /> Clean
                            </Badge>
                          ) : (
                            <Badge tone={doc.high_severity_finding_count > 0 ? "red" : "amber"}>
                              {doc.open_finding_count} open
                            </Badge>
                          )}
                        </td>
                        <td className="px-3 py-3 font-mono text-[11px] text-text-muted">
                          {new Date(doc.created_at).toLocaleDateString()}
                        </td>
                        <td className="px-4 py-3 text-right">
                          <div className="flex items-center justify-end gap-1">
                            <Link href={`/documents/${doc.id}`}>
                              <Button size="sm" variant="secondary" title="Inspect Document">
                                <Eye className="h-3.5 w-3.5" />
                              </Button>
                            </Link>
                            {canProcess && (
                              <>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => void handleReprocess(doc.id)}
                                  title="Reprocess Document"
                                >
                                  <RefreshCw className="h-3.5 w-3.5" />
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => void handleIndex(doc.id)}
                                  title="Re-Index Vector & FTS"
                                >
                                  <Database className="h-3.5 w-3.5" />
                                </Button>
                              </>
                            )}
                            {canDelete && (
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => setDeleteTarget(doc)}
                                title="Delete Document"
                                className="hover:text-red-300"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </Button>
                            )}
                          </div>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div className="flex items-center justify-between border-t border-border px-4 py-2.5 text-xs text-text-secondary">
                <span>
                  Showing {offset + 1}–{Math.min(offset + data.items.length, data.total)} of{" "}
                  <strong className="font-mono text-text-primary">{data.total}</strong>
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
                    disabled={offset + limit >= data.total}
                    onClick={() => setOffset(offset + limit)}
                  >
                    Next
                  </Button>
                </div>
              </div>
            </>
          )}
        </Card>
      </div>

      <Modal
        open={Boolean(deleteTarget)}
        title="Confirm Document Deletion"
        onClose={() => setDeleteTarget(null)}
      >
        <p className="text-xs text-text-secondary">
          Permanently delete{" "}
          <strong className="text-text-primary">{deleteTarget?.original_filename}</strong>, its extracted pages, metadata, compliance findings, vector chunks, and stored PDF file? This action is recorded in the workspace audit log.
        </p>
        <div className="mt-4 flex justify-end gap-2">
          <Button variant="ghost" size="sm" onClick={() => setDeleteTarget(null)}>
            Cancel
          </Button>
          <Button variant="danger" size="sm" onClick={() => void handleDeleteConfirm()}>
            Delete Permanently
          </Button>
        </div>
      </Modal>
    </AppShell>
  );
}

export default function DocumentsPage() {
  return (
    <ProtectedRoute>
      <DocumentsContent />
    </ProtectedRoute>
  );
}
