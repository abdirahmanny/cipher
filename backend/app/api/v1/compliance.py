import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import (
    REQUIRES_COMPLIANCE_MANAGE_RULES,
    REQUIRES_COMPLIANCE_READ,
    REQUIRES_COMPLIANCE_REVIEW,
    WorkspaceContext,
    get_app_settings,
)
from app.core.cache import get_cache_registry
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.repositories.audit_repo import AuditRepository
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
    ctx: WorkspaceContext = Depends(REQUIRES_COMPLIANCE_READ),
    db: Session = Depends(get_db),
) -> ComplianceFindingsListResponse:
    repo = ComplianceRepository(db)
    items, total = repo.list_findings(
        ctx.workspace_id,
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
    ctx: WorkspaceContext = Depends(REQUIRES_COMPLIANCE_REVIEW),
    db: Session = Depends(get_db),
) -> ComplianceFindingRead:
    repo = ComplianceRepository(db)
    finding = repo.get_finding_by_id(ctx.workspace_id, finding_id)
    if finding is None:
        raise NotFoundError(f"Compliance finding '{finding_id}' not found in workspace.")
    old_status = finding.review_status
    finding.review_status = payload.review_status
    if payload.reviewer_notes is not None:
        finding.reviewer_notes = payload.reviewer_notes
    AuditRepository(db).record(
        action="compliance.finding_reviewed",
        resource_type="compliance_finding",
        resource_id=str(finding.id),
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={
            "rule_key": finding.rule_key,
            "old_status": old_status,
            "new_status": finding.review_status,
        },
    )
    db.commit()
    db.refresh(finding)
    get_cache_registry().invalidate_workspace(ctx.workspace_id)
    return ComplianceFindingRead.model_validate(finding)


@router.get("/rules", response_model=list[ComplianceRuleRead])
def list_compliance_rules(
    ctx: WorkspaceContext = Depends(REQUIRES_COMPLIANCE_READ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> list[ComplianceRuleRead]:
    service = ComplianceService(db, settings)
    rules = service.ensure_default_rules(ctx.workspace_id)
    db.commit()
    return [ComplianceRuleRead.model_validate(r) for r in rules]


@router.patch("/rules/{rule_key}", response_model=ComplianceRuleRead)
def update_compliance_rule(
    rule_key: str,
    payload: ComplianceRuleUpdate,
    ctx: WorkspaceContext = Depends(REQUIRES_COMPLIANCE_MANAGE_RULES),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> ComplianceRuleRead:
    service = ComplianceService(db, settings)
    service.ensure_default_rules(ctx.workspace_id)
    repo = ComplianceRepository(db)
    rule = repo.get_rule_by_key(ctx.workspace_id, rule_key)
    if rule is None:
        raise NotFoundError(f"Compliance rule '{rule_key}' not found in workspace.")
    if payload.enabled is not None:
        rule.enabled = payload.enabled
    if payload.severity is not None:
        rule.severity = payload.severity
    if payload.parameters is not None:
        rule.parameters = payload.parameters
    AuditRepository(db).record(
        action="compliance.rule_updated",
        resource_type="compliance_rule",
        resource_id=rule.rule_key,
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"enabled": rule.enabled, "severity": rule.severity},
    )
    db.commit()
    db.refresh(rule)
    get_cache_registry().invalidate_workspace(ctx.workspace_id)
    return ComplianceRuleRead.model_validate(rule)
