from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ConflictError
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.workspace import WorkspaceCreate, WorkspaceRead

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceRead])
def list_workspaces(db: Session = Depends(get_db)) -> list[WorkspaceRead]:
    repo = WorkspaceRepository(db)
    return [WorkspaceRead.model_validate(ws) for ws in repo.list_all()]


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    db: Session = Depends(get_db),
) -> WorkspaceRead:
    repo = WorkspaceRepository(db)
    if repo.get_by_slug(payload.slug) is not None:
        raise ConflictError(f"Workspace slug '{payload.slug}' already exists.")
    ws = repo.create(
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
    )
    db.commit()
    db.refresh(ws)
    return WorkspaceRead.model_validate(ws)
