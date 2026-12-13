export type WorkspaceRole = "owner" | "analyst" | "viewer";

export type RetrievalStrategy =
  | "keyword"
  | "vector"
  | "metadata_filtered"
  | "hybrid_rrf"
  | "hybrid_rerank"
  | "adaptive";

export type SemanticVerificationStatus =
  | "supported"
  | "partially_supported"
  | "unsupported"
  | "contradicted"
  | "insufficient_evidence"
  | "verification_unavailable";

export interface PaginatedResponse<T> {
  items: T[];
  total: number;
  limit: number;
  offset: number;
}

export interface ApiErrorPayload {
  code: string;
  message: string;
  details?: Record<string, unknown>;
}

export interface UserRead {
  id: string;
  email: string;
  display_name: string;
  is_active: boolean;
  created_at: string;
}

export interface WorkspaceMembershipSummary {
  workspace_id: string;
  workspace_name: string;
  workspace_slug: string;
  workspace_description?: string | null;
  role: WorkspaceRole;
  permissions: string[];
}

export interface AuthResponse {
  user: UserRead;
  csrf_token: string;
  memberships: WorkspaceMembershipSummary[];
}

export interface AuthSessionRead {
  id: string;
  user_agent?: string | null;
  ip_address?: string | null;
  expires_at: string;
  revoked_at?: string | null;
  created_at: string;
  last_seen_at: string;
  is_current: boolean;
}

export interface WorkspaceRead {
  id: string;
  name: string;
  slug: string;
  description?: string | null;
  created_at: string;
  updated_at: string;
  role?: WorkspaceRole | null;
  permissions: string[];
}

export interface WorkspaceMemberRead {
  membership_id: string;
  workspace_id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: WorkspaceRole;
  is_active: boolean;
  created_at: string;
  updated_at: string;
}

export interface WorkspaceInvitationRead {
  id: string;
  workspace_id: string;
  email: string;
  role: WorkspaceRole;
  expires_at: string;
  accepted_at?: string | null;
  created_at: string;
  invitation_token?: string | null;
}

export interface AuditEventRead {
  id: string;
  workspace_id?: string | null;
  actor_user_id?: string | null;
  actor_email?: string | null;
  action: string;
  resource_type: string;
  resource_id?: string | null;
  outcome: string;
  details: Record<string, unknown>;
  created_at: string;
}

export interface WorkspaceDashboardRead {
  workspace_id: string;
  workspace_name: string;
  workspace_slug: string;
  role: string;
  total_documents: number;
  processed_documents: number;
  indexed_documents: number;
  needs_attention_documents: number;
  total_segments: number;
  open_findings: number;
  high_severity_findings: number;
  status_distribution: Record<string, number>;
  doc_type_distribution: Record<string, number>;
  compliance_severity_distribution: Record<string, number>;
  recent_queries: Array<{
    query_id: string;
    question: string;
    answer_status: string;
    strategy: string;
    created_at: string;
  }>;
  recent_jobs: Array<{
    job_id: string;
    document_id: string;
    filename: string;
    stage: string;
    status: string;
    created_at: string;
  }>;
  recent_audit_events: Array<{
    id: string;
    action: string;
    actor_email?: string | null;
    resource_type: string;
    outcome: string;
    created_at: string;
  }>;
}

export interface DocumentRead {
  id: string;
  workspace_id: string;
  filename: string;
  original_filename: string;
  content_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  page_count: number;
  status: string;
  error_message?: string | null;
  indexing_status: string;
  indexing_error?: string | null;
  indexed_at?: string | null;
  created_at: string;
  updated_at: string;
  title?: string | null;
  doc_type?: string | null;
  doc_identifier?: string | null;
  revision_number?: string | null;
  open_finding_count: number;
  high_severity_finding_count: number;
}

export interface DocumentDetailRead extends DocumentRead {
  storage_uri: string;
  segment_count: number;
  finding_count: number;
  latest_job_id?: string | null;
  latest_job_status?: string | null;
  latest_job_stage?: string | null;
}

export interface DocumentUploadItemResult {
  filename: string;
  status: "queued" | "duplicate" | "rejected";
  document_id?: string | null;
  duplicate_of_document_id?: string | null;
  job_id?: string | null;
  sha256_hash?: string | null;
  page_count?: number | null;
  error?: string | null;
}

export interface DocumentUploadResponse {
  workspace_id: string;
  results: DocumentUploadItemResult[];
}

export interface DocumentPageRead {
  id: string;
  document_id: string;
  page_number: number;
  extracted_text: string;
  extraction_method: string;
  quality_score: number;
  ocr_used: boolean;
  char_count: number;
  word_count: number;
  warnings: string[];
  error_message?: string | null;
}

export interface DocumentSegmentRead {
  id: string;
  document_id: string;
  segment_index: number;
  start_page: number;
  end_page: number;
  doc_type: string;
  classification_confidence: number;
  classification_rationale: string;
  boundary_confidence: number;
  needs_review: boolean;
  boundary_evidence: Array<Record<string, unknown>>;
}

export interface ExtractedFieldSchema {
  value?: string | null;
  source_page?: number | null;
  supporting_text?: string | null;
  extraction_method: string;
  validation_status: string;
  conflicts: Array<Record<string, unknown>>;
}

export interface DocumentMetadataRead {
  id: string;
  document_id: string;
  segment_id: string;
  doc_type?: string | null;
  title?: string | null;
  doc_identifier?: string | null;
  organization?: string | null;
  vendor_name?: string | null;
  manufacturer?: string | null;
  revision_number?: string | null;
  effective_date?: string | null;
  expiration_date?: string | null;
  review_date?: string | null;
  approval_info?: string | null;
  validation_status: string;
  validation_errors: string[];
  field_details: Record<string, ExtractedFieldSchema>;
}

export interface DocumentIndexingStatusRead {
  document_id: string;
  extraction_status: string;
  indexing_status: string;
  indexing_error?: string | null;
  indexed_at?: string | null;
  chunk_count: number;
  embedding_model?: string | null;
  embedding_version?: string | null;
  chunking_version?: string | null;
}

export interface DocumentChunkRead {
  id: string;
  workspace_id: string;
  document_id: string;
  segment_id: string;
  chunk_index: number;
  start_page: number;
  end_page: number;
  page_numbers: number[];
  doc_type: string;
  chunk_text: string;
  token_count: number;
  content_hash: string;
  chunking_version: string;
  embedding_model: string;
  embedding_version: string;
  metadata_snapshot: Record<string, unknown>;
  created_at: string;
}

export interface ProcessingJobRead {
  id: string;
  document_id: string;
  workspace_id: string;
  stage: string;
  status: string;
  retry_count: number;
  max_retries: number;
  error_message?: string | null;
  timings: Record<string, number>;
  created_at: string;
  started_at?: string | null;
  completed_at?: string | null;
}

export interface ComplianceFindingRead {
  id: string;
  rule_key: string;
  document_id: string;
  segment_id?: string | null;
  severity: string;
  explanation: string;
  supporting_evidence?: string | null;
  source_page?: number | null;
  review_status: string;
  reviewer_notes?: string | null;
  is_deterministic: boolean;
  created_at: string;
  updated_at: string;
}

export interface ComplianceFindingsListResponse {
  items: ComplianceFindingRead[];
  total: number;
  limit: number;
  offset: number;
  disclaimer: string;
}

export interface ComplianceRuleRead {
  id: string;
  rule_key: string;
  name: string;
  description: string;
  parameters: Record<string, unknown>;
  severity: string;
  enabled: boolean;
}

export interface RetrievedChunkRead {
  chunk_id: string;
  document_id: string;
  segment_id: string;
  document_title?: string | null;
  doc_identifier?: string | null;
  doc_type: string;
  start_page: number;
  end_page: number;
  page_numbers: number[];
  text: string;
  similarity_score: number;
  cosine_distance?: number | null;
  keyword_score?: number | null;
  rrf_score?: number | null;
  rerank_score?: number | null;
  vector_rank?: number | null;
  keyword_rank?: number | null;
  rrf_rank?: number | null;
  rerank_rank?: number | null;
  retrieval_sources: string[];
  matching_evidence: string[];
  metadata: Record<string, unknown>;
  embedding_model: string;
  embedding_version: string;
}

export interface RetrievalTraceRead {
  trace_id?: string | null;
  message_id?: string | null;
  workspace_id: string;
  strategy: string;
  applied_filters: Record<string, unknown>;
  inferred_filters: Record<string, unknown>;
  stage_latencies: Record<string, number>;
  candidate_counts: Record<string, number>;
  model_versions: Record<string, string | null>;
  ranking_comparison: Array<Record<string, unknown>>;
  excluded_candidates: Array<Record<string, unknown>>;
  fallback_used: boolean;
  warnings: string[];
  errors: string[];
  created_at?: string | null;
}

export interface SemanticSearchResponse {
  workspace_id: string;
  query: string;
  strategy: string;
  results: RetrievedChunkRead[];
  total: number;
  retrieval_latency_ms: number;
  embedding_model: string;
  embedding_version: string;
  reranker_model?: string | null;
  rerank_fallback_used: boolean;
  trace?: RetrievalTraceRead | null;
  similarity_note: string;
}

export interface RAGCitationRead {
  citation_id?: string | null;
  chunk_id?: string | null;
  document_id?: string | null;
  segment_id?: string | null;
  document_title?: string | null;
  doc_identifier?: string | null;
  start_page?: number | null;
  end_page?: number | null;
  page_numbers: number[];
  supporting_excerpt: string;
  verification_status: "valid_reference" | "rejected_invalid_citation";
  verification_note: string;
  claim_text?: string | null;
  semantic_status: SemanticVerificationStatus;
  semantic_explanation?: string | null;
  deterministic_checks: Record<string, unknown>;
}

export interface RAGQueryRequest {
  question: string;
  strategy?: RetrievalStrategy;
  top_k?: number;
  min_similarity?: number;
  rerank_candidates?: number;
  apply_inferred_filters?: boolean;
  semantic_verification_mode?: "hybrid" | "deterministic" | "disabled";
  doc_type?: string;
  doc_identifier?: string;
  organization?: string;
  revision_number?: string;
  compliance_status?: "has_findings" | "open_findings" | "high_severity" | "clean";
  document_ids?: string[];
}

export interface RAGQueryResponse {
  query_id: string;
  conversation_id: string;
  workspace_id: string;
  question: string;
  strategy: string;
  answer: string;
  original_answer?: string | null;
  answer_status: "answered" | "partially_supported" | "insufficient_evidence" | "error";
  citations: RAGCitationRead[];
  retrieved_sources: RetrievedChunkRead[];
  retrieval_latency_ms: number;
  generation_latency_ms: number;
  verification_latency_ms: number;
  embedding_model: string;
  embedding_version: string;
  reranker_model?: string | null;
  llm_provider?: string | null;
  llm_model?: string | null;
  token_usage: Record<string, unknown>;
  verification_summary: Record<string, unknown>;
  trace?: RetrievalTraceRead | null;
  warnings: string[];
  limitations: string[];
  disclaimer: string;
  created_at: string;
}

export interface StrategyBenchmarkMetrics {
  strategy: string;
  answerable_questions: number;
  unanswerable_questions: number;
  recall_at_1?: number | null;
  recall_at_3?: number | null;
  recall_at_5?: number | null;
  recall_at_10?: number | null;
  precision_at_1?: number | null;
  precision_at_3?: number | null;
  precision_at_5?: number | null;
  precision_at_10?: number | null;
  mrr?: number | null;
  ndcg_at_5?: number | null;
  ndcg_at_10?: number | null;
  hit_rate_at_5?: number | null;
  mean_latency_ms: number;
  median_latency_ms: number;
  p95_latency_ms: number;
  mean_rerank_overhead_ms: number;
  workspace_isolation_pass_rate?: number | null;
  unanswerable_empty_rate?: number | null;
  notes?: string | null;
}

export interface ComparativeEvaluationRunRead {
  id: string;
  workspace_id?: string | null;
  suite: string;
  dataset_version: string;
  config_snapshot: Record<string, unknown>;
  strategy_summaries: Record<string, StrategyBenchmarkMetrics>;
  summary_metrics: Record<string, unknown>;
  status: string;
  created_at: string;
}

export interface OCRBenchmarkRunRead {
  id: string;
  workspace_id?: string | null;
  suite: string;
  dataset_version: string;
  config_snapshot: Record<string, unknown>;
  summary_metrics: Record<string, unknown>;
  status: string;
  notes?: string | null;
  created_at: string;
}

export interface RetrievalEvaluationRunRead {
  id: string;
  workspace_id?: string | null;
  suite: string;
  dataset_version: string;
  config_snapshot: Record<string, unknown>;
  summary_metrics: Record<string, unknown>;
  status: string;
  created_at: string;
}
