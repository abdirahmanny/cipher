"use client";

import React from "react";
import { ArrowDown, ArrowRight, Cpu, Database, FileCheck, Globe, Layers, Lock } from "lucide-react";
import { Badge, Card } from "@/components/ui/primitives";

export function ArchitectureDiagram() {
  return (
    <Card className="p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-2 border-b border-border pb-3">
        <div>
          <h2 className="text-sm font-semibold text-text-primary">
            Cipher Core (Local Modular Monolith) vs. Cipher Live (Public Showcase)
          </h2>
          <p className="text-xs text-text-muted">
            Two deployment targets powered by one codebase and unified PostgreSQL + pgvector storage.
          </p>
        </div>
        <Badge tone="blue">Zero Paid Infrastructure</Badge>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        {/* Cipher Core Box */}
        <div className="space-y-3 rounded-lg border border-border-strong bg-canvas p-4 xl:col-span-8">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-medium text-accent-muted">
              <Cpu className="h-4 w-4" />
              Cipher Core · Docker Compose Local Runtime
            </div>
            <Badge tone="neutral">Private Boundary</Badge>
          </div>

          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <div className="rounded-md border border-border bg-surface p-3 text-xs">
              <div className="flex items-center gap-1.5 font-medium text-text-primary">
                <Lock className="h-3.5 w-3.5 text-accent-muted" />
                1. Next.js 15 &amp; Security
              </div>
              <ul className="mt-2 space-y-1 text-[11px] text-text-secondary">
                <li>• App Router UI + PDF.js Viewer</li>
                <li>• Argon2id + HttpOnly Sessions</li>
                <li>• CSRF Double-Submit + CORS</li>
                <li>• Owner / Analyst / Viewer RBAC</li>
                <li>• FastAPI REST v1 + Observability</li>
              </ul>
            </div>

            <div className="rounded-md border border-border bg-surface p-3 text-xs">
              <div className="flex items-center gap-1.5 font-medium text-text-primary">
                <FileCheck className="h-3.5 w-3.5 text-emerald-400" />
                2. Document Intelligence
              </div>
              <ul className="mt-2 space-y-1 text-[11px] text-text-secondary">
                <li>• SHA-256 Dedup &amp; Action Guards</li>
                <li>• BoundedJobWorker + Recovery</li>
                <li>• PyMuPDF + pdfplumber Routing</li>
                <li>• Tesseract / Paddle / EasyOCR</li>
                <li>• Split + Classify + Rules Engine</li>
              </ul>
            </div>

            <div className="rounded-md border border-border bg-surface p-3 text-xs">
              <div className="flex items-center gap-1.5 font-medium text-text-primary">
                <Layers className="h-3.5 w-3.5 text-accent-muted" />
                3. Hybrid RAG &amp; Eval
              </div>
              <ul className="mt-2 space-y-1 text-[11px] text-text-secondary">
                <li>• LlamaIndex 480-Token Chunking</li>
                <li>• BGE-small-en-v1.5 (384-d CPU)</li>
                <li>• Weighted GIN FTS + pgvector</li>
                <li>• RRF (k=60) + BGE-reranker-base</li>
                <li>• Claim Verifier + Gemini / Ollama</li>
              </ul>
            </div>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-2 pt-1 text-text-muted">
            <ArrowDown className="h-4 w-4" />
            <span className="font-mono text-[10px]">
              SQLAlchemy 2.0 + Alembic (0005) + Bounded LRU/TTL Cache
            </span>
            <ArrowDown className="h-4 w-4" />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-border-strong bg-surface-elevated p-3 text-xs">
            <div className="flex items-center gap-2">
              <Database className="h-4 w-4 text-accent-muted" />
              <span className="font-medium text-text-primary">
                PostgreSQL 16 + pgvector + Private PDF Storage
              </span>
            </div>
            <span className="font-mono text-[11px] text-text-muted">
              21 tables · vector(384) · HNSW · weighted GIN · audit_events
            </span>
          </div>
        </div>

        {/* Export Pipeline -> Cipher Live */}
        <div className="flex flex-col justify-between space-y-3 rounded-lg border border-violet-500/30 bg-canvas p-4 xl:col-span-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2 text-xs font-medium text-accent-muted">
              <Globe className="h-4 w-4" />
              Cipher Live · Vercel Hobby
            </div>
            <Badge tone="green">Public Safe</Badge>
          </div>

          <div className="rounded-md border border-border bg-surface p-3 text-xs">
            <div className="flex items-center gap-1.5 font-mono text-[11px] font-medium text-accent-muted">
              <ArrowRight className="h-3.5 w-3.5" />
              scripts/export_public_demo.py
            </div>
            <p className="mt-1.5 text-[11px] leading-relaxed text-text-secondary">
              Exports 9 synthetic PDFs, real Gemini QA outputs, retrieval traces, and evaluation metrics while
              scrubbing secrets, emails, hashes, and local paths.
            </p>
          </div>

          <div className="rounded-md border border-border bg-surface p-3 text-xs">
            <div className="font-medium text-text-primary">Static CDN Delivery</div>
            <ul className="mt-1.5 space-y-1 text-[11px] text-text-secondary">
              <li>
                • <code className="font-mono text-accent-muted">NEXT_PUBLIC_APP_MODE=live</code> build
              </li>
              <li>• Reuses PDF.js, Citation &amp; Trace Panels</li>
              <li>• Zero PostgreSQL or Docker dependency</li>
              <li>• Auth, upload &amp; admin routes disabled</li>
            </ul>
          </div>

          <div className="rounded-md border border-border bg-surface-elevated p-2.5 text-[11px] text-text-muted">
            Free container limits (256–512 MB RAM) sit 3–8× below Cipher Core’s 1.154 GiB loaded backend and 4.15 GiB
            PaddleOCR peak RSS, making static Next.js on Vercel the cleanest zero-cost public architecture.
          </div>
        </div>
      </div>
    </Card>
  );
}
