"use client";

import React from "react";
import Link from "next/link";
import { AlertCircle, CheckCircle2, ExternalLink, HelpCircle, XCircle } from "lucide-react";
import { Badge, Card, statusTone } from "@/components/ui/primitives";
import type { RAGCitationRead } from "@/types/api";

function SemanticBadge({ status }: { status: RAGCitationRead["semantic_status"] }) {
  const map = {
    supported: { label: "Supported Claim", Icon: CheckCircle2 },
    partially_supported: { label: "Partially Supported", Icon: AlertCircle },
    unsupported: { label: "Unsupported Claim", Icon: XCircle },
    contradicted: { label: "Contradicted Claim", Icon: XCircle },
    insufficient_evidence: { label: "Insufficient Evidence", Icon: HelpCircle },
    verification_unavailable: { label: "Unverified", Icon: HelpCircle },
  } as const;
  const cfg = map[status] || map.verification_unavailable;
  const Icon = cfg.Icon;
  return (
    <Badge tone={statusTone(status)}>
      <Icon className="h-3 w-3" />
      {cfg.label}
    </Badge>
  );
}

export function CitationEvidencePanel({
  citations,
  originalAnswer,
  verificationSummary,
  buildDocumentHref,
}: {
  citations: RAGCitationRead[];
  originalAnswer?: string | null;
  verificationSummary?: Record<string, unknown>;
  buildDocumentHref?: (documentId: string, page: number) => string;
}) {
  const [showOriginal, setShowOriginal] = React.useState(false);

  return (
    <div className="space-y-3">
      {originalAnswer && (
        <Card className="border-amber-700/50 bg-amber-950/25 p-3 text-xs">
          <div className="flex items-center justify-between gap-2">
            <span className="font-medium text-amber-200">
              Bounded single-pass answer correction ran because initial draft contained flagged claims.
            </span>
            <button
              type="button"
              onClick={() => setShowOriginal((v) => !v)}
              className="text-xs font-medium text-accent-muted hover:underline"
            >
              {showOriginal ? "Hide Original Draft" : "Inspect Original Draft"}
            </button>
          </div>
          {showOriginal && (
            <pre className="mt-2 whitespace-pre-wrap rounded border border-border bg-canvas p-2.5 font-mono text-[11px] text-text-secondary">
              {originalAnswer}
            </pre>
          )}
        </Card>
      )}

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <span className="font-semibold uppercase tracking-wider text-text-secondary">
          Evidence &amp; Claim Verification ({citations.length})
        </span>
        {verificationSummary && typeof verificationSummary.overall_status === "string" && (
          <Badge tone={statusTone(verificationSummary.overall_status)}>
            Verification: {verificationSummary.overall_status}
          </Badge>
        )}
      </div>

      {citations.length === 0 ? (
        <p className="rounded border border-border bg-canvas/60 p-3 text-xs text-text-muted">
          No source citations attached to this response.
        </p>
      ) : (
        <div className="space-y-2.5">
          {citations.map((cit, idx) => {
            const det = (cit.deterministic_checks || {}) as {
              matched_numbers?: string[];
              unmatched_numbers?: string[];
              matched_dates?: string[];
              unmatched_dates?: string[];
              matched_identifiers?: string[];
              unmatched_identifiers?: string[];
              token_overlap_ratio?: number;
            };
            const page = cit.start_page || 1;
            const docHref = cit.document_id
              ? buildDocumentHref
                ? buildDocumentHref(cit.document_id, page)
                : `/documents/${cit.document_id}?page=${page}`
              : null;

            return (
              <Card key={cit.citation_id || `${idx}-${cit.chunk_id}`} className="p-3 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <span className="font-mono font-semibold text-accent-muted">
                        [{idx + 1}]
                      </span>
                      <span className="font-medium text-text-primary">
                        {cit.document_title || cit.doc_identifier || "Source Chunk"}
                      </span>
                      {cit.doc_identifier && (
                        <span className="font-mono text-[11px] text-text-muted">
                          {cit.doc_identifier}
                        </span>
                      )}
                      {cit.start_page && (
                        <Badge tone="neutral">
                          Page {cit.start_page}
                          {cit.end_page && cit.end_page !== cit.start_page ? `–${cit.end_page}` : ""}
                        </Badge>
                      )}
                    </div>
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    <Badge tone={statusTone(cit.verification_status)}>
                      {cit.verification_status === "valid_reference"
                        ? "Valid Reference"
                        : "Invalid Reference"}
                    </Badge>
                    <SemanticBadge status={cit.semantic_status} />
                  </div>
                </div>

                {cit.claim_text && (
                  <div className="mt-2 text-[11px] text-text-primary">
                    <span className="font-semibold text-text-secondary">Claim: </span>
                    {cit.claim_text}
                  </div>
                )}

                {cit.supporting_excerpt && (
                  <blockquote className="mt-2 rounded border-l-2 border-accent/60 bg-canvas px-3 py-2 font-mono text-[11px] leading-relaxed text-text-secondary">
                    {cit.supporting_excerpt}
                  </blockquote>
                )}

                {cit.semantic_explanation && (
                  <p className="mt-1.5 text-[11px] text-text-muted">
                    {cit.semantic_explanation}
                  </p>
                )}

                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2 text-[11px]">
                  <div className="flex flex-wrap gap-1.5 font-mono text-[10px]">
                    {det.matched_numbers && det.matched_numbers.length > 0 && (
                      <Badge tone="green">Nums ok: {det.matched_numbers.join(", ")}</Badge>
                    )}
                    {det.unmatched_numbers && det.unmatched_numbers.length > 0 && (
                      <Badge tone="red">Unmatched nums: {det.unmatched_numbers.join(", ")}</Badge>
                    )}
                    {det.unmatched_dates && det.unmatched_dates.length > 0 && (
                      <Badge tone="red">Unmatched dates: {det.unmatched_dates.join(", ")}</Badge>
                    )}
                    {typeof det.token_overlap_ratio === "number" && (
                      <span className="text-text-muted">
                        Overlap: {(det.token_overlap_ratio * 100).toFixed(0)}%
                      </span>
                    )}
                  </div>

                  {docHref && (
                    <Link
                      href={docHref}
                      className="inline-flex items-center gap-1 font-medium text-accent-muted hover:underline"
                    >
                      Open Page {page} <ExternalLink className="h-3 w-3" />
                    </Link>
                  )}
                </div>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
