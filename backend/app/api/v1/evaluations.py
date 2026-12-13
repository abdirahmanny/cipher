import json
import uuid
from pathlib import Path
from typing import Any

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
from app.schemas.common import PaginatedResponse
from app.schemas.rag import (
    ComparativeEvaluationRequest,
    ComparativeEvaluationRunRead,
    RetrievalEvalItemResult,
    RetrievalEvaluationRequest,
    RetrievalEvaluationRunRead,
    StrategyBenchmarkMetrics,
)
from app.services.benchmark.comparative_evaluation import ComparativeEvaluationService
from app.services.benchmark.rag_evaluation import RAGEvaluationService

router = APIRouter(prefix="/evaluations", tags=["evaluations"])


@router.post("/retrieval", response_model=RetrievalEvaluationRunRead)
def run_retrieval_evaluation(
    payload: RetrievalEvaluationRequest,
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_RUN),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> RetrievalEvaluationRunRead:
    workspace_id = ctx.workspace_id
    service = RAGEvaluationService(db, settings)
    run, items = service.run_evaluation(
        workspace_id=workspace_id,
        top_k=payload.top_k,
        min_similarity=payload.min_similarity,
        dataset_path=payload.dataset_path,
        include_generation=payload.include_generation,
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
        details={"suite": run.suite, "include_generation": payload.include_generation},
    )
    db.commit()
    return RetrievalEvaluationRunRead(
        id=run.id,
        workspace_id=run.workspace_id,
        suite=run.suite,
        dataset_version=run.dataset_version,
        config_snapshot=run.config_snapshot,
        summary_metrics=run.summary_metrics,
        status=run.status,
        created_at=run.created_at,
        items=items,
    )


@router.get("/retrieval", response_model=PaginatedResponse[RetrievalEvaluationRunRead])
def list_retrieval_evaluations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_READ),
    db: Session = Depends(get_db),
) -> PaginatedResponse[RetrievalEvaluationRunRead]:
    repo = EvaluationRepository(db)
    runs, total = repo.list_runs(
        suite="retrieval_phase2", workspace_id=ctx.workspace_id, limit=limit, offset=offset
    )
    items = [
        RetrievalEvaluationRunRead(
            id=r.id,
            workspace_id=r.workspace_id,
            suite=r.suite,
            dataset_version=r.dataset_version,
            config_snapshot=r.config_snapshot,
            summary_metrics=r.summary_metrics,
            status=r.status,
            created_at=r.created_at,
            items=[],
        )
        for r in runs
    ]
    return PaginatedResponse[RetrievalEvaluationRunRead](
        items=items, total=total, limit=limit, offset=offset
    )


@router.get("/retrieval/{run_id}", response_model=RetrievalEvaluationRunRead)
def get_retrieval_evaluation_run(
    run_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_READ),
    db: Session = Depends(get_db),
) -> RetrievalEvaluationRunRead:
    repo = EvaluationRepository(db)
    run = repo.get_run(run_id)
    if run is None or run.workspace_id != ctx.workspace_id:
        raise NotFoundError(f"Retrieval evaluation run '{run_id}' not found.")

    rows = repo.list_results_for_run(run_id)
    grouped: dict[str, dict] = {}
    for row in rows:
        entry = grouped.setdefault(
            row.item_key,
            {
                "question_id": row.item_key,
                "category": (row.details or {}).get("category", "unknown"),
                "question": row.item_key,
                "retrieval_latency_ms": 0.0,
            },
        )
        if row.metric_name == "recall_at_k":
            entry["recall_at_k"] = row.metric_value
        elif row.metric_name == "precision_at_k":
            entry["precision_at_k"] = row.metric_value
        elif row.metric_name == "mrr":
            entry["mrr"] = row.metric_value
        elif row.metric_name == "retrieval_latency_ms" and row.metric_value is not None:
            entry["retrieval_latency_ms"] = row.metric_value

    return RetrievalEvaluationRunRead(
        id=run.id,
        workspace_id=run.workspace_id,
        suite=run.suite,
        dataset_version=run.dataset_version,
        config_snapshot=run.config_snapshot,
        summary_metrics=run.summary_metrics,
        status=run.status,
        created_at=run.created_at,
        items=[RetrievalEvalItemResult.model_validate(v) for v in grouped.values()],
    )


def _comp_run_to_read(run) -> ComparativeEvaluationRunRead:
    raw_summaries = (run.summary_metrics or {}).get("strategy_summaries", {})
    parsed_summaries = {
        k: StrategyBenchmarkMetrics.model_validate(v) for k, v in raw_summaries.items()
    }
    return ComparativeEvaluationRunRead(
        id=run.id,
        workspace_id=run.workspace_id,
        suite=run.suite,
        dataset_version=run.dataset_version,
        config_snapshot=run.config_snapshot or {},
        strategy_summaries=parsed_summaries,
        summary_metrics=run.summary_metrics or {},
        status=run.status,
        created_at=run.created_at,
    )


@router.post("/comparative", response_model=ComparativeEvaluationRunRead)
def run_comparative_evaluation(
    payload: ComparativeEvaluationRequest,
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_RUN),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ComparativeEvaluationRunRead:
    workspace_id = ctx.workspace_id
    service = ComparativeEvaluationService(db, settings)
    run, _summaries = service.run_comparative(
        workspace_id=workspace_id,
        strategies=payload.strategies,
        top_k_values=payload.top_k_values,
        final_top_k=payload.final_top_k,
        keyword_candidates=payload.keyword_candidates,
        vector_candidates=payload.vector_candidates,
        rrf_k=payload.rrf_k,
        rerank_candidates=payload.rerank_candidates,
        dataset_path=payload.dataset_path,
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
        details={"suite": "retrieval_phase3_comparative", "strategies": list(payload.strategies)},
    )
    db.commit()
    return _comp_run_to_read(run)


@router.get("/comparative", response_model=PaginatedResponse[ComparativeEvaluationRunRead])
def list_comparative_evaluations(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_READ),
    db: Session = Depends(get_db),
) -> PaginatedResponse[ComparativeEvaluationRunRead]:
    repo = EvaluationRepository(db)
    runs, total = repo.list_runs(
        suite="retrieval_phase3_comparative",
        workspace_id=ctx.workspace_id,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[ComparativeEvaluationRunRead](
        items=[_comp_run_to_read(r) for r in runs],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.get("/comparative/{run_id}", response_model=ComparativeEvaluationRunRead)
def get_comparative_evaluation(
    run_id: uuid.UUID,
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_READ),
    db: Session = Depends(get_db),
) -> ComparativeEvaluationRunRead:
    repo = EvaluationRepository(db)
    run = repo.get_run(run_id)
    if run is None or run.workspace_id != ctx.workspace_id:
        raise NotFoundError(f"Comparative evaluation run '{run_id}' not found.")
    return _comp_run_to_read(run)


@router.get("/reference-report")
def get_reference_phase3_report(
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_READ),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    """Return the persisted synthetic Phase 3 benchmark/ablation/Gemini summary without triggering live calls."""
    report_path = (Path(settings.EVALUATION_REPORTS_DIR) / "phase3_benchmark_summary.json").resolve()
    if not report_path.is_file():
        return {"available": False}
    data = json.loads(report_path.read_text(encoding="utf-8"))
    data["available"] = True
    return data


@router.get("/phase5-report")
def get_phase5_report(
    ctx: WorkspaceContext = Depends(REQUIRES_EVALUATION_READ),
    settings: Settings = Depends(get_app_settings),
) -> dict[str, Any]:
    """Return persisted Phase 5 105-doc benchmark, live Gemini subset, and load test reports."""
    reports_dir = Path(settings.EVALUATION_REPORTS_DIR).resolve()
    summary_path = reports_dir / "phase5_benchmark_summary.json"
    live_path = reports_dir / "phase5_live_gemini_eval.json"
    load_path = reports_dir / "phase5_load_test.json"

    if not summary_path.is_file():
        return {"available": False}

    payload = json.loads(summary_path.read_text(encoding="utf-8"))
    payload["available"] = True
    payload["live_gemini"] = (
        json.loads(live_path.read_text(encoding="utf-8")) if live_path.is_file() else {"executed": False}
    )
    load_data = (
        {**json.loads(load_path.read_text(encoding="utf-8")), "available": True}
        if load_path.is_file()
        else {"available": False}
    )
    payload["load_test"] = load_data
    return payload
