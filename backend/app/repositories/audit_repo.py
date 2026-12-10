import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.auth import AuditEvent


class AuditRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def record(
        self,
        *,
        action: str,
        resource_type: str,
        resource_id: str | None = None,
        workspace_id: uuid.UUID | None = None,
        actor_user_id: uuid.UUID | None = None,
        actor_email: str | None = None,
        outcome: str = "success",
        details: dict[str, Any] | None = None,
    ) -> AuditEvent:
        evt = AuditEvent(
            workspace_id=workspace_id,
            actor_user_id=actor_user_id,
            actor_email=actor_email,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            outcome=outcome,
            details=details or {},
        )
        self.db.add(evt)
        self.db.flush()
        return evt

    def list_for_workspace(
        self,
        workspace_id: uuid.UUID,
        *,
        action: str | None = None,
        resource_type: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[AuditEvent], int]:
        base = select(AuditEvent).where(AuditEvent.workspace_id == workspace_id)
        if action:
            base = base.where(AuditEvent.action == action)
        if resource_type:
            base = base.where(AuditEvent.resource_type == resource_type)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = base.order_by(AuditEvent.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), int(total)
