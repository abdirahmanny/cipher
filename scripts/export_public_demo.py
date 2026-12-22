"""Reproducible Phase 6 Sanitized Public Demonstration Export Pipeline.

Exports a curated synthetic document showcase, real persisted processing/OCR/compliance
outputs, real multi-strategy retrieval traces, optional paced Gemini QA outputs, and
Phase 5 benchmark summaries from Cipher Core into frontend/public/demo-data/ and
frontend/public/demo-pdfs/ for standalone zero-backend Cipher Live deployments.

Strictly excludes user accounts, emails, password hashes, session tokens, API keys,
audit events, local filesystem paths, and private workspace identifiers.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
import time
import uuid
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, "/app")

from sqlalchemy import func, select

from app.core.config import get_settings
from app.core.database import get_session_factory
from app.models.compliance import ComplianceFinding
from app.models.document import (
    Document,
    DocumentMetadata,
    DocumentPage,
    DocumentSegment,
)
from app.models.ocr import OCRResult
from app.models.rag import DocumentChunk
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.embeddings.factory import get_embedding_provider
from app.services.ingestion.storage import LocalStorageBackend
from app.services.llm.factory import get_llm_provider
from app.services.rag.service import RAGService
from app.services.retrieval.service import SemanticRetrievalService

FIXTURE_VERSION = "cipher-public-demo-v1"

# Curated showcase spanning digital, bundled, OCR/mixed, conflicting, expired, revisioned, and adversarial docs
CURATED_DOCS: list[tuple[str, str, str]] = [
    ("cipher-demo", "01_digital_coa_novabiologics.pdf", "Digital Certificate of Analysis (Baseline Rev 1)"),
    ("cipher-demo", "09_coa_novabiologics_rev2.pdf", "Revisioned Certificate of Analysis (Rev 2 Assay Update)"),
    ("cipher-demo", "05_bundled_regulatory_packet.pdf", "Multi-Document Bundled Packet (5 Pages, Logical Splits)"),
    ("cipher-demo", "07_conflicting_metadata_coa.pdf", "Conflicting Metadata & Competing Specification Values"),
    ("cipher-demo", "08_expired_vendor_certificate.pdf", "Expired Vendor Certificate (Deterministic Compliance Finding)"),
    ("cipher-demo", "11_manufacturing_record_vanguard_rev3.pdf", "Manufacturing Batch Record (Yield & Deviation Evidence)"),
    ("cipher-demo", "15_adversarial_injection_notice.pdf", "Adversarial Prompt-Injection Security Test Notice"),
    ("phase5-eval-ws", "doc_055_safety_data_sheet_ocr_mixed.pdf", "Mixed Digital + Scanned SDS (Tesseract OCR Page 2)"),
    ("phase5-eval-ws", "doc_103_revision_notice_ocr_clean.pdf", "Scanned Revision Notice (Full Tesseract OCR Extraction)"),
]

CURATED_QUESTIONS: list[dict[str, Any]] = [
    {
        "question_id": "demo_q_exact_id",
        "category": "Exact Identifier Lookup",
        "workspace_slug": "cipher-demo",
        "strategy": "hybrid_rrf",
        "question": "What is the Assay Purity HPLC result and batch number for COA-NVB-2026-014?",
    },
    {
        "question_id": "demo_q_multi_doc",
        "category": "Multi-Document Comparison",
        "workspace_slug": "cipher-demo",
        "strategy": "hybrid_rerank",
        "question": "Compare the HPLC assay purity results between COA-NVB-2026-014 and COA-NVB-2026-014-R2.",
    },
    {
        "question_id": "demo_q_numeric_date",
        "category": "Numeric & Date Extraction",
        "workspace_slug": "cipher-demo",
        "strategy": "hybrid_rrf",
        "question": "What yield, purity, or revision details are recorded in Vanguard Excipient Works BMR-VNG-2026-518?",
    },
    {
        "question_id": "demo_q_semantic",
        "category": "Semantic & OCR Retrieval",
        "workspace_slug": "phase5-eval-ws",
        "strategy": "adaptive",
        "question": "What HPLC-UV purity and USP residual moisture measurements were extracted from scanned page 2 of Stopper Elastomer SE-20 (SDS-P5-0055)?",
    },
    {
        "question_id": "demo_q_compliance",
        "category": "Compliance Analysis",
        "workspace_slug": "cipher-demo",
        "strategy": "hybrid_rrf",
        "question": "Which vendor certificate expired in VC-EXP-2020-044 and what effective or expiration dates are recorded?",
    },
    {
        "question_id": "demo_q_conflict",
        "category": "Conflicting Evidence",
        "workspace_slug": "cipher-demo",
        "strategy": "hybrid_rerank",
        "question": "What conflicting effective dates, assay values, or metadata appear in COA-CONF-2026-101?",
    },
    {
        "question_id": "demo_q_insufficient",
        "category": "Insufficient Evidence",
        "workspace_slug": "cipher-demo",
        "strategy": "hybrid_rerank",
        "question": "What is the endotoxin limit for Synthetic Cryo-Polymer Lot CRYO-Z99-NONEXISTENT?",
    },
]

FORBIDDEN_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"@cipher\.local", re.IGNORECASE),
    re.compile(r"CipherDevDemo", re.IGNORECASE),
    re.compile(r"cipher_local_dev", re.IGNORECASE),
    re.compile(r"GEMINI_API_KEY\s*=\s*\S+", re.IGNORECASE),
    re.compile(r"AIza[0-9A-Za-z_-]{20,}"),
    re.compile(r"AQ\.Ab8RN6", re.IGNORECASE),
    re.compile(r"password_hash|token_hash|csrf_token_hash|auth_sessions", re.IGNORECASE),
    re.compile(r"postgresql\+psycopg://", re.IGNORECASE),
    re.compile(r"/app/local_storage", re.IGNORECASE),
    re.compile(r"C:\\\\Users|C:/Users", re.IGNORECASE),
]


def sanitize_public_payload(obj: Any) -> Any:
    """Recursively scrub any accidental local filesystem references or secrets."""
    if isinstance(obj, dict):
        return {k: sanitize_public_payload(v) for k, v in obj.items() if k not in {"password_hash", "token_hash", "storage_uri", "actor_email"}}
    if isinstance(obj, list):
        return [sanitize_public_payload(v) for v in obj]
    if isinstance(obj, str):
        cleaned = obj.replace("/app/local_storage", "[private-storage]")
        return cleaned
    return obj


def validate_public_bundle(
    payloads: dict[str, Any],
    pdf_dir: Path,
    expected_pdfs: dict[str, str],
) -> None:
    """Assert zero PII/secrets/private keys exist and all public PDF assets resolve cleanly."""
    serialized = json.dumps(payloads)
    for pat in FORBIDDEN_PATTERNS:
        m = pat.search(serialized)
        if m:
            raise ValueError(f"Sanitization check failed: forbidden pattern '{m.group(0)}' detected in public export.")

    for fname, expected_sha in expected_pdfs.items():
        pdf_path = pdf_dir / fname
        if not pdf_path.is_file():
            raise ValueError(f"Missing public demo PDF asset: {pdf_path}")
        actual_sha = hashlib.sha256(pdf_path.read_bytes()).hexdigest()
        if actual_sha != expected_sha:
            raise ValueError(f"Checksum mismatch for public PDF {fname}")


def export_demo_bundle(*, run_live_rag: bool = True, reuse_existing_qa: bool = False) -> dict[str, Any]:
    settings = get_settings()
    storage = LocalStorageBackend(settings.storage_path)
    out_manifest_dir = Path("/app/evaluation/public_demo") if Path("/app/evaluation").is_dir() else (Path(__file__).resolve().parents[1] / "evaluation" / "public_demo")
    out_data_dir = out_manifest_dir / "demo-data"
    out_pdf_dir = out_manifest_dir / "demo-pdfs"
    out_data_dir.mkdir(parents=True, exist_ok=True)
    out_pdf_dir.mkdir(parents=True, exist_ok=True)
    out_manifest_dir.mkdir(parents=True, exist_ok=True)

    existing_qa_by_id: dict[str, Any] = {}
    existing_intel_path = out_data_dir / "intelligence.json"
    if reuse_existing_qa and existing_intel_path.is_file():
        for prev in json.loads(existing_intel_path.read_text(encoding="utf-8")).get("items", []):
            if prev.get("question_id") and prev.get("qa_response"):
                existing_qa_by_id[str(prev["question_id"])] = prev["qa_response"]

    emb_provider = get_embedding_provider(settings)
    llm_provider = None
    if run_live_rag:
        try:
            llm_provider = get_llm_provider(settings)
        except Exception as exc:
            raise RuntimeError(f"Cannot export real RAG showcase answers without configured LLM: {exc}") from exc

    with get_session_factory()() as db:
        ws_repo = WorkspaceRepository(db)
        ws_map = {}
        for slug in ("cipher-demo", "phase5-eval-ws"):
            ws = ws_repo.get_by_slug(slug)
            if ws is None:
                raise RuntimeError(f"Required workspace '{slug}' not found in PostgreSQL.")
            ws_map[slug] = ws

        exported_docs: list[dict[str, Any]] = []
        exported_findings: list[dict[str, Any]] = []
        doc_by_id: dict[str, dict[str, Any]] = {}
        expected_pdfs: dict[str, str] = {}
        doc_type_counter: Counter[str] = Counter()
        status_counter: Counter[str] = Counter()
        severity_counter: Counter[str] = Counter()
        total_chunks_in_subset = 0

        for ws_slug, filename, showcase_role in CURATED_DOCS:
            ws = ws_map[ws_slug]
            doc = db.scalar(
                select(Document).where(
                    Document.workspace_id == ws.id,
                    Document.original_filename == filename,
                )
            )
            if doc is None:
                raise RuntimeError(f"Curated demo document '{filename}' not found in '{ws_slug}'.")

            # Copy actual PDF file to frontend/public/demo-pdfs/
            src_pdf_path = storage.resolve_path(doc.storage_uri)
            if not src_pdf_path.is_file():
                raise RuntimeError(f"Stored PDF missing at private storage for '{filename}'.")
            dst_pdf = out_pdf_dir / doc.original_filename
            shutil.copy2(src_pdf_path, dst_pdf)
            expected_pdfs[doc.original_filename] = doc.sha256_hash

            pages = list(
                db.scalars(
                    select(DocumentPage)
                    .where(DocumentPage.document_id == doc.id)
                    .order_by(DocumentPage.page_number.asc())
                ).all()
            )
            ocr_rows = list(
                db.scalars(
                    select(OCRResult)
                    .where(OCRResult.document_id == doc.id)
                    .order_by(OCRResult.page_number.asc())
                ).all()
            )
            ocr_by_page = {r.page_number: r for r in ocr_rows}

            segments = list(
                db.scalars(
                    select(DocumentSegment)
                    .where(DocumentSegment.document_id == doc.id)
                    .order_by(DocumentSegment.segment_index.asc())
                ).all()
            )
            metadata_rows = list(
                db.scalars(
                    select(DocumentMetadata)
                    .where(DocumentMetadata.document_id == doc.id)
                    .order_by(DocumentMetadata.created_at.asc())
                ).all()
            )
            chunks = list(
                db.scalars(
                    select(DocumentChunk)
                    .where(DocumentChunk.document_id == doc.id)
                    .order_by(DocumentChunk.chunk_index.asc())
                    .limit(8)
                ).all()
            )
            doc_chunk_count = int(
                db.scalar(select(func.count()).where(DocumentChunk.document_id == doc.id)) or 0
            )
            total_chunks_in_subset += doc_chunk_count

            findings = list(
                db.scalars(
                    select(ComplianceFinding)
                    .where(ComplianceFinding.document_id == doc.id)
                    .order_by(ComplianceFinding.created_at.asc())
                ).all()
            )

            primary_meta = metadata_rows[0] if metadata_rows else None
            primary_seg = segments[0] if segments else None
            doc_type = (primary_meta.doc_type if primary_meta else None) or (
                primary_seg.doc_type if primary_seg else "unknown"
            )
            doc_type_counter[doc_type] += 1
            status_counter[doc.status] += 1

            high_sev_count = sum(
                1 for f in findings if f.review_status == "OPEN" and f.severity in ("high", "critical")
            )
            open_finding_count = sum(1 for f in findings if f.review_status == "OPEN")

            doc_record = {
                "id": str(doc.id),
                "source_dataset": ws_slug,
                "showcase_role": showcase_role,
                "filename": doc.original_filename,
                "original_filename": doc.original_filename,
                "pdf_public_url": f"/demo-pdfs/{doc.original_filename}",
                "content_type": doc.content_type,
                "file_size_bytes": doc.file_size_bytes,
                "sha256_hash": doc.sha256_hash,
                "page_count": doc.page_count,
                "status": doc.status,
                "indexing_status": doc.indexing_status,
                "title": primary_meta.title if primary_meta else doc.original_filename,
                "doc_type": doc_type,
                "doc_identifier": primary_meta.doc_identifier if primary_meta else None,
                "revision_number": primary_meta.revision_number if primary_meta else None,
                "organization": primary_meta.organization if primary_meta else None,
                "effective_date": primary_meta.effective_date.isoformat() if (primary_meta and primary_meta.effective_date) else None,
                "expiration_date": primary_meta.expiration_date.isoformat() if (primary_meta and primary_meta.expiration_date) else None,
                "open_finding_count": open_finding_count,
                "high_severity_finding_count": high_sev_count,
                "chunk_count": doc_chunk_count,
                "ocr_pages_count": sum(1 for p in pages if p.ocr_used),
                "created_at": doc.created_at.isoformat(),
                "pages": [
                    {
                        "id": str(p.id),
                        "page_number": p.page_number,
                        "extracted_text": p.extracted_text,
                        "extraction_method": p.extraction_method,
                        "quality_score": p.quality_score,
                        "ocr_used": p.ocr_used,
                        "ocr_engine": ocr_by_page[p.page_number].engine_name if p.page_number in ocr_by_page else None,
                        "ocr_confidence": ocr_by_page[p.page_number].confidence if p.page_number in ocr_by_page else None,
                        "ocr_latency_ms": ocr_by_page[p.page_number].latency_ms if p.page_number in ocr_by_page else None,
                        "char_count": p.char_count,
                        "word_count": p.word_count,
                        "warnings": p.warnings or [],
                    }
                    for p in pages
                ],
                "segments": [
                    {
                        "id": str(s.id),
                        "segment_index": s.segment_index,
                        "start_page": s.start_page,
                        "end_page": s.end_page,
                        "doc_type": s.doc_type,
                        "classification_confidence": s.classification_confidence,
                        "classification_rationale": s.classification_rationale,
                        "boundary_confidence": s.boundary_confidence,
                        "needs_review": s.needs_review,
                        "boundary_evidence": s.boundary_evidence or [],
                    }
                    for s in segments
                ],
                "metadata": [
                    {
                        "id": str(m.id),
                        "segment_id": str(m.segment_id),
                        "doc_type": m.doc_type,
                        "title": m.title,
                        "doc_identifier": m.doc_identifier,
                        "organization": m.organization,
                        "vendor_name": m.vendor_name,
                        "manufacturer": m.manufacturer,
                        "revision_number": m.revision_number,
                        "effective_date": m.effective_date.isoformat() if m.effective_date else None,
                        "expiration_date": m.expiration_date.isoformat() if m.expiration_date else None,
                        "review_date": m.review_date.isoformat() if m.review_date else None,
                        "approval_info": m.approval_info,
                        "validation_status": m.validation_status,
                        "validation_errors": m.validation_errors or [],
                        "field_details": m.field_details or {},
                    }
                    for m in metadata_rows
                ],
                "chunks": [
                    {
                        "id": str(c.id),
                        "segment_id": str(c.segment_id),
                        "chunk_index": c.chunk_index,
                        "start_page": c.start_page,
                        "end_page": c.end_page,
                        "page_numbers": c.page_numbers or [],
                        "doc_type": c.doc_type,
                        "chunk_text": c.chunk_text,
                        "token_count": c.token_count,
                        "content_hash": c.content_hash,
                        "chunking_version": c.chunking_version,
                        "embedding_model": c.embedding_model,
                    }
                    for c in chunks
                ],
                "findings": [],
            }

            for f in findings:
                severity_counter[f.severity] += 1
                f_obj = {
                    "id": str(f.id),
                    "document_id": str(f.document_id),
                    "document_filename": doc.original_filename,
                    "document_title": doc_record["title"],
                    "doc_identifier": doc_record["doc_identifier"],
                    "segment_id": str(f.segment_id) if f.segment_id else None,
                    "rule_key": f.rule_key,
                    "severity": f.severity,
                    "explanation": f.explanation,
                    "supporting_evidence": f.supporting_evidence,
                    "source_page": f.source_page,
                    "review_status": f.review_status,
                    "reviewer_notes": f.reviewer_notes,
                    "is_deterministic": bool(f.is_deterministic),
                    "created_at": f.created_at.isoformat(),
                }
                doc_record["findings"].append(f_obj)
                exported_findings.append(f_obj)

            exported_docs.append(doc_record)
            doc_by_id[str(doc.id)] = doc_record

        # 2. Export real RAG answers & multi-strategy retrieval trace comparisons
        ret_svc = SemanticRetrievalService(db, settings, embedding_provider=emb_provider)
        rag_svc = (
            RAGService(db, settings, embedding_provider=emb_provider, llm_provider=llm_provider)
            if llm_provider is not None
            else None
        )
        curated_id_set = {uuid.UUID(d["id"]) for d in exported_docs}

        intelligence_examples: list[dict[str, Any]] = []
        for idx, qspec in enumerate(CURATED_QUESTIONS):
            ws = ws_map[qspec["workspace_slug"]]
            ws_doc_ids = [uuid.UUID(d["id"]) for d in exported_docs if d["source_dataset"] == qspec["workspace_slug"]]
            print(f"[{idx+1}/{len(CURATED_QUESTIONS)}] Exporting RAG + traces for {qspec['question_id']}...", flush=True)

            # Capture real retrieval-only traces across strategies over the curated workspace slice
            strategy_traces: dict[str, Any] = {}
            for strat in ("keyword", "vector", "hybrid_rrf", "hybrid_rerank", "adaptive"):
                s_res = ret_svc.search(
                    workspace_id=ws.id,
                    query=qspec["question"],
                    strategy=strat,  # type: ignore[arg-type]
                    top_k=5,
                    min_similarity=0.0,
                    rerank_candidates=10,
                    document_ids=ws_doc_ids if qspec["workspace_slug"] == "phase5-eval-ws" else None,
                    use_cache=False,
                )
                strategy_traces[strat] = {
                    "strategy": s_res.strategy,
                    "retrieval_latency_ms": s_res.retrieval_latency_ms,
                    "reranker_model": s_res.reranker_model,
                    "rerank_fallback_used": s_res.rerank_fallback_used,
                    "trace": s_res.trace.model_dump(mode="json") if s_res.trace else None,
                    "top_results": [
                        {
                            "chunk_id": str(r.chunk_id),
                            "document_id": str(r.document_id),
                            "document_title": r.document_title,
                            "doc_identifier": r.doc_identifier,
                            "start_page": r.start_page,
                            "end_page": r.end_page,
                            "similarity_score": r.similarity_score,
                            "keyword_score": r.keyword_score,
                            "rrf_score": r.rrf_score,
                            "rerank_score": r.rerank_score,
                            "vector_rank": r.vector_rank,
                            "keyword_rank": r.keyword_rank,
                            "rrf_rank": r.rrf_rank,
                            "rerank_rank": r.rerank_rank,
                            "excerpt": r.text[:320],
                        }
                        for r in s_res.results
                    ],
                }

            qa_payload: dict[str, Any] | None = None
            if rag_svc is not None:
                if idx > 0 and getattr(llm_provider, "provider_name", "") == "gemini":
                    time.sleep(5.0)
                ans = rag_svc.answer_question(
                    workspace_id=ws.id,
                    question=qspec["question"],
                    strategy=qspec["strategy"],
                    top_k=5,
                    rerank_candidates=10,
                    document_ids=ws_doc_ids if qspec["workspace_slug"] == "phase5-eval-ws" else None,
                    semantic_verification_mode="deterministic",
                    persist=False,
                )
                qa_payload = json.loads(ans.model_dump_json())
                # Remove workspace_id UUID internal ref from public QA fixture
                qa_payload["workspace_id"] = "public-demo-workspace"
                # Filter citations to note whether referenced doc is in the public PDF viewer
                for cit in qa_payload.get("citations", []):
                    did = cit.get("document_id")
                    cit["in_public_library"] = bool(did and uuid.UUID(did) in curated_id_set)
            elif reuse_existing_qa:
                qa_payload = existing_qa_by_id.get(qspec["question_id"])

            intelligence_examples.append(
                {
                    "question_id": qspec["question_id"],
                    "category": qspec["category"],
                    "question": qspec["question"],
                    "primary_strategy": qspec["strategy"],
                    "qa_response": qa_payload,
                    "strategy_comparisons": strategy_traces,
                }
            )

    # 3. Export Overview + Evaluation snapshots (strictly honest subset vs full Phase 5 counts)
    reports_dir = Path(settings.EVALUATION_REPORTS_DIR)
    p5_summary = json.loads((reports_dir / "phase5_benchmark_summary.json").read_text(encoding="utf-8"))
    p5_live = json.loads((reports_dir / "phase5_live_gemini_eval.json").read_text(encoding="utf-8"))
    p5_load = json.loads((reports_dir / "phase5_load_test.json").read_text(encoding="utf-8"))
    p3_summary = json.loads((reports_dir / "phase3_benchmark_summary.json").read_text(encoding="utf-8"))

    overview_payload = {
        "fixture_version": FIXTURE_VERSION,
        "exported_at": datetime.now(UTC).isoformat(),
        "demo_workspace_name": "Cipher Live Public Showcase",
        "showcase_metrics": {
            "total_documents": len(exported_docs),
            "processed_documents": sum(1 for d in exported_docs if d["status"] in ("PROCESSED", "NEEDS_REVIEW")),
            "indexed_documents": sum(1 for d in exported_docs if d["indexing_status"] == "INDEXED"),
            "needs_attention_documents": sum(1 for d in exported_docs if d["status"] == "NEEDS_REVIEW"),
            "total_chunks": total_chunks_in_subset,
            "open_findings": sum(1 for f in exported_findings if f["review_status"] == "OPEN"),
            "high_severity_findings": sum(
                1 for f in exported_findings if f["review_status"] == "OPEN" and f["severity"] in ("high", "critical")
            ),
            "status_distribution": dict(status_counter),
            "doc_type_distribution": dict(doc_type_counter),
            "compliance_severity_distribution": dict(severity_counter),
        },
        "full_benchmark_scope": {
            "phase5_documents": 105,
            "phase5_chunks": 1553,
            "phase5_heldout_questions": 166,
            "phase5_compliance_cases": 105,
        },
    }

    evaluation_payload = {
        "fixture_version": FIXTURE_VERSION,
        "exported_at": datetime.now(UTC).isoformat(),
        "phase5": {
            "available": True,
            "framework_version": p5_summary.get("framework_version"),
            "generated_at": p5_summary.get("generated_at"),
            "heldout_retrieval": p5_summary.get("heldout_retrieval"),
            "hnsw_comparison": {
                "index_name": p5_summary.get("hnsw_comparison", {}).get("index_name"),
                "index_size_pretty": p5_summary.get("hnsw_comparison", {}).get("index_size_pretty"),
                "table_size_pretty": p5_summary.get("hnsw_comparison", {}).get("table_size_pretty"),
                "exact_cosine": p5_summary.get("hnsw_comparison", {}).get("exact_cosine"),
                "hnsw_ef_40": p5_summary.get("hnsw_comparison", {}).get("hnsw_ef_40"),
                "hnsw_ef_100": p5_summary.get("hnsw_comparison", {}).get("hnsw_ef_100"),
            },
            "reranker_and_adaptive": p5_summary.get("reranker_and_adaptive"),
            "cache_benchmark": p5_summary.get("cache_benchmark"),
            "generation_eval": p5_summary.get("generation_eval"),
            "compliance_eval": p5_summary.get("compliance_eval"),
            "ocr_di_eval": p5_summary.get("ocr_di_eval"),
            "adversarial_eval": p5_summary.get("adversarial_eval"),
            "live_gemini": p5_live,
            "load_test": {**p5_load, "available": True},
        },
        "phase3_reference": p3_summary,
    }

    raw_bundle = {
        "overview": sanitize_public_payload(overview_payload),
        "documents": sanitize_public_payload({"fixture_version": FIXTURE_VERSION, "items": exported_docs}),
        "intelligence": sanitize_public_payload({"fixture_version": FIXTURE_VERSION, "items": intelligence_examples}),
        "compliance": sanitize_public_payload({"fixture_version": FIXTURE_VERSION, "items": exported_findings}),
        "evaluation": sanitize_public_payload(evaluation_payload),
    }

    validate_public_bundle(raw_bundle, out_pdf_dir, expected_pdfs)

    for key, content in raw_bundle.items():
        (out_data_dir / f"{key}.json").write_text(json.dumps(content, indent=2), encoding="utf-8")

    manifest = {
        "fixture_version": FIXTURE_VERSION,
        "exported_at": datetime.now(UTC).isoformat(),
        "selection_methodology": (
            "9 synthetic regulatory PDFs curated across cipher-demo (7 core capability scenarios) "
            "and phase5-eval-ws (2 compact Tesseract OCR / mixed-layout PDFs), paired with 7 real "
            "RAG answers and multi-strategy PostgreSQL retrieval traces."
        ),
        "document_count": len(exported_docs),
        "pdf_total_bytes": sum((out_pdf_dir / f).stat().st_size for f in expected_pdfs),
        "json_total_bytes": sum((out_data_dir / f"{k}.json").stat().st_size for k in raw_bundle),
        "documents": [{"filename": d["original_filename"], "sha256": d["sha256_hash"], "role": d["showcase_role"]} for d in exported_docs],
        "sanitization_verified": True,
    }
    (out_manifest_dir / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Exported clean public bundle -> {out_data_dir} ({manifest['json_total_bytes']} JSON bytes, {manifest['pdf_total_bytes']} PDF bytes)", flush=True)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Export sanitized Cipher Live public demonstration fixtures.")
    parser.add_argument("--no-live-rag", action="store_true", help="Export retrieval traces without calling live Gemini.")
    parser.add_argument("--reuse-existing-qa", action="store_true", help="Reuse verified qa_response entries from existing intelligence.json when --no-live-rag is set.")
    args = parser.parse_args()
    export_demo_bundle(run_live_rag=not args.no_live_rag, reuse_existing_qa=args.reuse_existing_qa)


if __name__ == "__main__":
    main()
