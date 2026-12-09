import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.workspace import Workspace


class WorkspaceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, workspace_id: uuid.UUID) -> Workspace | None:
        return self.db.get(Workspace, workspace_id)

    def get_by_slug(self, slug: str) -> Workspace | None:
        stmt = select(Workspace).where(Workspace.slug == slug)
        return self.db.scalar(stmt)

    def list_all(self) -> list[Workspace]:
        stmt = select(Workspace).order_by(Workspace.created_at.asc())
        return list(self.db.scalars(stmt).all())

    def create(
        self,
        *,
        name: str,
        slug: str,
        description: str | None = None,
        workspace_id: uuid.UUID | None = None,
    ) -> Workspace:
        ws = Workspace(
            id=workspace_id or uuid.uuid4(),
            name=name,
            slug=slug,
            description=description,
        )
        self.db.add(ws)
        self.db.flush()
        return ws

    def ensure_default(self, workspace_id: uuid.UUID, name: str) -> Workspace:
        ws = self.get_by_id(workspace_id)
        if ws is None:
            ws = self.get_by_slug(name)
        if ws is None:
            ws = self.create(
                workspace_id=workspace_id,
                name=name,
                slug=name.lower(),
                description="Default local development workspace",
            )
            self.db.commit()
        return ws
