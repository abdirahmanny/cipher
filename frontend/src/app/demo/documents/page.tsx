"use client";

import React, { Suspense, useEffect, useMemo, useState } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import {
  FileText,
  Info,
  Layers,
  ScanText,
  Search,
  ShieldAlert,
  Tag,
} from "lucide-react";
import { DemoShell } from "@/components/demo/DemoShell";
import { PdfViewer } from "@/components/pdf/PdfViewer";
import {
  Badge,
  EmptyState,
  ErrorBanner,
  Input,
  Select,
  Skeleton,
  cn,
  statusTone,
} from "@/components/ui/primitives";
import { demoData } from "@/lib/demo-data";
import type { DemoDocumentItem } from "@/types/demo";

type DetailTab = "pages" | "metadata" | "chunks" | "compliance";

function DemoDocumentsInner() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const docParam = searchParams.get("doc");
  const pageParamRaw = Number(searchParams.get("page") || "1");
  const targetPage = Number.isFinite(pageParamRaw) && pageParamRaw > 0 ? pageParamRaw : 1;

  const docsQuery = useQuery({
    queryKey: ["demo-documents"],
    queryFn: () => demoData.documents(),
  });

  const [search, setSearch] = useState("");
  const [docTypeFilter, setDocTypeFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [selectedId, setSelectedId] = useState<string>("");
  const [activeTab, setActiveTab] = useState<DetailTab>("pages");
  const [viewerPage, setViewerPage] = useState<number>(targetPage);

  const items = useMemo(() => docsQuery.data?.items || [], [docsQuery.data]);

  const docTypes = useMemo(() => {
    const set = new Set<string>();
    for (const d of items) {
      if (d.doc_type) set.add(d.doc_type);
    }
    return Array.from(set).sort();
  }, [items]);

  const filtered = useMemo(() => {
    const q = search.trim().toLowerCase();
    return items.filter((d) => {
      if (docTypeFilter && d.doc_type !== docTypeFilter) return false;
      if (statusFilter && d.status !== statusFilter) return false;
      if (!q) return true;
      return (
        d.filename.toLowerCase().includes(q) ||
        (d.title || "").toLowerCase().includes(q) ||
        (d.doc_identifier || "").toLowerCase().includes(q) ||
        (d.organization || "").toLowerCase().includes(q)
      );
    });
  }, [items, search, docTypeFilter, statusFilter]);

  useEffect(() => {
    if (items.length === 0) return;
    if (docParam && items.some((d) => d.id === docParam)) {
      setSelectedId(docParam);
      setViewerPage(targetPage);
      return;
    }
    if (!selectedId || !items.some((d) => d.id === selectedId)) {
      setSelectedId(items[0].id);
      setViewerPage(1);
    }
  }, [items, docParam, targetPage, selectedId]);

  const activeDoc: DemoDocumentItem | null = useMemo(
    () => items.find((d) => d.id === selectedId) || filtered[0] || null,
    [items, filtered, selectedId]
  );

  const activePageData = useMemo(() => {
    if (!activeDoc || activeDoc.pages.length === 0) return null;
    return activeDoc.pages.find((p) => p.page_number === viewerPage) || activeDoc.pages[0];
  }, [activeDoc, viewerPage]);

  const selectDoc = (doc: DemoDocumentItem) => {
    setSelectedId(doc.id);
    setViewerPage(1);
    router.replace(`/demo/documents?doc=${encodeURIComponent(doc.id)}&page=1`, { scroll: false });
  };

  return (
    <DemoShell
      title="Documents"
      subtitle="Synthetic document library, OCR telemetry, metadata provenance, and PDF preview."
    >
      <div className="space-y-4">
        {/* Compact Search & Filter Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2.5 rounded-lg border border-border bg-surface p-3">
          <div className="relative min-w-[200px] flex-1">
            <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-text-muted" />
            <Input
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              placeholder="Search identifier, filename, or organization..."
              className="pl-8 text-xs"
            />
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Select
              value={docTypeFilter}
              onChange={(e) => setDocTypeFilter(e.target.value)}
              className="text-xs"
              aria-label="Filter by document type"
            >
              <option value="">All types</option>
              {docTypes.map((t) => (
                <option key={t} value={t}>
                  {t.replace(/_/g, " ")}
                </option>
              ))}
            </Select>
            <Select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value)}
              className="text-xs"
              aria-label="Filter by status"
            >
              <option value="">All statuses</option>
              <option value="PROCESSED">PROCESSED</option>
              <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
            </Select>
            <span className="hidden items-center gap-1.5 text-[11px] text-text-muted md:inline-flex">
              <Info className="h-3.5 w-3.5 text-accent-muted" />
              Uploads &amp; OCR run in local Cipher Core
            </span>
          </div>
        </div>

        {docsQuery.isError && (
          <ErrorBanner
            message={
              docsQuery.error instanceof Error
                ? docsQuery.error.message
                : "Failed to load showcase documents."
            }
          />
        )}

        {/* 3-Column Master-Detail Workbench on Desktop */}
        <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
          {/* Document Library Rail */}
          <div className="min-w-0 xl:col-span-3">
            {docsQuery.isLoading ? (
              <Skeleton className="h-[540px] w-full" />
            ) : filtered.length === 0 ? (
              <EmptyState
                title="No matching documents"
                description="Clear search or filters to inspect all 9 synthetic PDFs."
              />
            ) : (
              <div className="divide-y divide-border overflow-hidden rounded-lg border border-border bg-surface">
                {filtered.map((doc) => {
                  const selected = activeDoc?.id === doc.id;
                  return (
                    <button
                      key={doc.id}
                      type="button"
                      onClick={() => selectDoc(doc)}
                      className={cn(
                        "relative w-full px-3.5 py-3 text-left transition-colors duration-150",
                        selected ? "bg-violet-500/10" : "hover:bg-surface-elevated"
                      )}
                    >
                      {selected && (
                        <span
                          aria-hidden="true"
                          className="absolute inset-y-2 left-0 w-0.5 rounded-full bg-accent-vibrant"
                        />
                      )}
                      <div className="flex items-start justify-between gap-2">
                        <span className="truncate text-xs font-medium text-text-primary">
                          {doc.title || doc.filename}
                        </span>
                        <span
                          className={cn(
                            "mt-1 h-1.5 w-1.5 shrink-0 rounded-full",
                            doc.status === "PROCESSED" ? "bg-emerald-400" : "bg-amber-400"
                          )}
                          title={doc.status}
                        />
                      </div>
                      <div className="mt-1 truncate font-mono text-[11px] text-accent-muted">
                        {doc.doc_identifier || doc.filename}
                      </div>
                      <div className="mt-0.5 flex items-center justify-between text-[11px] text-text-muted">
                        <span className="truncate">{doc.filename}</span>
                        <span className="shrink-0 font-mono">
                          {doc.page_count}p · {doc.ocr_pages_count > 0 ? "OCR" : "Digital"}
                        </span>
                      </div>
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          {/* Split PDF Viewer + Extracted Inspector */}
          {activeDoc && (
            <>
              <div className="min-w-0 xl:col-span-5">
                <PdfViewer
                  fileUrl={activeDoc.pdf_public_url}
                  downloadUrl={activeDoc.pdf_public_url}
                  initialPage={viewerPage}
                  onPageChange={(p) => setViewerPage(p)}
                />
              </div>

              <div className="flex min-w-0 flex-col rounded-lg border border-border bg-surface xl:col-span-4">
                <div className="border-b border-border p-4 pb-0">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div className="min-w-0">
                      <h2 className="truncate text-sm font-semibold text-text-primary">
                        {activeDoc.title || activeDoc.filename}
                      </h2>
                      <p className="mt-0.5 truncate font-mono text-[11px] text-text-muted">
                        {activeDoc.doc_identifier || activeDoc.filename} · {activeDoc.doc_type}
                      </p>
                    </div>
                    <Badge tone={statusTone(activeDoc.status)}>{activeDoc.status}</Badge>
                  </div>

                  {/* Clean Underline Tabs */}
                  <div className="mt-3 flex flex-wrap gap-3 text-[11px]">
                    {[
                      { key: "pages", label: `Text (${activeDoc.pages.length})`, icon: ScanText },
                      { key: "metadata", label: `Metadata (${activeDoc.metadata.length})`, icon: Tag },
                      { key: "chunks", label: `Chunks (${activeDoc.chunks.length})`, icon: Layers },
                      { key: "compliance", label: `Rules (${activeDoc.findings.length})`, icon: ShieldAlert },
                    ].map((tabItem) => {
                      const Icon = tabItem.icon;
                      const active = activeTab === tabItem.key;
                      return (
                        <button
                          key={tabItem.key}
                          type="button"
                          onClick={() => setActiveTab(tabItem.key as DetailTab)}
                          className={cn(
                            "inline-flex shrink-0 items-center gap-1 border-b-2 pb-2.5 text-[11px] font-medium transition-colors",
                            active
                              ? "border-accent-vibrant text-text-primary"
                              : "border-transparent text-text-muted hover:text-text-secondary"
                          )}
                        >
                          <Icon className="h-3 w-3" />
                          {tabItem.label}
                        </button>
                      );
                    })}
                  </div>
                </div>

                <div className="max-h-[640px] flex-1 overflow-y-auto p-4">
                  {activeTab === "pages" && activePageData && (
                    <div className="space-y-3 text-xs">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex flex-wrap items-center gap-1">
                          {activeDoc.pages.map((p) => (
                            <button
                              key={p.id}
                              type="button"
                              onClick={() => setViewerPage(p.page_number)}
                              className={cn(
                                "rounded px-2 py-0.5 font-mono text-[11px] transition-colors",
                                viewerPage === p.page_number
                                  ? "bg-accent text-white"
                                  : "border border-border bg-canvas text-text-secondary hover:bg-surface-elevated"
                              )}
                            >
                              p.{p.page_number}
                            </button>
                          ))}
                        </div>
                        <div className="flex items-center gap-2 font-mono text-[11px] text-text-muted">
                          <Badge tone={activePageData.ocr_used ? "amber" : "green"}>
                            {activePageData.ocr_used
                              ? `OCR (${activePageData.ocr_engine || "tesseract"})`
                              : activePageData.extraction_method}
                          </Badge>
                          <span>q:{activePageData.quality_score.toFixed(2)}</span>
                        </div>
                      </div>

                      <pre className="whitespace-pre-wrap rounded-md border border-border bg-canvas p-3 font-mono text-[11px] leading-relaxed text-text-secondary">
                        {activePageData.extracted_text || "(No extracted text on this page)"}
                      </pre>
                    </div>
                  )}

                  {activeTab === "metadata" && (
                    <div className="space-y-3 text-xs">
                      {activeDoc.metadata.length === 0 ? (
                        <p className="text-text-muted">No structured metadata fields extracted.</p>
                      ) : (
                        activeDoc.metadata.map((m, metaIdx) => {
                          const fieldEntries = Object.entries(m.field_details || {});
                          return (
                            <div
                              key={m.id || `meta-${metaIdx}`}
                              className="divide-y divide-border rounded-md border border-border bg-canvas"
                            >
                              {fieldEntries.map(([fieldName, det]) => (
                                <div key={fieldName} className="p-2.5">
                                  <div className="flex items-center justify-between gap-2">
                                    <span className="font-mono text-[10px] uppercase text-text-muted">
                                      {fieldName}
                                    </span>
                                    <div className="flex items-center gap-1.5">
                                      {det.source_page && (
                                        <button
                                          type="button"
                                          onClick={() => {
                                            setViewerPage(det.source_page || 1);
                                            setActiveTab("pages");
                                          }}
                                          className="font-mono text-[10px] text-accent-muted hover:underline"
                                        >
                                          p.{det.source_page}
                                        </button>
                                      )}
                                      <Badge tone={statusTone(det.validation_status)}>
                                        {det.validation_status}
                                      </Badge>
                                    </div>
                                  </div>
                                  <div className="mt-0.5 font-medium text-text-primary">
                                    {det.value || "—"}
                                  </div>
                                </div>
                              ))}
                            </div>
                          );
                        })
                      )}
                    </div>
                  )}

                  {activeTab === "chunks" && (
                    <div className="space-y-3 text-xs">
                      <div className="space-y-1.5">
                        <div className="text-[11px] font-medium text-text-muted">
                          Segments ({activeDoc.segments.length})
                        </div>
                        {activeDoc.segments.map((seg) => (
                          <div
                            key={seg.id}
                            className="flex items-center justify-between rounded-md border border-border bg-canvas px-2.5 py-2"
                          >
                            <div className="min-w-0">
                              <div className="truncate font-medium text-text-primary">
                                #{seg.segment_index} · {seg.doc_type}
                              </div>
                              <div className="truncate text-[11px] text-text-muted">
                                {seg.classification_rationale}
                              </div>
                            </div>
                            <span className="shrink-0 font-mono text-[11px] text-accent-muted">
                              pp.{seg.start_page}–{seg.end_page}
                            </span>
                          </div>
                        ))}
                      </div>

                      <div className="space-y-2">
                        <div className="text-[11px] font-medium text-text-muted">
                          Indexed Chunks ({activeDoc.chunks.length})
                        </div>
                        {activeDoc.chunks.map((c) => (
                          <div key={c.id} className="rounded-md border border-border bg-canvas p-2.5">
                            <div className="flex items-center justify-between font-mono text-[10px] text-text-muted">
                              <span>
                                Chunk #{c.chunk_index} · pp.{c.start_page}–{c.end_page}
                              </span>
                              <span>{c.token_count} tok</span>
                            </div>
                            <p className="mt-1.5 whitespace-pre-wrap text-[11px] leading-relaxed text-text-secondary">
                              {c.chunk_text}
                            </p>
                          </div>
                        ))}
                      </div>
                    </div>
                  )}

                  {activeTab === "compliance" && (
                    <div className="space-y-2 text-xs">
                      {activeDoc.findings.length === 0 ? (
                        <div className="flex items-center gap-2 rounded-md border border-emerald-500/25 bg-emerald-500/10 p-3 text-emerald-200">
                          <FileText className="h-4 w-4 shrink-0" />
                          <span>No compliance rule violations detected on this document.</span>
                        </div>
                      ) : (
                        activeDoc.findings.map((f) => (
                          <div key={f.id} className="rounded-md border border-border bg-canvas p-3">
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-mono text-[11px] font-semibold text-text-primary">
                                {f.rule_key}
                              </span>
                              <Badge tone={statusTone(f.severity)}>{f.severity}</Badge>
                            </div>
                            <p className="mt-1.5 text-text-secondary">{f.explanation}</p>
                          </div>
                        ))
                      )}
                    </div>
                  )}
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </DemoShell>
  );
}

export default function DemoDocumentsPage() {
  return (
    <Suspense
      fallback={
        <DemoShell title="Documents">
          <Skeleton className="h-96 w-full" />
        </DemoShell>
      }
    >
      <DemoDocumentsInner />
    </Suspense>
  );
}
