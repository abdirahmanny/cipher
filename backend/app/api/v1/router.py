from fastapi import APIRouter

from app.api.v1 import (
    auth,
    benchmarks,
    compliance,
    documents,
    evaluations,
    health,
    jobs,
    observability,
    rag,
    workspaces,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(workspaces.router)
api_router.include_router(documents.router)
api_router.include_router(jobs.router)
api_router.include_router(compliance.router)
api_router.include_router(benchmarks.router)
api_router.include_router(rag.router)
api_router.include_router(evaluations.router)
api_router.include_router(observability.router)
