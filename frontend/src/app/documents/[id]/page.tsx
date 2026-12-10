"use client";

import React, { Suspense, useState } from "react";
import { useParams, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { AlertTriangle, FileText, Layers, ShieldAlert, Tags } from "lucide-react";
import { api, ApiError } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { AppShell } from "@/components/layout/AppShell";
import { PdfViewer } from "@/components/pdf/PdfViewer";
import {
  Badge,
  Button,
  Card,
  ErrorBanner,
  Skeleton,
  statusTone,
} from "@/components/ui/primitives";

type TabKey = "text" | "metadata" | "segments" | "findings";

function DocumentDetailInner() {
  const params = useParams<{ id: string }>();
  const searchParams = useSearchParams();
  const docId = params.id;
  const { activeWorkspace } = useAuth();
  const wsId = activeWorkspace?.workspace_id;

  const pageParam = Number(searchParams.get("page") || "1");
  const [selectedPage, setSelectedPage] = useState(
    Number.isFinite(pageParam) && pageParam > 0 ? pageParam : 1
  );
  const [activeTab, setActiveTab] = useState<TabKey>("text");

  const docQuery = useQuery({
    queryKey: ["doc", wsId, docId],
    queryFn: () => api.documents.get(docId),
    enabled: Boolean(wsId && docId),
  });
  const pagesQuery = useQuery({
    queryKey: ["doc-pages", wsId, docId],
    queryFn: () => api.documents.pages(docId),
    enabled: Boolean(wsId && docId),
  });
  const metaQuery = useQuery({
    queryKey: ["doc-meta", wsId, docId],
    queryFn: () => api.documents.metadata(docId),
    enabled: Boolean(wsId && docId),
  });
  const segsQuery = useQuery({
    queryKey: ["doc-segs", wsId, docId],
    queryFn: () => api.documents.segments(docId),
    enabled: Boolean(wsId && docId),
  });
  const chunksQuery = useQuery({
    queryKey: ["doc-chunks", wsId, docId],
    queryFn: () => api.documents.chunks(docId),
    enabled: Boolean(wsId && docId),
  });
  const findingsQuery = useQuery({
    queryKey: ["doc-findings", wsId, docId],
    queryFn: () => api.documents.findings(docId),
    enabled: Boolean(wsId && docId),
  });

  const doc = docQuery.data;

  return (
    <AppShell
      title={doc?.title || doc?.original_filename || "Document Inspector"}
      breadcrumbs={[
        { label: activeWorkspace?.workspace_name || "Workspace", href: "/" },
        { label: "Documents", href: "/documents" },
        { label: doc?.doc_identifier || doc?.original_filename || docId },
      ]}
    >
      {docQuery.error && (
        <ErrorBanner
          message={
            docQuery.error instanceof ApiError
              ? docQuery.error.message
              : "Failed to load document."
          }
          onRetry={() => void docQuery.refetch()}
        />
      )}

      {docQuery.isLoading || !doc ? (
        <Skeleton className="h-[640px] w-full" />
      ) : (
        <div className="space-y-4">
          {/* Header Provenance Strip */}
          <Card className="flex flex-wrap items-center justify-between gap-3 p-3.5 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <Badge tone={statusTone(doc.status)}>{doc.status}</Badge>
              <Badge tone={statusTone(doc.indexing_status)}>
                Index: {doc.indexing_status}
              </Badge>
              {doc.doc_type && <Badge tone="blue">{doc.doc_type}</Badge>}
              {doc.doc_identifier && (
                <span className="font-mono text-text-primary">{doc.doc_identifier}</span>
              )}
              {doc.revision_number && (
                <span className="font-mono text-text-muted">Rev {doc.revision_number}</span>
              )}
            </div>
            <div className="font-mono text-[11px] text-text-muted">
              SHA-256: {doc.sha256_hash.slice(0, 16)}… · {doc.page_count} pages ·{" "}
              {doc.segment_count} segments · {doc.finding_count} findings
            </div>
          </Card>

          {/* Split-Pane Inspector */}
          <div className="grid grid-cols-1 gap-4 lg:grid-cols-12">
            {/* Left: Protected PDF Viewer */}
            <div className="h-[680px] lg:col-span-6">
              <PdfViewer
                fileUrl={api.documents.fileUrl(doc.id, false)}
                downloadUrl={api.documents.fileUrl(doc.id, true)}
                initialPage={selectedPage}
                onPageChange={setSelectedPage}
              />
            </div>

            {/* Right: Tabbed Intelligence & Provenance */}
            <div className="flex h-[680px] flex-col rounded-md border border-border bg-surface lg:col-span-6">
              <div className="flex flex-wrap border-b border-border bg-surface-elevated px-2 pt-2">
                {(
                  [
                    { key: "text", label: "Extracted Text", icon: FileText },
                    { key: "metadata", label: "Metadata", icon: Tags },
                    { key: "segments", label: "Segments & Chunks", icon: Layers },
                    { key: "findings", label: "Findings", icon: ShieldAlert },
                  ] as const
                ).map((t) => {
                  const Icon = t.icon;
                  const active = activeTab === t.key;
                  return (
                    <button
                      key={t.key}
                      type="button"
                      onClick={() => setActiveTab(t.key)}
                      className={`mr-1 flex items-center gap-1.5 rounded-t px-3 py-2 text-xs font-medium transition-colors ${
                        active
                          ? "border border-b-0 border-border bg-surface text-text-primary"
                          : "text-text-secondary hover:text-text-primary"
                      }`}
                    >
                      <Icon className="h-3.5 w-3.5" />
                      {t.label}
                    </button>
                  );
                })}
              </div>

              <div className="flex-1 overflow-y-auto p-4 text-xs">
                {activeTab === "text" && (
                  <div className="space-y-3">
                    {(pagesQuery.data?.items || []).map((p) => (
                      <div
                        key={p.id}
                        className={`rounded border p-3 ${
                          p.page_number === selectedPage
                            ? "border-blue-500/50 bg-accent-soft/15"
                            : "border-border bg-canvas/70"
                        }`}
                      >
                        <div className="mb-2 flex flex-wrap items-center justify-between gap-2 border-b border-border pb-1.5">
                          <button
                            type="button"
                            onClick={() => setSelectedPage(p.page_number)}
                            className="font-mono font-semibold text-accent-muted hover:underline"
                          >
                            Page {p.page_number}
                          </button>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <Badge tone="neutral">Method: {p.extraction_method}</Badge>
                            {p.ocr_used && <Badge tone="blue">OCR Applied</Badge>}
                            <span className="font-mono text-[10px] text-text-muted">
                              Quality: {(p.quality_score ?? 0).toFixed(2)} · {p.word_count ?? 0} words
                            </span>
                          </div>
                        </div>
                        {(p.warnings || []).length > 0 && (
                          <div className="mb-2 rounded border border-amber-800/50 bg-amber-950/30 px-2.5 py-1 text-[11px] text-amber-200">
                            {p.warnings.join(" · ")}
                          </div>
                        )}
                        <pre className="whitespace-pre-wrap font-mono text-[11px] leading-relaxed text-text-secondary">
                          {p.extraction_method === "blank"
                            ? "[Blank Page]"
                            : p.extracted_text || "[No text extracted]"}
                        </pre>
                      </div>
                    ))}
                  </div>
                )}

                {activeTab === "metadata" && (
                  <div className="space-y-4">
                    {(metaQuery.data || []).map((m) => (
                      <div key={m.id} className="space-y-3 rounded border border-border bg-canvas/70 p-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <Badge tone="blue">{m.doc_type || "unknown"}</Badge>
                          <Badge tone={statusTone(m.validation_status)}>
                            {m.validation_status}
                          </Badge>
                        </div>
                        {(m.validation_errors || []).length > 0 && (
                          <div className="rounded border border-amber-700/60 bg-amber-950/40 p-2 text-[11px] text-amber-200">
                            <div className="flex items-center gap-1 font-semibold">
                              <AlertTriangle className="h-3.5 w-3.5" /> Validation &amp; Conflict Notes
                            </div>
                            <ul className="mt-1 list-disc pl-4 font-mono text-[10px]">
                              {m.validation_errors.map((errMsg, idx) => (
                                <li key={idx}>{errMsg}</li>
                              ))}
                            </ul>
                          </div>
                        )}
                        <dl className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                          {[
                            ["Title", m.title],
                            ["Identifier", m.doc_identifier],
                            ["Organization", m.organization],
                            ["Vendor", m.vendor_name],
                            ["Manufacturer", m.manufacturer],
                            ["Revision", m.revision_number],
                            ["Effective Date", m.effective_date],
                            ["Expiration Date", m.expiration_date],
                            ["Review Date", m.review_date],
                            ["Approval", m.approval_info],
                          ].map(([k, v]) => (
                            <div key={String(k)} className="rounded border border-border/70 bg-surface p-2">
                              <dt className="text-[10px] uppercase tracking-wider text-text-muted">
                                {k}
                              </dt>
                              <dd className="mt-0.5 font-mono text-xs text-text-primary">
                                {v || <span className="text-text-muted">Missing</span>}
                              </dd>
                            </div>
                          ))}
                        </dl>
                      </div>
                    ))}
                  </div>
                )}

                {activeTab === "segments" && (
                  <div className="space-y-4">
                    <div>
                      <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                        Logical Segments ({segsQuery.data?.length || 0})
                      </h3>
                      <div className="space-y-2">
                        {(segsQuery.data || []).map((seg) => (
                          <div key={seg.id} className="rounded border border-border bg-canvas/70 p-2.5">
                            <div className="flex items-center justify-between">
                              <div className="flex items-center gap-2">
                                <span className="font-mono font-semibold text-text-primary">
                                  Segment #{seg.segment_index + 1}
                                </span>
                                <Badge tone="blue">{seg.doc_type}</Badge>
                              </div>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => setSelectedPage(seg.start_page)}
                              >
                                Pages {seg.start_page}–{seg.end_page}
                              </Button>
                            </div>
                            <div className="mt-1 font-mono text-[11px] text-text-muted">
                              Confidence: {(seg.classification_confidence * 100).toFixed(0)}% · ID:{" "}
                              {seg.id}
                            </div>
                          </div>
                        ))}
                      </div>
                    </div>

                    <div>
                      <h3 className="mb-2 text-[11px] font-semibold uppercase tracking-wider text-text-muted">
                        Indexed Vector Chunks ({chunksQuery.data?.total || 0})
                      </h3>
                      <div className="space-y-2">
                        {(chunksQuery.data?.items || []).map((ch) => (
                          <div key={ch.id} className="rounded border border-border bg-canvas/70 p-2.5">
                            <div className="mb-1 flex items-center justify-between">
                              <span className="font-mono text-[11px] text-accent-muted">
                                Chunk #{ch.chunk_index} ({ch.token_count} tok)
                              </span>
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => setSelectedPage(ch.start_page)}
                              >
                                p. {ch.page_numbers.join(", ")}
                              </Button>
                            </div>
                            <p className="line-clamp-3 font-mono text-[11px] text-text-secondary">
                              {ch.chunk_text}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                )}

                {activeTab === "findings" && (
                  <div className="space-y-2.5">
                    {(findingsQuery.data?.items || []).length === 0 ? (
                      <p className="text-text-muted">
                        No deterministic compliance findings recorded for this document.
                      </p>
                    ) : (
                      (findingsQuery.data?.items || []).map((f) => (
                        <div key={f.id} className="rounded border border-border bg-canvas/70 p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-1.5">
                              <Badge tone={statusTone(f.severity)}>{f.severity}</Badge>
                              <Badge tone={statusTone(f.review_status)}>{f.review_status}</Badge>
                              <span className="font-mono font-medium text-text-primary">
                                {f.rule_key}
                              </span>
                            </div>
                            {f.source_page && (
                              <Button
                                size="sm"
                                variant="ghost"
                                onClick={() => setSelectedPage(f.source_page!)}
                              >
                                Page {f.source_page}
                              </Button>
                            )}
                          </div>
                          <p className="mt-1.5 text-text-secondary">{f.explanation}</p>
                          {f.supporting_evidence && (
                            <pre className="mt-2 whitespace-pre-wrap rounded border border-border bg-surface p-2 font-mono text-[10px] text-text-muted">
                              {f.supporting_evidence}
                            </pre>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      )}
    </AppShell>
  );
}

export default function DocumentDetailPage() {
  return (
    <ProtectedRoute>
      <Suspense fallback={<div className="min-h-screen bg-canvas p-6" />}>
        <DocumentDetailInner />
      </Suspense>
    </ProtectedRoute>
  );
}
