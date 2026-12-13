from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_storage
from app.core.config import Settings
from app.core.database import get_db
from app.schemas.common import HealthComponent, HealthResponse
from app.services.ingestion.storage import LocalStorageBackend
from app.services.ocr.factory import get_ocr_manager

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health_check(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    storage: LocalStorageBackend = Depends(get_storage),
) -> HealthResponse:
    components: dict[str, HealthComponent] = {}
    overall = "ok"

    try:
        db.execute(text("SELECT 1"))
        components["database"] = HealthComponent(status="ok", detail="connected")
    except Exception as exc:
        overall = "degraded"
        components["database"] = HealthComponent(status="error", detail=str(exc))

    if storage.is_writable():
        components["storage"] = HealthComponent(status="ok", detail=str(storage.base_dir))
    else:
        overall = "degraded"
        components["storage"] = HealthComponent(status="error", detail="not writable")

    ocr_mgr = get_ocr_manager()
    primary_adapter = ocr_mgr.create_adapter(settings.OCR_PRIMARY_ENGINE)
    if primary_adapter.is_available():
        components["ocr"] = HealthComponent(
            status="ok",
            detail=f"primary={settings.OCR_PRIMARY_ENGINE} available",
        )
    else:
        overall = "degraded"
        components["ocr"] = HealthComponent(
            status="warning",
            detail=f"primary={settings.OCR_PRIMARY_ENGINE} unavailable",
        )

    worker = getattr(request.app.state, "worker", None)
    active_jobs = worker.active_count() if worker is not None else 0
    components["worker"] = HealthComponent(
        status="ok" if worker is not None else "unavailable",
        detail=f"max_concurrency={settings.WORKER_MAX_CONCURRENCY}, active={active_jobs}",
    )

    components["embeddings"] = HealthComponent(
        status="ok",
        detail=f"model={settings.HF_EMBEDDING_MODEL}, dim={settings.HF_EMBEDDING_DIM}, device={settings.HF_DEVICE}",
    )

    llm_prov = (settings.LLM_PROVIDER or "").strip().lower()
    if not llm_prov:
        llm_status, llm_detail = "unconfigured", "LLM_PROVIDER not set (semantic search active)"
    elif llm_prov == "gemini" and not settings.GEMINI_API_KEY.strip():
        llm_status, llm_detail = "unconfigured", f"provider=gemini, model={settings.GEMINI_MODEL} (GEMINI_API_KEY missing)"
    else:
        llm_status, llm_detail = "configured", f"provider={llm_prov}"
    components["llm"] = HealthComponent(status=llm_status, detail=llm_detail)

    return HealthResponse(
        status=overall,
        app_name=settings.APP_NAME,
        environment=settings.APP_ENV,
        components=components,
    )


@router.get("/health/ready", response_model=HealthResponse)
def readiness_check(
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
    storage: LocalStorageBackend = Depends(get_storage),
) -> HealthResponse:
    """Strict readiness probe verifying database connectivity, writable storage, and job worker."""
    components: dict[str, HealthComponent] = {}
    ready = True

    try:
        db.execute(text("SELECT 1"))
        components["database"] = HealthComponent(status="ok", detail="ready")
    except Exception as exc:
        ready = False
        components["database"] = HealthComponent(status="error", detail=str(exc))

    if storage.is_writable():
        components["storage"] = HealthComponent(status="ok", detail="writable")
    else:
        ready = False
        components["storage"] = HealthComponent(status="error", detail="not writable")

    worker = getattr(request.app.state, "worker", None)
    if worker is not None:
        components["worker"] = HealthComponent(
            status="ok",
            detail=f"active={worker.active_count()}/{settings.WORKER_MAX_CONCURRENCY}",
        )
    else:
        ready = False
        components["worker"] = HealthComponent(status="unavailable", detail="worker not initialized")

    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return HealthResponse(
        status="ok" if ready else "not_ready",
        app_name=settings.APP_NAME,
        environment=settings.APP_ENV,
        components=components,
    )
