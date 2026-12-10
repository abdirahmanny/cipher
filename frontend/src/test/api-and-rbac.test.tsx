import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { apiFetch, setActiveWorkspaceHeader, setCsrfToken } from "@/lib/api";
import { CitationEvidencePanel } from "@/components/rag/CitationEvidencePanel";
import type { RAGCitationRead } from "@/types/api";

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

describe("Frontend API client security & headers", () => {
  beforeEach(() => {
    setCsrfToken("");
    setActiveWorkspaceHeader(null);
  });

  it("attaches X-CSRF-Token and X-Workspace-Id on mutating requests and preserves credentials: include", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    setCsrfToken("csrf-secret-test");
    setActiveWorkspaceHeader("ws-123");

    await apiFetch("/api/v1/rag/query", {
      method: "POST",
      body: JSON.stringify({ question: "What is the revision?" }),
    });

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    expect(init.credentials).toBe("include");
    const headers = init.headers as Headers;
    expect(headers.get("X-CSRF-Token")).toBe("csrf-secret-test");
    expect(headers.get("X-Workspace-Id")).toBe("ws-123");
    vi.unstubAllGlobals();
  });

  it("does not attach X-CSRF-Token on safe GET requests", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ ok: true }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      })
    );
    vi.stubGlobal("fetch", fetchMock);

    setCsrfToken("csrf-secret-test");
    await apiFetch("/api/v1/documents", { method: "GET" });

    const [, init] = fetchMock.mock.calls[0] as [string, RequestInit];
    const headers = init.headers as Headers;
    expect(headers.get("X-CSRF-Token")).toBeNull();
    vi.unstubAllGlobals();
  });
});

describe("CitationEvidencePanel safety & verification status rendering", () => {
  it("renders claim verification badges and safely escapes XSS strings inside untrusted excerpts", () => {
    const xssPayload = "<script>window.__xss=1</script>SOP-101 Rev 2.0";
    const citations: RAGCitationRead[] = [
      {
        citation_id: "cit-1",
        chunk_id: "chunk-1",
        document_id: "doc-1",
        document_title: "QA Policy",
        doc_identifier: "SOP-101",
        start_page: 2,
        end_page: 2,
        page_numbers: [2],
        supporting_excerpt: xssPayload,
        verification_status: "valid_reference",
        verification_note: "Verified chunk reference.",
        claim_text: "Revision 2.0 is effective.",
        semantic_status: "supported",
        deterministic_checks: { matched_identifiers: ["SOP-101"] },
      },
      {
        citation_id: "cit-2",
        chunk_id: "chunk-2",
        document_id: "doc-2",
        document_title: "Legacy Policy",
        doc_identifier: "SOP-099",
        start_page: 1,
        end_page: 1,
        page_numbers: [1],
        supporting_excerpt: "Unsupported claim excerpt",
        verification_status: "rejected_invalid_citation",
        verification_note: "Chunk missing from context.",
        claim_text: "Legacy rule applies.",
        semantic_status: "unsupported",
        deterministic_checks: {},
      },
    ];

    const qc = new QueryClient();
    const { container } = render(
      <QueryClientProvider client={qc}>
        <CitationEvidencePanel
          citations={citations}
          originalAnswer="Initial draft claim"
          verificationSummary={{ overall_status: "partially_supported" }}
        />
      </QueryClientProvider>
    );

    expect(screen.getByText("Supported Claim")).toBeInTheDocument();
    expect(screen.getByText("Unsupported Claim")).toBeInTheDocument();
    expect(screen.getByText(/Inspect Original Draft/)).toBeInTheDocument();
    expect(container.querySelector("script")).toBeNull();
    expect(screen.getByText(/<script>window\.__xss=1<\/script>/)).toBeInTheDocument();
  });
});
