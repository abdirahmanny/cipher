import type {
  DocumentMetadataRead,
  DocumentSegmentRead,
  RAGQueryResponse,
  RetrievalTraceRead,
} from "./api";

export interface DemoOverviewPayload {
  fixture_version: string;
  exported_at: string;
  demo_workspace_name: string;
  showcase_metrics: {
    total_documents: number;
    processed_documents: number;
    indexed_documents: number;
    needs_attention_documents: number;
    total_chunks: number;
    open_findings: number;
    high_severity_findings: number;
    status_distribution: Record<string, number>;
    doc_type_distribution: Record<string, number>;
    compliance_severity_distribution: Record<string, number>;
  };
  full_benchmark_scope: {
    phase5_documents: number;
    phase5_chunks: number;
    phase5_heldout_questions: number;
    phase5_compliance_cases: number;
  };
}

export interface DemoPageItem {
  id: string;
  page_number: number;
  extracted_text: string;
  extraction_method: string;
  quality_score: number;
  ocr_used: boolean;
  ocr_engine?: string | null;
  ocr_confidence?: number | null;
  ocr_latency_ms?: number | null;
  char_count: number;
  word_count: number;
  warnings: string[];
}

export interface DemoChunkItem {
  id: string;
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
}

export interface DemoFindingItem {
  id: string;
  document_id: string;
  document_filename: string;
  document_title?: string | null;
  doc_identifier?: string | null;
  segment_id?: string | null;
  rule_key: string;
  severity: string;
  explanation: string;
  supporting_evidence?: string | null;
  source_page?: number | null;
  review_status: string;
  reviewer_notes?: string | null;
  is_deterministic: boolean;
  created_at: string;
}

export interface DemoDocumentItem {
  id: string;
  source_dataset: string;
  showcase_role: string;
  filename: string;
  original_filename: string;
  pdf_public_url: string;
  content_type: string;
  file_size_bytes: number;
  sha256_hash: string;
  page_count: number;
  status: string;
  indexing_status: string;
  title?: string | null;
  doc_type?: string | null;
  doc_identifier?: string | null;
  revision_number?: string | null;
  organization?: string | null;
  effective_date?: string | null;
  expiration_date?: string | null;
  open_finding_count: number;
  high_severity_finding_count: number;
  chunk_count: number;
  ocr_pages_count: number;
  created_at: string;
  pages: DemoPageItem[];
  segments: Array<Omit<DocumentSegmentRead, "document_id">>;
  metadata: Array<Omit<DocumentMetadataRead, "document_id">>;
  chunks: DemoChunkItem[];
  findings: DemoFindingItem[];
}

export interface DemoStrategyTraceComparison {
  strategy: string;
  retrieval_latency_ms: number;
  reranker_model?: string | null;
  rerank_fallback_used: boolean;
  trace?: RetrievalTraceRead | null;
  top_results: Array<{
    chunk_id: string;
    document_id: string;
    document_title?: string | null;
    doc_identifier?: string | null;
    start_page: number;
    end_page: number;
    similarity_score: number;
    keyword_score?: number | null;
    rrf_score?: number | null;
    rerank_score?: number | null;
    vector_rank?: number | null;
    keyword_rank?: number | null;
    rrf_rank?: number | null;
    rerank_rank?: number | null;
    excerpt: string;
  }>;
}

export interface DemoIntelligenceItem {
  question_id: string;
  category: string;
  question: string;
  primary_strategy: string;
  qa_response: RAGQueryResponse | null;
  strategy_comparisons: Record<string, DemoStrategyTraceComparison>;
}
