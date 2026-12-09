import uuid

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.models.compliance import ComplianceFinding, ComplianceRule


class ComplianceRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_rules(self, workspace_id: uuid.UUID) -> list[ComplianceRule]:
        stmt = (
            select(ComplianceRule)
            .where(ComplianceRule.workspace_id == workspace_id)
            .order_by(ComplianceRule.rule_key.asc())
        )
        return list(self.db.scalars(stmt).all())

    def get_rule_by_key(self, workspace_id: uuid.UUID, rule_key: str) -> ComplianceRule | None:
        stmt = select(ComplianceRule).where(
            ComplianceRule.workspace_id == workspace_id,
            ComplianceRule.rule_key == rule_key,
        )
        return self.db.scalar(stmt)

    def clear_findings_for_document(
        self, workspace_id: uuid.UUID, document_id: uuid.UUID
    ) -> None:
        self.db.execute(
            delete(ComplianceFinding).where(
                ComplianceFinding.workspace_id == workspace_id,
                ComplianceFinding.document_id == document_id,
            )
        )
        self.db.flush()

    def get_finding_by_id(
        self, workspace_id: uuid.UUID, finding_id: uuid.UUID
    ) -> ComplianceFinding | None:
        stmt = select(ComplianceFinding).where(
            ComplianceFinding.id == finding_id,
            ComplianceFinding.workspace_id == workspace_id,
        )
        return self.db.scalar(stmt)

    def list_findings(
        self,
        workspace_id: uuid.UUID,
        *,
        document_id: uuid.UUID | None = None,
        severity: str | None = None,
        review_status: str | None = None,
        rule_key: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[ComplianceFinding], int]:
        base = select(ComplianceFinding).where(ComplianceFinding.workspace_id == workspace_id)
        if document_id:
            base = base.where(ComplianceFinding.document_id == document_id)
        if severity:
            base = base.where(ComplianceFinding.severity == severity)
        if review_status:
            base = base.where(ComplianceFinding.review_status == review_status)
        if rule_key:
            base = base.where(ComplianceFinding.rule_key == rule_key)
        total = self.db.scalar(select(func.count()).select_from(base.subquery())) or 0
        stmt = base.order_by(ComplianceFinding.created_at.desc()).limit(limit).offset(offset)
        return list(self.db.scalars(stmt).all()), int(total)

    def count_findings_for_document(
        self, workspace_id: uuid.UUID, document_id: uuid.UUID
    ) -> int:
        stmt = select(func.count()).where(
            ComplianceFinding.workspace_id == workspace_id,
            ComplianceFinding.document_id == document_id,
        )
        return int(self.db.scalar(stmt) or 0)
