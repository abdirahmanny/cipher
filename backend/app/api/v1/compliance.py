import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_app_settings, get_workspace_id
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.repositories.compliance_repo import ComplianceRepository
from app.schemas.compliance import (
    ComplianceFindingRead,
    ComplianceFindingReviewRequest,
    ComplianceFindingsListResponse,
    ComplianceRuleRead,
    ComplianceRuleUpdate,
)
from app.services.compliance.service import ComplianceService

router = APIRouter(prefix="/compliance", tags=["compliance"])


@router.get("/findings", response_model=ComplianceFindingsListResponse)
def list_compliance_findings(
    document_id: uuid.UUID | None = Query(default=None),
    severity: str | None = Query(default=None),
    review_status: str | None = Query(default=None),
    rule_key: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> ComplianceFindingsListResponse:
    repo = ComplianceRepository(db)
    items, total = repo.list_findings(
        workspace_id,
        document_id=document_id,
        severity=severity,
        review_status=review_status,
        rule_key=rule_key,
        limit=limit,
        offset=offset,
    )
    return ComplianceFindingsListResponse(
        items=[ComplianceFindingRead.model_validate(f) for f in items],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch("/findings/{finding_id}", response_model=ComplianceFindingRead)
def review_compliance_finding(
    finding_id: uuid.UUID,
    payload: ComplianceFindingReviewRequest,
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
) -> ComplianceFindingRead:
    repo = ComplianceRepository(db)
    finding = repo.get_finding_by_id(workspace_id, finding_id)
    if finding is None:
        raise NotFoundError(f"Compliance finding '{finding_id}' not found in workspace.")
    finding.review_status = payload.review_status
    if payload.reviewer_notes is not None:
        finding.reviewer_notes = payload.reviewer_notes
    db.commit()
    db.refresh(finding)
    return ComplianceFindingRead.model_validate(finding)


@router.get("/rules", response_model=list[ComplianceRuleRead])
def list_compliance_rules(
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[ComplianceRuleRead]:
    service = ComplianceService(db, settings)
    rules = service.ensure_default_rules(workspace_id)
    db.commit()
    return [ComplianceRuleRead.model_validate(r) for r in rules]


@router.patch("/rules/{rule_key}", response_model=ComplianceRuleRead)
def update_compliance_rule(
    rule_key: str,
    payload: ComplianceRuleUpdate,
    workspace_id: uuid.UUID = Depends(get_workspace_id),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ComplianceRuleRead:
    service = ComplianceService(db, settings)
    service.ensure_default_rules(workspace_id)
    repo = ComplianceRepository(db)
    rule = repo.get_rule_by_key(workspace_id, rule_key)
    if rule is None:
        raise NotFoundError(f"Compliance rule '{rule_key}' not found in workspace.")
    if payload.enabled is not None:
        rule.enabled = payload.enabled
    if payload.severity is not None:
        rule.severity = payload.severity
    if payload.parameters is not None:
        merged = dict(rule.parameters or {})
        merged.update(payload.parameters)
        rule.parameters = merged
    db.commit()
    db.refresh(rule)
    return ComplianceRuleRead.model_validate(rule)
