import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import (
    REQUIRES_EVALUATION_READ,
    REQUIRES_EVALUATION_RUN,
    WorkspaceContext,
    get_app_settings,
)
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.repositories.audit_repo import AuditRepository
from app.repositories.evaluation_repo import EvaluationRepository
from app.schemas.benchmark import OCRBenchmarkItemResult, OCRBenchmarkRequest, OCRBenchmarkRunRead
from app.schemas.common import PaginatedResponse
from app.services.benchmark.ocr_benchmark import OCRBenchmarkService

router = APIRouter(prefix="/benchmarks", tags=["benchmarks"])


@router.post("/ocr", response_model=OCRBenchmarkRunRead)
def run_ocr_benchmark(
    payload: OCRBenchmarkRequest,
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_RUN),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> OCRBenchmarkRunRead:
    workspace_id = ctx.workspace_id
    service = OCRBenchmarkService(db, settings)
    run, items = service.run_benchmark(
        workspace_id=workspace_id,
        engines=list(payload.engines),
        preprocess=payload.preprocess,
        dpi=payload.dpi,
        dataset_manifest_path=payload.dataset_manifest_path,
        save_report=True,
    )
    AuditRepository(db).record(
        action="evaluation.executed",
        resource_type="evaluation_run",
        resource_id=str(run.id),
        workspace_id=workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"suite": "ocr", "engines": list(payload.engines)},
    )
    db.commit()
    return OCRBenchmarkRunRead(
        id=run.id,
        workspace_id=run.workspace_id,
        suite=run.suite,
        dataset_version=run.dataset_version,
        config_snapshot=run.config_snapshot,
        summary_metrics=run.summary_metrics,
        status=run.status,
        notes=run.notes,
        created_at=run.created_at,
        items=items,
    )


@router.get("/ocr", response_model=PaginatedResponse[OCRBenchmarkRunRead])
def list_ocr_benchmarks(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_READ),
    db: Session = Depends(get_db),
) -> PaginatedResponse[OCRBenchmarkRunRead]:
    repo = EvaluationRepository(db)
    runs, total = repo.list_runs(
        suite="ocr", workspace_id=ctx.workspace_id, limit=limit, offset=offset
    )
    items = [
        OCRBenchmarkRunRead(
            id=r.id,
            workspace_id=r.workspace_id,
            suite=r.suite,
            dataset_version=r.dataset_version,
            config_snapshot=r.config_snapshot,
            summary_metrics=r.summary_metrics,
            status=r.status,
            notes=r.notes,
            created_at=r.created_at,
            items=[],
        )
        for r in runs
    ]
    return PaginatedResponse[OCRBenchmarkRunRead](
        items=items, total=total, limit=limit, offset=offset
    )


@router.get("/ocr/{run_id}", response_model=OCRBenchmarkRunRead)
def get_ocr_benchmark_run(
    run_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_READ),
    db: Session = Depends(get_db),
) -> OCRBenchmarkRunRead:
    repo = EvaluationRepository(db)
    run = repo.get_run(run_id)
    if run is None or run.workspace_id != ctx.workspace_id:
        raise NotFoundError(f"OCR benchmark run '{run_id}' not found.")

    ocr_rows = repo.list_ocr_results_for_run(run_id)
    items = [
        OCRBenchmarkItemResult(
            item_key=f"page_{row.page_number}",
            page_number=row.page_number,
            engine=row.engine_name,
            cer=row.cer,
            wer=row.wer,
            latency_ms=row.latency_ms,
            confidence=row.confidence,
            failed=bool(row.error_message) or not bool(row.raw_text.strip()),
            error=row.error_message,
            warnings=row.warnings or [],
        )
        for row in ocr_rows
    ]
    return OCRBenchmarkRunRead(
        id=run.id,
        workspace_id=run.workspace_id,
        suite=run.suite,
        dataset_version=run.dataset_version,
        config_snapshot=run.config_snapshot,
        summary_metrics=run.summary_metrics,
        status=run.status,
        notes=run.notes,
        created_at=run.created_at,
        items=items,
    )
