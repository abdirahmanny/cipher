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
  Card,
  EmptyState,
  ErrorBanner,
  Input,
  Select,
  Skeleton,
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
        (d.organization || "").toLowerCase().includes(q) ||
        d.showcase_role.toLowerCase().includes(q)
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
      title="Synthetic Document Explorer"
      subtitle="Inspect 9 real exported PDFs with PDF.js page rendering, OCR telemetry, metadata provenance, segments, and compliance."
    >
      <div className="space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-blue-500/30 bg-blue-950/20 px-3.5 py-2.5 text-xs text-blue-200">
          <div className="flex items-center gap-2">
            <Info className="h-4 w-4 shrink-0 text-blue-400" />
            <span>
              <strong>Public Showcase Mode:</strong> Arbitrary PDF uploads and live Tesseract / PaddleOCR / EasyOCR
              execution require the local Cipher Core Docker stack. All extracted text, provenance, and PDFs below are
              real sanitized exports.
            </span>
          </div>
          <Badge tone="neutral">9 Showcase PDFs</Badge>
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

        {/* Filter Bar + Document Selector Strip */}
        <Card className="p-3.5">
          <div className="grid grid-cols-1 gap-2.5 md:grid-cols-12">
            <div className="relative md:col-span-6">
              <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-text-muted" />
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Search title, filename, doc identifier, or organization..."
                className="pl-8"
              />
            </div>
            <div className="md:col-span-3">
              <Select value={docTypeFilter} onChange={(e) => setDocTypeFilter(e.target.value)}>
                <option value="">All document types</option>
                {docTypes.map((t) => (
                  <option key={t} value={t}>
                    {t.replace(/_/g, " ")}
                  </option>
                ))}
              </Select>
            </div>
            <div className="md:col-span-3">
              <Select value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
                <option value="">All statuses</option>
                <option value="PROCESSED">PROCESSED</option>
                <option value="NEEDS_REVIEW">NEEDS_REVIEW</option>
              </Select>
            </div>
          </div>

          {docsQuery.isLoading ? (
            <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-3">
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
              <Skeleton className="h-20 w-full" />
            </div>
          ) : filtered.length === 0 ? (
            <div className="mt-3">
              <EmptyState
                title="No showcase documents match your filter"
                description="Clear the search text or type filters to view all 9 curated synthetic PDFs."
              />
            </div>
          ) : (
            <div className="mt-3 grid grid-cols-1 gap-2 md:grid-cols-2 xl:grid-cols-3">
              {filtered.map((doc) => {
                const isSelected = activeDoc?.id === doc.id;
                return (
                  <button
                    key={doc.id}
                    type="button"
                    onClick={() => selectDoc(doc)}
                    className={`rounded border p-2.5 text-left text-xs transition-colors ${
                      isSelected
                        ? "border-blue-500/60 bg-blue-950/25"
                        : "border-border bg-canvas hover:border-border-strong hover:bg-surface-elevated"
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <span className="truncate font-semibold text-text-primary">
                        {doc.title || doc.filename}
                      </span>
                      <Badge tone={statusTone(doc.status)}>{doc.status}</Badge>
                    </div>
                    <div className="mt-1 truncate font-mono text-[10px] text-accent-muted">
                      {doc.doc_identifier || doc.filename} · {doc.page_count}p ·{" "}
                      {doc.ocr_pages_count > 0 ? `${doc.ocr_pages_count} OCR` : "Digital"}
                    </div>
                    <div className="mt-1 line-clamp-1 text-[11px] text-text-muted">
                      {doc.showcase_role}
                    </div>
                  </button>
                );
              })}
            </div>
          )}
        </Card>

        {/* Split Pane PDF Viewer + Extracted Details */}
        {activeDoc && (
          <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
            <div className="xl:col-span-6">
              <PdfViewer
                fileUrl={activeDoc.pdf_public_url}
                downloadUrl={activeDoc.pdf_public_url}
                initialPage={viewerPage}
                onPageChange={(p) => setViewerPage(p)}
              />
            </div>

            <Card className="flex flex-col p-4 xl:col-span-6">
              <div className="border-b border-border pb-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-text-primary">
                      {activeDoc.title || activeDoc.filename}
                    </h2>
                    <p className="font-mono text-[11px] text-text-muted">
                      {activeDoc.filename} · SHA-256: {activeDoc.sha256_hash.slice(0, 16)}…
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    {activeDoc.doc_identifier && <Badge tone="blue">{activeDoc.doc_identifier}</Badge>}
                    <Badge tone="neutral">{activeDoc.doc_type || "unknown"}</Badge>
                    {activeDoc.open_finding_count > 0 && (
                      <Badge tone="amber">{activeDoc.open_finding_count} Findings</Badge>
                    )}
                  </div>
                </div>

                {/* Inspection Tabs */}
                <div className="mt-3 flex flex-wrap gap-1.5">
                  {[
                    { key: "pages", label: `Page Text & OCR (${activeDoc.pages.length})`, icon: ScanText },
                    { key: "metadata", label: `Metadata (${activeDoc.metadata.length})`, icon: Tag },
                    { key: "chunks", label: `Segments & Chunks (${activeDoc.chunks.length})`, icon: Layers },
                    { key: "compliance", label: `Compliance (${activeDoc.findings.length})`, icon: ShieldAlert },
                  ].map((tabItem) => {
                    const Icon = tabItem.icon;
                    return (
                      <button
                        key={tabItem.key}
                        type="button"
                        onClick={() => setActiveTab(tabItem.key as DetailTab)}
                        className={`inline-flex items-center gap-1.5 rounded border px-2.5 py-1 text-xs font-medium ${
                          activeTab === tabItem.key
                            ? "border-blue-500/50 bg-blue-950/40 text-blue-200"
                            : "border-border bg-canvas text-text-secondary hover:bg-surface-elevated"
                        }`}
                      >
                        <Icon className="h-3.5 w-3.5" />
                        {tabItem.label}
                      </button>
                    );
                  })}
                </div>
              </div>

              <div className="mt-3 max-h-[680px] flex-1 overflow-y-auto pr-1">
                {activeTab === "pages" && activePageData && (
                  <div className="space-y-3 text-xs">
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded border border-border bg-canvas p-2.5">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {activeDoc.pages.map((p) => (
                          <button
                            key={p.id}
                            type="button"
                            onClick={() => setViewerPage(p.page_number)}
                            className={`rounded px-2 py-0.5 font-mono text-[11px] ${
                              viewerPage === p.page_number
                                ? "bg-accent text-white"
                                : "border border-border bg-surface text-text-secondary hover:bg-surface-elevated"
                            }`}
                          >
                            p.{p.page_number}
                          </button>
                        ))}
                      </div>
                      <div className="flex flex-wrap items-center gap-1.5 font-mono text-[11px]">
                        <Badge tone={activePageData.ocr_used ? "amber" : "green"}>
                          {activePageData.ocr_used
                            ? `OCR (${activePageData.ocr_engine || "tesseract"})`
                            : activePageData.extraction_method}
                        </Badge>
                        <span className="text-text-muted">
                          quality: {activePageData.quality_score.toFixed(2)} · {activePageData.word_count}w
                        </span>
                      </div>
                    </div>

                    <pre className="whitespace-pre-wrap rounded border border-border bg-canvas p-3 font-mono text-[11px] leading-relaxed text-text-secondary">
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
                          <div key={m.id || `meta-${metaIdx}`} className="space-y-2 rounded border border-border bg-canvas p-3">
                            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border pb-2">
                              <span className="font-semibold text-text-primary">
                                Segment Metadata ({m.doc_type || "document"})
                              </span>
                              <Badge tone={statusTone(m.validation_status)}>
                                {m.validation_status}
                              </Badge>
                            </div>
                            {fieldEntries.length === 0 ? (
                              <p className="text-text-muted">No individual field details recorded.</p>
                            ) : (
                              <div className="space-y-2">
                                {fieldEntries.map(([fieldName, det]) => (
                                  <div
                                    key={fieldName}
                                    className="rounded border border-border bg-surface p-2"
                                  >
                                    <div className="flex items-center justify-between gap-2">
                                      <span className="font-mono text-[11px] font-semibold uppercase text-accent-muted">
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
                                            className="font-mono text-[10px] text-blue-300 hover:underline"
                                          >
                                            Jump p.{det.source_page}
                                          </button>
                                        )}
                                        <Badge tone={statusTone(det.validation_status)}>
                                          {det.validation_status}
                                        </Badge>
                                      </div>
                                    </div>
                                    <div className="mt-1 font-medium text-text-primary">
                                      {det.value || "—"}
                                    </div>
                                    {det.supporting_text && (
                                      <div className="mt-1 rounded bg-canvas px-2 py-1 font-mono text-[10px] text-text-muted">
                                        {det.supporting_text}
                                      </div>
                                    )}
                                  </div>
                                ))}
                              </div>
                            )}
                          </div>
                        );
                      })
                    )}
                  </div>
                )}

                {activeTab === "chunks" && (
                  <div className="space-y-3 text-xs">
                    <div className="space-y-1.5">
                      <div className="font-semibold uppercase tracking-wider text-text-muted">
                        Logical Segments ({activeDoc.segments.length})
                      </div>
                      {activeDoc.segments.map((seg) => (
                        <div
                          key={seg.id}
                          className="flex items-center justify-between rounded border border-border bg-canvas px-2.5 py-2"
                        >
                          <div>
                            <div className="font-medium text-text-primary">
                              Segment #{seg.segment_index} · {seg.doc_type} (conf{" "}
                              {seg.classification_confidence.toFixed(2)})
                            </div>
                            <div className="text-[11px] text-text-muted">
                              {seg.classification_rationale}
                            </div>
                          </div>
                          <span className="font-mono text-[11px] text-accent-muted">
                            pp.{seg.start_page}–{seg.end_page}
                          </span>
                        </div>
                      ))}
                    </div>

                    <div className="space-y-2">
                      <div className="font-semibold uppercase tracking-wider text-text-muted">
                        Indexed Chunks ({activeDoc.chunks.length})
                      </div>
                      {activeDoc.chunks.map((c) => (
                        <div key={c.id} className="rounded border border-border bg-canvas p-2.5">
                          <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[10px] text-text-muted">
                            <span>
                              Chunk #{c.chunk_index} · pp.{c.start_page}–{c.end_page} · {c.token_count} tokens
                            </span>
                            <span>{c.embedding_model}</span>
                          </div>
                          <p className="mt-1.5 whitespace-pre-wrap text-[11px] text-text-secondary">
                            {c.chunk_text}
                          </p>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {activeTab === "compliance" && (
                  <div className="space-y-2.5 text-xs">
                    {activeDoc.findings.length === 0 ? (
                      <div className="rounded border border-emerald-700/40 bg-emerald-950/20 p-3 text-emerald-200">
                        <FileText className="mb-1 h-4 w-4" />
                        No compliance rule violations detected on this document.
                      </div>
                    ) : (
                      activeDoc.findings.map((f) => (
                        <div key={f.id} className="rounded border border-border bg-canvas p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-mono text-[11px] font-semibold text-text-primary">
                              {f.rule_key}
                            </span>
                            <div className="flex items-center gap-1.5">
                              <Badge tone={statusTone(f.severity)}>{f.severity}</Badge>
                              <Badge tone="neutral">Deterministic Rule</Badge>
                            </div>
                          </div>
                          <p className="mt-1.5 text-text-secondary">{f.explanation}</p>
                          {f.supporting_evidence && (
                            <div className="mt-1.5 rounded bg-surface p-2 font-mono text-[10px] text-text-muted">
                              {f.supporting_evidence}
                            </div>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            </Card>
          </div>
        )}
      </div>
    </DemoShell>
  );
}

export default function DemoDocumentsPage() {
  return (
    <Suspense
      fallback={
        <DemoShell title="Synthetic Document Explorer">
          <Skeleton className="h-96 w-full" />
        </DemoShell>
      }
    >
      <DemoDocumentsInner />
    </Suspense>
  );
}
