import time
import uuid
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.v1 import health
from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.database import get_session_factory
from app.core.exceptions import CipherError
from app.core.logging import configure_logging, correlation_id_ctx, get_logger
from app.core.metrics import get_telemetry
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.ingestion.storage import LocalStorageBackend
from app.workers.job_worker import BoundedJobWorker

logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    configure_logging(settings.LOG_LEVEL)
    storage = LocalStorageBackend(settings.storage_path)
    session_factory = get_session_factory()

    # Ensure default development workspace exists if DB tables are initialized
    try:
        db = session_factory()
        try:
            WorkspaceRepository(db).ensure_default(
                uuid.UUID(settings.DEFAULT_WORKSPACE_ID),
                settings.DEFAULT_WORKSPACE_NAME,
            )
        finally:
            db.close()
    except Exception as exc:
        logger.warning(
            "Startup default workspace check skipped (run alembic upgrade head if schema not initialized)",
            extra={"extra_fields": {"error": str(exc)}},
        )

    worker = BoundedJobWorker(session_factory, settings, storage)
    app.state.worker = worker

    try:
        worker.recover_interrupted_jobs()
    except Exception as exc:
        logger.warning(
            "Startup job recovery skipped",
            extra={"extra_fields": {"error": str(exc)}},
        )

    logger.info("Cipher backend started", extra={"extra_fields": {"env": settings.APP_ENV}})
    try:
        yield
    finally:
        worker.shutdown(wait=True)
        logger.info("Cipher backend stopped")


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="Cipher Document Intelligence API",
        version="0.2.0",
        description=(
            "Cipher Document Intelligence, Compliance & Advanced RAG API (modular monolith) "
            "with cookie-based session authentication, CSRF protection, and workspace RBAC."
        ),
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Content-Type",
            "X-CSRF-Token",
            "X-Workspace-Id",
            "X-Correlation-Id",
        ],
    )

    @app.middleware("http")
    async def attach_correlation_id(request: Request, call_next):
        corr_id = request.headers.get("X-Correlation-Id") or str(uuid.uuid4())
        token = correlation_id_ctx.set(corr_id)
        t0 = time.perf_counter()
        status_code = 500
        try:
            response = await call_next(request)
            status_code = response.status_code
            response.headers["X-Correlation-Id"] = corr_id
            return response
        finally:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            get_telemetry().record_http_request(
                request.method,
                request.url.path,
                status_code,
                elapsed_ms,
            )
            correlation_id_ctx.reset(token)

    @app.exception_handler(CipherError)
    async def cipher_exception_handler(_request: Request, exc: CipherError):
        return JSONResponse(
            status_code=exc.status_code,
            content={"code": exc.code, "message": exc.message, "details": exc.details},
        )

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(_request: Request, exc: Exception):
        logger.exception("Unhandled server exception", extra={"extra_fields": {"error": str(exc)}})
        return JSONResponse(
            status_code=500,
            content={"code": "internal_server_error", "message": "An unexpected error occurred.", "details": {}},
        )

    # Root health check for Docker healthcheck & load balancers
    app.include_router(health.router)
    app.include_router(api_router, prefix=settings.API_V1_PREFIX)
    return app


app = create_app()
