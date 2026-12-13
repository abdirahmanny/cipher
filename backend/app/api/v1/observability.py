"""Protected application observability and cache metrics endpoints (Phase 5)."""

from fastapi import APIRouter, Depends, Query
from fastapi.responses import PlainTextResponse

from app.api.deps import REQUIRES_TRACE_READ, WorkspaceContext
from app.core.cache import get_cache_registry
from app.core.metrics import get_telemetry

router = APIRouter(prefix="/observability", tags=["observability"])


@router.get("/metrics")
def get_observability_metrics(
    format: str = Query(default="json", pattern="^(json|prometheus)$"),
    _ctx: WorkspaceContext = Depends(REQUIRES_TRACE_READ),
):
    """Return runtime HTTP, stage latency, cache hit-rate, job, and memory metrics."""
    cache_stats = get_cache_registry().all_stats()
    telemetry = get_telemetry()
    if format == "prometheus":
        return PlainTextResponse(
            content=telemetry.prometheus_text(cache_stats=cache_stats),
            media_type="text/plain; version=0.0.4",
        )
    return telemetry.snapshot(cache_stats=cache_stats)
