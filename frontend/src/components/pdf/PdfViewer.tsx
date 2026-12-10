"use client";

import React, { useEffect, useRef, useState } from "react";
import { ChevronLeft, ChevronRight, Download, ZoomIn, ZoomOut } from "lucide-react";
import { Button, ErrorBanner, Skeleton } from "@/components/ui/primitives";

interface PdfViewerProps {
  fileUrl: string;
  downloadUrl: string;
  initialPage?: number;
  onPageChange?: (page: number) => void;
}

export function PdfViewer({
  fileUrl,
  downloadUrl,
  initialPage = 1,
  onPageChange,
}: PdfViewerProps) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [pdfDoc, setPdfDoc] = useState<any>(null);
  const [numPages, setNumPages] = useState(0);
  const [pageNum, setPageNum] = useState(initialPage);
  const [scale, setScale] = useState(1.1);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setPageNum(initialPage);
  }, [initialPage]);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const resp = await fetch(fileUrl, { credentials: "include" });
        if (!resp.ok) {
          throw new Error(`Unable to fetch protected PDF (HTTP ${resp.status})`);
        }
        const buf = await resp.arrayBuffer();
        const pdfjs = await import("pdfjs-dist");
        pdfjs.GlobalWorkerOptions.workerSrc = "/pdf.worker.min.mjs";
        const loadingTask = pdfjs.getDocument({ data: new Uint8Array(buf) });
        const doc = await loadingTask.promise;
        if (!cancelled) {
          setPdfDoc(doc);
          setNumPages(doc.numPages);
          setPageNum((p) => Math.min(Math.max(1, p), doc.numPages));
        }
      } catch (err) {
        if (!cancelled) {
          setError(err instanceof Error ? err.message : "Failed to render PDF document.");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [fileUrl]);

  useEffect(() => {
    let active = true;
    async function renderPage() {
      if (!pdfDoc || !canvasRef.current) return;
      try {
        const page = await pdfDoc.getPage(pageNum);
        const viewport = page.getViewport({ scale });
        const canvas = canvasRef.current;
        if (!canvas || !active) return;
        const ctx = canvas.getContext("2d");
        if (!ctx) return;
        canvas.height = viewport.height;
        canvas.width = viewport.width;
        await page.render({ canvasContext: ctx, viewport }).promise;
      } catch (err) {
        if (active) {
          setError(err instanceof Error ? err.message : "Failed rendering PDF page.");
        }
      }
    }
    void renderPage();
    return () => {
      active = false;
    };
  }, [pdfDoc, pageNum, scale]);

  const goTo = (next: number) => {
    const clamped = Math.min(Math.max(1, next), Math.max(1, numPages));
    setPageNum(clamped);
    onPageChange?.(clamped);
  };

  return (
    <div className="flex h-full flex-col rounded-md border border-border bg-surface">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-border bg-surface-elevated px-3 py-2 text-xs">
        <div className="flex items-center gap-1.5">
          <Button
            size="sm"
            variant="secondary"
            disabled={pageNum <= 1}
            onClick={() => goTo(pageNum - 1)}
            aria-label="Previous page"
          >
            <ChevronLeft className="h-3.5 w-3.5" />
          </Button>
          <span className="px-2 font-mono text-text-secondary">
            Page <strong className="text-text-primary">{pageNum}</strong> / {numPages || "—"}
          </span>
          <Button
            size="sm"
            variant="secondary"
            disabled={!numPages || pageNum >= numPages}
            onClick={() => goTo(pageNum + 1)}
            aria-label="Next page"
          >
            <ChevronRight className="h-3.5 w-3.5" />
          </Button>
        </div>

        <div className="flex items-center gap-1.5">
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setScale((s) => Math.max(0.6, Number((s - 0.15).toFixed(2))))}
            aria-label="Zoom out"
          >
            <ZoomOut className="h-3.5 w-3.5" />
          </Button>
          <span className="w-12 text-center font-mono text-[11px] text-text-secondary">
            {Math.round(scale * 100)}%
          </span>
          <Button
            size="sm"
            variant="ghost"
            onClick={() => setScale((s) => Math.min(2.0, Number((s + 0.15).toFixed(2))))}
            aria-label="Zoom in"
          >
            <ZoomIn className="h-3.5 w-3.5" />
          </Button>
          <a
            href={downloadUrl}
            className="inline-flex h-8 items-center gap-1 rounded border border-border-strong bg-surface px-2.5 text-xs text-text-primary hover:bg-surface-hover"
          >
            <Download className="h-3.5 w-3.5" /> PDF
          </a>
        </div>
      </div>

      <div className="flex-1 overflow-auto bg-[#070a0e] p-4">
        {loading && <Skeleton className="mx-auto h-[520px] w-full max-w-[580px]" />}
        {error && <ErrorBanner message={error} />}
        {!loading && !error && (
          <canvas
            ref={canvasRef}
            className="mx-auto rounded border border-border shadow-lg"
          />
        )}
      </div>
    </div>
  );
}
