import type {
  ApiErrorPayload,
  AuditEventRead,
  AuthResponse,
  AuthSessionRead,
  ComparativeEvaluationRunRead,
  ComplianceFindingRead,
  ComplianceFindingsListResponse,
  ComplianceRuleRead,
  DocumentChunkRead,
  DocumentDetailRead,
  DocumentIndexingStatusRead,
  DocumentMetadataRead,
  DocumentPageRead,
  DocumentRead,
  DocumentSegmentRead,
  DocumentUploadResponse,
  OCRBenchmarkRunRead,
  PaginatedResponse,
  ProcessingJobRead,
  RAGQueryRequest,
  RAGQueryResponse,
  RetrievalEvaluationRunRead,
  RetrievalTraceRead,
  SemanticSearchResponse,
  WorkspaceDashboardRead,
  WorkspaceInvitationRead,
  WorkspaceMemberRead,
  WorkspaceMembershipSummary,
  WorkspaceRead,
  WorkspaceRole,
} from "@/types/api";

export class ApiError extends Error {
  status: number;
  code: string;
  details?: Record<string, unknown>;

  constructor(status: number, code: string, message: string, details?: Record<string, unknown>) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
    this.details = details;
  }
}

let inMemoryCsrfToken = "";
let activeWorkspaceId: string | null = null;

export function setCsrfToken(token: string): void {
  inMemoryCsrfToken = token;
}

export function setActiveWorkspaceHeader(workspaceId: string | null): void {
  activeWorkspaceId = workspaceId;
}

function readCookie(name: string): string {
  if (typeof document === "undefined") return "";
  const escaped = name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  const match = document.cookie.match(new RegExp(`(?:^|; )${escaped}=([^;]*)`));
  return match ? decodeURIComponent(match[1]) : "";
}

function getCsrfToken(): string {
  return readCookie("cipher_csrf") || inMemoryCsrfToken;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { workspaceId?: string | null; skipWorkspace?: boolean } = {}
): Promise<T> {
  const { workspaceId, skipWorkspace, headers: customHeaders, ...init } = options;
  const method = (init.method || "GET").toUpperCase();
  const headers = new Headers(customHeaders);

  if (!(init.body instanceof FormData) && !headers.has("Content-Type") && init.body) {
    headers.set("Content-Type", "application/json");
  }

  const wsTarget = workspaceId !== undefined ? workspaceId : activeWorkspaceId;
  if (!skipWorkspace && wsTarget) {
    headers.set("X-Workspace-Id", wsTarget);
  }

  if (["POST", "PUT", "PATCH", "DELETE"].includes(method)) {
    const csrf = getCsrfToken();
    if (csrf) {
      headers.set("X-CSRF-Token", csrf);
    }
  }

  const url = path.startsWith("/") ? path : `/${path}`;
  const resp = await fetch(url, {
    ...init,
    headers,
    credentials: "include",
  });

  if (resp.status === 204) {
    return undefined as T;
  }

  const contentType = resp.headers.get("content-type") || "";
  if (!resp.ok) {
    if (contentType.includes("application/json")) {
      const errData = (await resp.json()) as Partial<ApiErrorPayload> & { detail?: string };
      throw new ApiError(
        resp.status,
        errData.code || "http_error",
        errData.message || errData.detail || `Request failed with HTTP ${resp.status}`,
        errData.details
      );
    }
    throw new ApiError(resp.status, "http_error", `Request failed with HTTP ${resp.status}`);
  }

  return (await resp.json()) as T;
}

export const api = {
  auth: {
    register: (payload: {
      email: string;
      password: string;
      display_name: string;
      workspace_name?: string;
    }) =>
      apiFetch<AuthResponse>("/api/v1/auth/register", {
        method: "POST",
        body: JSON.stringify(payload),
        skipWorkspace: true,
      }),
    login: (payload: { email: string; password: string }) =>
      apiFetch<AuthResponse>("/api/v1/auth/login", {
        method: "POST",
        body: JSON.stringify(payload),
        skipWorkspace: true,
      }),
    logout: () =>
      apiFetch<void>("/api/v1/auth/logout", { method: "POST", skipWorkspace: true }),
    me: () => apiFetch<AuthResponse>("/api/v1/auth/me", { skipWorkspace: true }),
    sessions: () => apiFetch<AuthSessionRead[]>("/api/v1/auth/sessions", { skipWorkspace: true }),
    revokeSession: (sessionId: string) =>
      apiFetch<void>(`/api/v1/auth/sessions/${sessionId}/revoke`, {
        method: "POST",
        skipWorkspace: true,
      }),
    acceptInvitation: (token: string) =>
      apiFetch<WorkspaceMembershipSummary>("/api/v1/auth/invitations/accept", {
        method: "POST",
        body: JSON.stringify({ token }),
        skipWorkspace: true,
      }),
  },

  workspaces: {
    list: () => apiFetch<WorkspaceRead[]>("/api/v1/workspaces", { skipWorkspace: true }),
    create: (payload: { name: string; slug: string; description?: string }) =>
      apiFetch<WorkspaceRead>("/api/v1/workspaces", {
        method: "POST",
        body: JSON.stringify(payload),
        skipWorkspace: true,
      }),
    update: (workspaceId: string, payload: { name?: string; description?: string }) =>
      apiFetch<WorkspaceRead>(`/api/v1/workspaces/${workspaceId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
        workspaceId,
      }),
    dashboard: (workspaceId: string) =>
      apiFetch<WorkspaceDashboardRead>(`/api/v1/workspaces/${workspaceId}/dashboard`, {
        workspaceId,
      }),
    listMembers: (workspaceId: string) =>
      apiFetch<WorkspaceMemberRead[]>(`/api/v1/workspaces/${workspaceId}/members`, {
        workspaceId,
      }),
    addMember: (workspaceId: string, payload: { email: string; role: WorkspaceRole }) =>
      apiFetch<WorkspaceMemberRead>(`/api/v1/workspaces/${workspaceId}/members`, {
        method: "POST",
        body: JSON.stringify(payload),
        workspaceId,
      }),
    updateMemberRole: (workspaceId: string, userId: string, role: WorkspaceRole) =>
      apiFetch<WorkspaceMemberRead>(`/api/v1/workspaces/${workspaceId}/members/${userId}`, {
        method: "PATCH",
        body: JSON.stringify({ role }),
        workspaceId,
      }),
    removeMember: (workspaceId: string, userId: string) =>
      apiFetch<void>(`/api/v1/workspaces/${workspaceId}/members/${userId}`, {
        method: "DELETE",
        workspaceId,
      }),
    createInvitation: (
      workspaceId: string,
      payload: { email: string; role: WorkspaceRole; expires_hours?: number }
    ) =>
      apiFetch<WorkspaceInvitationRead>(`/api/v1/workspaces/${workspaceId}/invitations`, {
        method: "POST",
        body: JSON.stringify(payload),
        workspaceId,
      }),
    listInvitations: (workspaceId: string) =>
      apiFetch<WorkspaceInvitationRead[]>(`/api/v1/workspaces/${workspaceId}/invitations`, {
        workspaceId,
      }),
    listAuditEvents: (
      workspaceId: string,
      params: { action?: string; resource_type?: string; limit?: number; offset?: number } = {}
    ) => {
      const qs = new URLSearchParams();
      if (params.action) qs.set("action", params.action);
      if (params.resource_type) qs.set("resource_type", params.resource_type);
      if (params.limit) qs.set("limit", String(params.limit));
      if (params.offset) qs.set("offset", String(params.offset));
      return apiFetch<PaginatedResponse<AuditEventRead>>(
        `/api/v1/workspaces/${workspaceId}/audit-events?${qs.toString()}`,
        { workspaceId }
      );
    },
  },

  documents: {
    list: (
      params: {
        status?: string;
        indexing_status?: string;
        doc_type?: string;
        compliance_status?: string;
        search?: string;
        sort_by?: string;
        sort_dir?: string;
        limit?: number;
        offset?: number;
      } = {}
    ) => {
      const qs = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
      });
      return apiFetch<PaginatedResponse<DocumentRead>>(`/api/v1/documents?${qs.toString()}`);
    },
    upload: (files: File[]) => {
      const form = new FormData();
      files.forEach((f) => form.append("files", f));
      return apiFetch<DocumentUploadResponse>("/api/v1/documents/upload", {
        method: "POST",
        body: form,
      });
    },
    get: (id: string) => apiFetch<DocumentDetailRead>(`/api/v1/documents/${id}`),
    delete: (id: string) =>
      apiFetch<void>(`/api/v1/documents/${id}`, { method: "DELETE" }),
    reprocess: (id: string) =>
      apiFetch<ProcessingJobRead>(`/api/v1/documents/${id}/reprocess`, { method: "POST" }),
    index: (id: string, force = false) =>
      apiFetch<ProcessingJobRead>(`/api/v1/documents/${id}/index?force=${force}`, {
        method: "POST",
      }),
    indexingStatus: (id: string) =>
      apiFetch<DocumentIndexingStatusRead>(`/api/v1/documents/${id}/indexing-status`),
    pages: (id: string, limit = 100, offset = 0) =>
      apiFetch<PaginatedResponse<DocumentPageRead>>(
        `/api/v1/documents/${id}/pages?limit=${limit}&offset=${offset}`
      ),
    segments: (id: string) =>
      apiFetch<DocumentSegmentRead[]>(`/api/v1/documents/${id}/segments`),
    metadata: (id: string) =>
      apiFetch<DocumentMetadataRead[]>(`/api/v1/documents/${id}/metadata`),
    findings: (id: string) =>
      apiFetch<ComplianceFindingsListResponse>(`/api/v1/documents/${id}/findings`),
    chunks: (id: string, limit = 100, offset = 0) =>
      apiFetch<PaginatedResponse<DocumentChunkRead>>(
        `/api/v1/documents/${id}/chunks?limit=${limit}&offset=${offset}`
      ),
    fileUrl: (id: string, download = false) =>
      `/api/v1/documents/${id}/file?download=${download}${activeWorkspaceId ? `&workspace_id=${encodeURIComponent(activeWorkspaceId)}` : ""}`,
  },

  jobs: {
    list: (params: { document_id?: string; limit?: number } = {}) => {
      const qs = new URLSearchParams();
      if (params.document_id) qs.set("document_id", params.document_id);
      if (params.limit) qs.set("limit", String(params.limit));
      return apiFetch<PaginatedResponse<ProcessingJobRead>>(`/api/v1/jobs?${qs.toString()}`);
    },
    get: (jobId: string) => apiFetch<ProcessingJobRead>(`/api/v1/jobs/${jobId}`),
    retry: (jobId: string) =>
      apiFetch<ProcessingJobRead>(`/api/v1/jobs/${jobId}/retry`, { method: "POST" }),
  },

  compliance: {
    listFindings: (
      params: {
        document_id?: string;
        severity?: string;
        review_status?: string;
        limit?: number;
        offset?: number;
      } = {}
    ) => {
      const qs = new URLSearchParams();
      Object.entries(params).forEach(([k, v]) => {
        if (v !== undefined && v !== null && v !== "") qs.set(k, String(v));
      });
      return apiFetch<ComplianceFindingsListResponse>(
        `/api/v1/compliance/findings?${qs.toString()}`
      );
    },
    reviewFinding: (
      findingId: string,
      payload: { review_status: string; reviewer_notes?: string }
    ) =>
      apiFetch<ComplianceFindingRead>(`/api/v1/compliance/findings/${findingId}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
    listRules: () => apiFetch<ComplianceRuleRead[]>("/api/v1/compliance/rules"),
    updateRule: (
      ruleKey: string,
      payload: { enabled?: boolean; severity?: string; parameters?: Record<string, unknown> }
    ) =>
      apiFetch<ComplianceRuleRead>(`/api/v1/compliance/rules/${ruleKey}`, {
        method: "PATCH",
        body: JSON.stringify(payload),
      }),
  },

  rag: {
    search: (payload: { query: string; strategy?: string; top_k?: number }) =>
      apiFetch<SemanticSearchResponse>("/api/v1/rag/search", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    query: (payload: RAGQueryRequest) =>
      apiFetch<RAGQueryResponse>("/api/v1/rag/query", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    listQueries: (limit = 30, offset = 0) =>
      apiFetch<PaginatedResponse<RAGQueryResponse>>(
        `/api/v1/rag/queries?limit=${limit}&offset=${offset}`
      ),
    getQuery: (queryId: string) => apiFetch<RAGQueryResponse>(`/api/v1/rag/queries/${queryId}`),
    getTrace: (traceOrQueryId: string) =>
      apiFetch<RetrievalTraceRead>(`/api/v1/rag/traces/${traceOrQueryId}`),
  },

  evaluations: {
    listComparative: (limit = 20) =>
      apiFetch<PaginatedResponse<ComparativeEvaluationRunRead>>(
        `/api/v1/evaluations/comparative?limit=${limit}`
      ),
    runComparative: (payload: {
      strategies?: string[];
      final_top_k?: number;
      rerank_candidates?: number;
    }) =>
      apiFetch<ComparativeEvaluationRunRead>("/api/v1/evaluations/comparative", {
        method: "POST",
        body: JSON.stringify(payload),
      }),
    listRetrieval: (limit = 20) =>
      apiFetch<PaginatedResponse<RetrievalEvaluationRunRead>>(
        `/api/v1/evaluations/retrieval?limit=${limit}`
      ),
    listOCR: (limit = 20) =>
      apiFetch<PaginatedResponse<OCRBenchmarkRunRead>>(
        `/api/v1/benchmarks/ocr?limit=${limit}`
      ),
    runOCR: (engines: string[] = ["tesseract"]) =>
      apiFetch<OCRBenchmarkRunRead>("/api/v1/benchmarks/ocr", {
        method: "POST",
        body: JSON.stringify({ engines, preprocess: true }),
      }),
    referenceReport: () =>
      apiFetch<Record<string, unknown>>("/api/v1/evaluations/reference-report"),
    phase5Report: () =>
      apiFetch<Record<string, unknown>>("/api/v1/evaluations/phase5-report"),
  },

  observability: {
    metrics: () => apiFetch<Record<string, unknown>>("/api/v1/observability/metrics"),
  },
};
