import React from "react";
import { describe, expect, it, vi, beforeEach } from "vitest";
import { fireEvent, render, screen } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { api, apiFetch, setActiveWorkspaceHeader, setCsrfToken } from "@/lib/api";
import { CitationEvidencePanel } from "@/components/rag/CitationEvidencePanel";
import EvaluationPage from "@/app/evaluation/page";
import type { RAGCitationRead } from "@/types/api";

vi.mock("next/link", () => ({
  default: ({ href, children, ...props }: { href: string; children: React.ReactNode }) => (
    <a href={href} {...props}>
      {children}
    </a>
  ),
}));

vi.mock("next/navigation", () => ({
  useRouter: () => ({ replace: vi.fn(), push: vi.fn() }),
  usePathname: () => "/evaluation",
}));

vi.mock("@/lib/auth-context", () => ({
  useAuth: () => ({
    user: { id: "u-1", email: "owner@cipher.local", display_name: "Minato", is_active: true, created_at: "" },
    memberships: [
      {
        workspace_id: "ws-1",
        workspace_name: "Cipher Demo",
        workspace_slug: "cipher-demo",
        role: "owner",
        permissions: ["workspace:read", "evaluation:run", "trace:read"],
      },
    ],
    activeWorkspace: {
      workspace_id: "ws-1",
      workspace_name: "Cipher Demo",
      workspace_slug: "cipher-demo",
      role: "owner",
      permissions: ["workspace:read", "evaluation:run", "trace:read"],
    },
    loading: false,
    setActiveWorkspaceId: vi.fn(),
    hasPermission: (p: string) => ["workspace:read", "evaluation:run", "trace:read"].includes(p),
    refreshAuth: vi.fn(),
    login: vi.fn(),
    register: vi.fn(),
    logout: vi.fn(),
  }),
}));

vi.mock("recharts", () => ({
  ResponsiveContainer: ({ children }: { children: React.ReactNode }) => <div>{children}</div>,
  BarChart: () => <div data-testid="mock-bar-chart" />,
  ScatterChart: () => <div data-testid="mock-scatter-chart" />,
  Bar: () => null,
  Scatter: () => null,
  CartesianGrid: () => null,
  Legend: () => null,
  Tooltip: () => null,
  XAxis: () => null,
  YAxis: () => null,
  ZAxis: () => null,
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

describe("EvaluationPage 5-tab Phase 5 dashboard & API client", () => {
  it("renders all 5 organized evaluation tabs and fetches phase5-report cleanly", async () => {
    const fetchMock = vi.fn().mockImplementation((url: string) => {
      if (url.includes("/phase5-report")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              available: true,
              framework_version: "cipher-eval-5.0",
              git_commit: "testsha",
              heldout_retrieval: {
                dataset_version: "phase5-heldout-v1",
                corpus_snapshot: { document_count: 105, indexed_chunk_count: 1553 },
                strategy_summaries: {
                  hybrid_rrf: {
                    strategy: "hybrid_rrf",
                    answerable_questions: 120,
                    unanswerable_questions: 46,
                    recall_at_1: 0.72,
                    recall_at_5: 0.91,
                    precision_at_5: 0.45,
                    mrr: 0.81,
                    ndcg_at_5: 0.85,
                    mean_latency_ms: 82.0,
                    median_latency_ms: 78.0,
                    p95_latency_ms: 120.0,
                    mean_rerank_overhead_ms: 0,
                    workspace_isolation_pass_rate: 1.0,
                  },
                },
              },
              compliance_eval: {
                evaluated_cases: 105,
                overall: {
                  tp: 80,
                  fp: 0,
                  tn: 25,
                  fn: 0,
                  precision: 1.0,
                  recall: 1.0,
                  f1: 1.0,
                  severity_accuracy: 1.0,
                },
                per_rule: {
                  expired_document: { tp: 20, fp: 0, tn: 85, fn: 0, precision: 1.0, recall: 1.0, f1: 1.0 },
                },
              },
            }),
            { status: 200, headers: { "Content-Type": "application/json" } }
          )
        );
      }
      return Promise.resolve(
        new Response(JSON.stringify({ items: [], total: 0, available: false }), {
          status: 200,
          headers: { "Content-Type": "application/json" },
        })
      );
    });
    vi.stubGlobal("fetch", fetchMock);

    const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
    render(
      <QueryClientProvider client={qc}>
        <EvaluationPage />
      </QueryClientProvider>
    );

    expect(await screen.findByText(/105 docs/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retrieval" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Generation" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Document Intelligence" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Compliance" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "System Performance" })).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: "Compliance" }));
    expect(await screen.findByText(/expired_document/)).toBeInTheDocument();

    const p5 = await api.evaluations.phase5Report();
    expect(p5.available).toBe(true);
    vi.unstubAllGlobals();
  });
});
