import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    workspace_id: uuid.UUID
    filename: str
    original_filename: str
    content_type: str
    file_size_bytes: int
    sha256_hash: str
    page_count: int
    status: str
    error_message: str | None = None
    indexing_status: str = "NOT_INDEXED"
    indexing_error: str | None = None
    indexed_at: datetime | None = None
    created_at: datetime
    updated_at: datetime
    title: str | None = None
    doc_type: str | None = None
    doc_identifier: str | None = None
    revision_number: str | None = None
    open_finding_count: int = 0
    high_severity_finding_count: int = 0


class DocumentDetailRead(DocumentRead):
    storage_uri: str
    segment_count: int = 0
    finding_count: int = 0
    latest_job_id: uuid.UUID | None = None
    latest_job_status: str | None = None
    latest_job_stage: str | None = None


class DocumentUploadItemResult(BaseModel):
    filename: str
    status: Literal["queued", "duplicate", "rejected"]
    document_id: uuid.UUID | None = None
    duplicate_of_document_id: uuid.UUID | None = None
    job_id: uuid.UUID | None = None
    sha256_hash: str | None = None
    page_count: int | None = None
    error: str | None = None


class DocumentUploadResponse(BaseModel):
    workspace_id: uuid.UUID
    results: list[DocumentUploadItemResult]


class DocumentPageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    page_number: int
    extracted_text: str
    extraction_method: str
    quality_score: float
    ocr_used: bool
    char_count: int
    word_count: int
    bbox_data: dict[str, Any] | list[Any] | None = None
    warnings: list[str] = Field(default_factory=list)
    error_message: str | None = None
    created_at: datetime


class DocumentSegmentRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    workspace_id: uuid.UUID
    segment_index: int
    start_page: int
    end_page: int
    doc_type: str
    classification_confidence: float
    classification_rationale: str
    classification_evidence: list[dict[str, Any]] = Field(default_factory=list)
    boundary_confidence: float
    boundary_evidence: list[dict[str, Any]] = Field(default_factory=list)
    needs_review: bool
    created_at: datetime


class ExtractedFieldSchema(BaseModel):
    value: str | None = None
    source_page: int | None = None
    supporting_text: str | None = None
    extraction_method: str = "not_found"
    validation_status: Literal["valid", "missing", "invalid_format", "conflicting", "ambiguous"] = (
        "missing"
    )
    conflicts: list[dict[str, Any]] = Field(default_factory=list)


class DocumentMetadataRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    document_id: uuid.UUID
    segment_id: uuid.UUID
    workspace_id: uuid.UUID
    title: str | None = None
    doc_identifier: str | None = None
    organization: str | None = None
    vendor_name: str | None = None
    manufacturer: str | None = None
    doc_type: str | None = None
    revision_number: str | None = None
    effective_date: date | None = None
    expiration_date: date | None = None
    review_date: date | None = None
    approval_info: str | None = None
    field_details: dict[str, ExtractedFieldSchema] = Field(default_factory=dict)
    validation_status: str
    validation_errors: list[str] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime
