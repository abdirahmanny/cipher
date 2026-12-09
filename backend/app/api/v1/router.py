from fastapi import APIRouter

from app.api.v1 import benchmarks, compliance, documents, health, jobs, workspaces

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(workspaces.router)
api_router.include_router(documents.router)
api_router.include_router(jobs.router)
api_router.include_router(compliance.router)
api_router.include_router(benchmarks.router)
