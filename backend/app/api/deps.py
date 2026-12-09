import uuid

from fastapi import Depends, Header, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError, ValidationError
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.ingestion.storage import LocalStorageBackend
from app.workers.job_worker import BoundedJobWorker


def get_app_settings() -> Settings:
    return get_settings()


def get_storage(settings: Settings = Depends(get_app_settings)) -> LocalStorageBackend:
    return LocalStorageBackend(settings.storage_path)


def get_worker(request: Request) -> BoundedJobWorker:
    return request.app.state.worker


def get_workspace_id(
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
    workspace_id: str | None = Query(default=None),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> uuid.UUID:
    """Resolve active workspace scope (not production authentication).

    Accepts X-Workspace-Id header or workspace_id query param (UUID or slug),
    defaulting to the development workspace when omitted.
    """
    raw = (x_workspace_id or workspace_id or "").strip()
    repo = WorkspaceRepository(db)

    if not raw:
        default_id = uuid.UUID(settings.DEFAULT_WORKSPACE_ID)
        ws = repo.ensure_default(default_id, settings.DEFAULT_WORKSPACE_NAME)
        return ws.id

    try:
        parsed_id = uuid.UUID(raw)
        ws = repo.get_by_id(parsed_id)
    except ValueError:
        ws = repo.get_by_slug(raw)
        if ws is None:
            raise ValidationError(
                f"Workspace '{raw}' must be a valid UUID or existing workspace slug."
            ) from None

    if ws is None:
        raise NotFoundError(f"Workspace '{raw}' not found.")
    return ws.id
