import time
import traceback
import uuid
from datetime import UTC, datetime

from sqlalchemy.orm import Session

from app.core.cache import get_cache_registry
from app.core.config import Settings
from app.core.logging import get_logger, job_id_ctx
from app.core.metrics import get_telemetry
from app.models.compliance import ComplianceFinding
from app.models.document import DocumentMetadata, DocumentPage, DocumentSegment
from app.models.job import ProcessingJob
from app.models.ocr import OCRResult
from app.repositories.compliance_repo import ComplianceRepository
from app.repositories.document_repo import DocumentRepository
from app.repositories.job_repo import JobRepository
from app.services.classification.service import ClassificationService
from app.services.compliance.service import ComplianceService
from app.services.embeddings.base import EmbeddingProvider
from app.services.extraction.service import ExtractionService
from app.services.indexing.service import IndexingService
from app.services.ingestion.storage import LocalStorageBackend
from app.services.metadata.service import MetadataExtractionService
from app.services.segmentation.service import SegmentationService

logger = get_logger(__name__)


class DocumentPipelineOrchestrator:
    """Executes the end-to-end Phase 1 + Phase 2 document intelligence and indexing pipeline."""

    def __init__(
        self,
        db: Session,
        settings: Settings,
        storage: LocalStorageBackend,
        *,
        embedding_provider: EmbeddingProvider | None = None,
    ) -> None:
        self.db = db
        self.settings = settings
        self.storage = storage
        self.doc_repo = DocumentRepository(db)
        self.job_repo = JobRepository(db)
        self.compliance_repo = ComplianceRepository(db)
        self.extractor = ExtractionService(settings)
        self.segmenter = SegmentationService()
        self.classifier = ClassificationService()
        self.metadata_extractor = MetadataExtractionService()
        self.compliance_engine = ComplianceService(db, settings)
        self.embedding_provider = embedding_provider

    def run_job(self, job_id: uuid.UUID) -> ProcessingJob:
        token = job_id_ctx.set(str(job_id))
        timings: dict[str, float] = {}
        try:
            job = self.job_repo.get_by_id_unscoped(job_id)
            if job is None:
                raise ValueError(f"Processing job {job_id} not found")

            doc = self.doc_repo.get_by_id(job.workspace_id, job.document_id)
            if doc is None:
                raise ValueError(f"Document {job.document_id} not found in workspace {job.workspace_id}")

            # Support index-only jobs for already-processed Phase 1 documents
            if job.stage in ("INDEX_ONLY", "INDEX_FORCE"):
                force_reindex = job.stage == "INDEX_FORCE"
                self.job_repo.mark_running(job, stage="INDEX")
                self.db.commit()
                indexer = IndexingService(
                    self.db,
                    self.settings,
                    embedding_provider=self.embedding_provider,
                )
                outcome = indexer.index_document(doc.workspace_id, doc.id, force=force_reindex)
                timings["chunk_ms"] = outcome.chunking_ms
                timings["embed_ms"] = outcome.embedding_ms
                job.stage = "COMPLETE"
                job.status = "SUCCEEDED"
                job.stage_timings = timings
                job.completed_at = datetime.now(UTC)
                job.error_message = None
                job.error_trace = None
                self.db.commit()
                get_cache_registry().invalidate_workspace(doc.workspace_id)
                return job

            self.job_repo.mark_running(job, stage="EXTRACT")
            self.doc_repo.update_status(doc, "PROCESSING", error_message=None)
            self.db.commit()

            pdf_path = self.storage.resolve_path(doc.storage_uri)

            # 1. Page-level extraction + conditional OCR
            t0 = time.perf_counter()
            extracted_pages = self.extractor.extract_document(pdf_path)
            timings["extract_and_ocr_ms"] = round((time.perf_counter() - t0) * 1000.0, 2)

            if any(p.ocr_used for p in extracted_pages):
                job.stage = "OCR"
                self.db.flush()

            # 2. Document segmentation
            job.stage = "SPLIT"
            self.db.flush()
            t1 = time.perf_counter()
            page_texts = [(p.page_number, p.extracted_text) for p in extracted_pages]
            boundaries = self.segmenter.segment_pages(page_texts)
            timings["split_ms"] = round((time.perf_counter() - t1) * 1000.0, 2)

            # Clear any prior derived records atomically before persisting new results
            self.compliance_repo.clear_findings_for_document(doc.workspace_id, doc.id)
            self.doc_repo.clear_derived_artifacts(doc.workspace_id, doc.id)

            for p in extracted_pages:
                db_page = DocumentPage(
                    document_id=doc.id,
                    workspace_id=doc.workspace_id,
                    page_number=p.page_number,
                    extracted_text=p.extracted_text,
                    extraction_method=p.extraction_method,
                    quality_score=p.quality_score,
                    ocr_used=p.ocr_used,
                    char_count=p.char_count,
                    word_count=p.word_count,
                    bbox_data=p.bbox_data,
                    warnings=p.warnings,
                    error_message=p.error_message,
                )
                self.db.add(db_page)

                if p.ocr_result is not None:
                    self.db.add(
                        OCRResult(
                            document_id=doc.id,
                            workspace_id=doc.workspace_id,
                            page_number=p.page_number,
                            engine_name=p.ocr_result.engine,
                            raw_text=p.ocr_result.text,
                            confidence=p.ocr_result.confidence,
                            latency_ms=p.ocr_result.duration_ms,
                            bbox_data=[b.model_dump() for b in p.ocr_result.bboxes[:500]],
                            warnings=p.ocr_result.warnings,
                            error_message=p.ocr_result.error,
                        )
                    )

            # 3. Classification & 4. Metadata extraction per segment
            job.stage = "CLASSIFY"
            self.db.flush()
            t2 = time.perf_counter()

            page_map = {p.page_number: p.extracted_text for p in extracted_pages}
            db_segments: list[DocumentSegment] = []
            meta_by_seg: dict[uuid.UUID, DocumentMetadata] = {}

            for boundary in boundaries:
                seg_pages = [
                    (pn, page_map.get(pn, ""))
                    for pn in range(boundary.start_page, boundary.end_page + 1)
                ]
                cls_res = self.classifier.classify_segment(seg_pages)
                seg_needs_review = boundary.needs_review or cls_res.needs_review

                db_seg = DocumentSegment(
                    document_id=doc.id,
                    workspace_id=doc.workspace_id,
                    segment_index=boundary.segment_index,
                    start_page=boundary.start_page,
                    end_page=boundary.end_page,
                    doc_type=cls_res.doc_type,
                    classification_confidence=cls_res.confidence,
                    classification_rationale=cls_res.rationale,
                    classification_evidence=cls_res.evidence,
                    boundary_confidence=boundary.boundary_confidence,
                    boundary_evidence=boundary.boundary_evidence,
                    needs_review=seg_needs_review,
                )
                self.db.add(db_seg)
                self.db.flush()
                db_segments.append(db_seg)

            timings["classify_ms"] = round((time.perf_counter() - t2) * 1000.0, 2)

            job.stage = "METADATA"
            self.db.flush()
            t3 = time.perf_counter()
            for db_seg in db_segments:
                seg_pages = [
                    (pn, page_map.get(pn, ""))
                    for pn in range(db_seg.start_page, db_seg.end_page + 1)
                ]
                meta_bundle = self.metadata_extractor.extract_for_segment(
                    seg_pages,
                    classified_doc_type=db_seg.doc_type,
                )
                serialized_details = {
                    k: v.model_dump() for k, v in meta_bundle.field_details.items()
                }
                db_meta = DocumentMetadata(
                    document_id=doc.id,
                    segment_id=db_seg.id,
                    workspace_id=doc.workspace_id,
                    title=meta_bundle.title,
                    doc_identifier=meta_bundle.doc_identifier,
                    organization=meta_bundle.organization,
                    vendor_name=meta_bundle.vendor_name,
                    manufacturer=meta_bundle.manufacturer,
                    doc_type=meta_bundle.doc_type,
                    revision_number=meta_bundle.revision_number,
                    effective_date=meta_bundle.effective_date,
                    expiration_date=meta_bundle.expiration_date,
                    review_date=meta_bundle.review_date,
                    approval_info=meta_bundle.approval_info,
                    field_details=serialized_details,
                    validation_status=meta_bundle.validation_status,
                    validation_errors=meta_bundle.validation_errors,
                )
                self.db.add(db_meta)
                self.db.flush()
                meta_by_seg[db_seg.id] = db_meta
            timings["metadata_ms"] = round((time.perf_counter() - t3) * 1000.0, 2)

            # 5. Compliance analysis
            job.stage = "COMPLIANCE"
            self.db.flush()
            t4 = time.perf_counter()
            finding_candidates = self.compliance_engine.evaluate_document(
                workspace_id=doc.workspace_id,
                document_id=doc.id,
                segments=db_segments,
                metadata_by_segment=meta_by_seg,
            )
            for fc in finding_candidates:
                self.db.add(
                    ComplianceFinding(
                        rule_id=fc.rule_id,
                        rule_key=fc.rule_key,
                        document_id=fc.document_id,
                        segment_id=fc.segment_id,
                        workspace_id=doc.workspace_id,
                        severity=fc.severity,
                        explanation=fc.explanation,
                        supporting_evidence=fc.supporting_evidence,
                        source_page=fc.source_page,
                        review_status="OPEN",
                        is_deterministic=True,
                    )
                )
            timings["compliance_ms"] = round((time.perf_counter() - t4) * 1000.0, 2)

            # 6. Persist Phase 1 results before indexing so extraction/compliance never roll back
            needs_review = any(s.needs_review for s in db_segments) or len(finding_candidates) > 0
            doc.page_count = len(extracted_pages)
            doc.status = "NEEDS_REVIEW" if needs_review else "PROCESSED"
            doc.error_message = None
            self.db.commit()

            # 7. Phase 2 Chunking + Embedding + Vector Persistence
            if any(p.extracted_text.strip() for p in extracted_pages):
                job.stage = "INDEX"
                self.db.commit()
                indexer = IndexingService(
                    self.db,
                    self.settings,
                    embedding_provider=self.embedding_provider,
                )
                outcome = indexer.index_document(doc.workspace_id, doc.id, force=False)
                timings["chunk_ms"] = outcome.chunking_ms
                timings["embed_ms"] = outcome.embedding_ms
            else:
                doc.indexing_status = "NOT_INDEXED"
                doc.indexing_error = "No extracted text available for indexing."

            job.stage = "COMPLETE"
            job.status = "SUCCEEDED"
            job.stage_timings = timings
            job.completed_at = datetime.now(UTC)
            job.error_message = None
            job.error_trace = None

            self.db.commit()
            get_cache_registry().invalidate_workspace(doc.workspace_id)
            telemetry = get_telemetry()
            for stage_name, ms in timings.items():
                telemetry.record_stage(stage_name.removesuffix("_ms"), ms)
            telemetry.record_job_outcome("SUCCEEDED")
            logger.info(
                "Document processing succeeded",
                extra={
                    "extra_fields": {
                        "document_id": str(doc.id),
                        "segments": len(db_segments),
                        "findings": len(finding_candidates),
                        "timings": timings,
                    }
                },
            )
            return job
        except Exception as exc:
            self.db.rollback()
            err_trace = traceback.format_exc()[-4000:]
            logger.exception(
                "Document processing failed",
                extra={"extra_fields": {"job_id": str(job_id), "error": str(exc)}},
            )
            job = self.job_repo.get_by_id_unscoped(job_id)
            if job is not None:
                job.status = "FAILED"
                job.error_message = str(exc)[:1000]
                job.error_trace = err_trace
                job.stage_timings = timings
                job.completed_at = datetime.now(UTC)
                doc = self.doc_repo.get_by_id(job.workspace_id, job.document_id)
                if doc is not None and doc.status in ("QUEUED", "PROCESSING", "UPLOADED"):
                    doc.status = "FAILED"
                    doc.error_message = str(exc)[:1000]
                self.db.commit()
                get_cache_registry().invalidate_workspace(job.workspace_id)
                get_telemetry().record_job_outcome("FAILED")
                return job
            raise
        finally:
            job_id_ctx.reset(token)
