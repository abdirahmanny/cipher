import uuid
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import (
    REQUIRES_AUDIT_READ,
    REQUIRES_WORKSPACE_MANAGE_MEMBERS,
    REQUIRES_WORKSPACE_READ,
    REQUIRES_WORKSPACE_UPDATE,
    AuthContext,
    WorkspaceContext,
    get_app_settings,
    get_auth_context,
)
from app.core.cache import get_cache_registry
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import ConflictError, NotFoundError
from app.core.permissions import Permission, WorkspaceRole, get_permissions_for_role
from app.core.security import generate_opaque_token, hash_token
from app.models.auth import AuditEvent
from app.models.compliance import ComplianceFinding
from app.models.document import Document, DocumentSegment
from app.models.job import ProcessingJob
from app.models.rag import Message
from app.repositories.audit_repo import AuditRepository
from app.repositories.auth_repo import (
    InvitationRepository,
    MembershipRepository,
    UserRepository,
)
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.auth import AuditEventRead
from app.schemas.common import PaginatedResponse
from app.schemas.workspace import (
    WorkspaceCreate,
    WorkspaceDashboardRead,
    WorkspaceInvitationCreate,
    WorkspaceInvitationRead,
    WorkspaceMemberAdd,
    WorkspaceMemberRead,
    WorkspaceMemberRoleUpdate,
    WorkspaceRead,
    WorkspaceUpdate,
)

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceRead])
def list_workspaces(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[WorkspaceRead]:
    """List only workspaces where the authenticated user holds an active membership."""
    mem_repo = MembershipRepository(db)
    ws_repo = WorkspaceRepository(db)
    memberships = mem_repo.list_for_user(auth.user.id)
    results: list[WorkspaceRead] = []
    for m in memberships:
        ws = ws_repo.get_by_id(m.workspace_id)
        if ws is None:
            continue
        results.append(
            WorkspaceRead(
                id=ws.id,
                name=ws.name,
                slug=ws.slug,
                description=ws.description,
                created_at=ws.created_at,
                updated_at=ws.updated_at,
                role=m.role,  # type: ignore[arg-type]
                permissions=get_permissions_for_role(m.role),
            )
        )
    return results


@router.post("", response_model=WorkspaceRead, status_code=status.HTTP_201_CREATED)
def create_workspace(
    payload: WorkspaceCreate,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkspaceRead:
    ws_repo = WorkspaceRepository(db)
    if ws_repo.get_by_slug(payload.slug) is not None:
        raise ConflictError(f"Workspace slug '{payload.slug}' already exists.")
    ws = ws_repo.create(
        name=payload.name,
        slug=payload.slug,
        description=payload.description,
    )
    MembershipRepository(db).create(
        workspace_id=ws.id,
        user_id=auth.user.id,
        role=WorkspaceRole.OWNER.value,
        created_by_user_id=auth.user.id,
    )
    AuditRepository(db).record(
        action="workspace.created",
        resource_type="workspace",
        resource_id=str(ws.id),
        workspace_id=ws.id,
        actor_user_id=auth.user.id,
        actor_email=auth.user.email,
        outcome="success",
        details={"slug": ws.slug, "name": ws.name},
    )
    db.commit()
    db.refresh(ws)
    get_cache_registry().invalidate_workspace(ws.id)
    return WorkspaceRead(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
        role="owner",
        permissions=get_permissions_for_role("owner"),
    )


@router.patch("/{workspace_id}", response_model=WorkspaceRead)
def update_workspace(
    payload: WorkspaceUpdate,
    ctx: WorkspaceContext = Depends(REQUIRES_WORKSPACE_UPDATE),
    db: Session = Depends(get_db),
) -> WorkspaceRead:
    ws = ctx.workspace
    if payload.name is not None:
        ws.name = payload.name.strip()
    if payload.description is not None:
        ws.description = payload.description.strip() or None
    AuditRepository(db).record(
        action="workspace.updated",
        resource_type="workspace",
        resource_id=str(ws.id),
        workspace_id=ws.id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"name": ws.name},
    )
    db.commit()
    db.refresh(ws)
    get_cache_registry().invalidate_workspace(ws.id)
    return WorkspaceRead(
        id=ws.id,
        name=ws.name,
        slug=ws.slug,
        description=ws.description,
        created_at=ws.created_at,
        updated_at=ws.updated_at,
        role=ctx.role,  # type: ignore[arg-type]
        permissions=ctx.permissions,
    )


@router.get("/{workspace_id}/dashboard", response_model=WorkspaceDashboardRead)
def get_workspace_dashboard(
    ctx: WorkspaceContext = Depends(REQUIRES_WORKSPACE_READ),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> WorkspaceDashboardRead:
    """Lightweight aggregated operational dashboard backed strictly by workspace DB state."""
    ws_id = ctx.workspace_id
    cache = get_cache_registry()
    cache_key = f"{cache.dashboard_key(ws_id)}:{ctx.role}"
    if settings.CACHE_ENABLED:
        hit, cached = cache.dashboard_summaries.get(cache_key)
        if hit and isinstance(cached, dict):
            return WorkspaceDashboardRead(**cached)
    docs = list(db.scalars(select(Document).where(Document.workspace_id == ws_id)).all())

    status_dist: dict[str, int] = {}
    doc_type_dist: dict[str, int] = {}
    processed = 0
    indexed = 0
    needs_attention = 0
    for d in docs:
        status_dist[d.status] = status_dist.get(d.status, 0) + 1
        if d.status in ("PROCESSED", "NEEDS_REVIEW"):
            processed += 1
        if d.indexing_status == "INDEXED":
            indexed += 1
        if d.status in ("NEEDS_REVIEW", "FAILED") or d.indexing_status == "FAILED":
            needs_attention += 1

    segs = list(db.scalars(select(DocumentSegment).where(DocumentSegment.workspace_id == ws_id)).all())
    for s in segs:
        doc_type_dist[s.doc_type] = doc_type_dist.get(s.doc_type, 0) + 1

    findings = list(
        db.scalars(select(ComplianceFinding).where(ComplianceFinding.workspace_id == ws_id)).all()
    )
    sev_dist: dict[str, int] = {}
    open_findings = 0
    high_sev = 0
    for f in findings:
        sev_dist[f.severity] = sev_dist.get(f.severity, 0) + 1
        if f.review_status == "OPEN":
            open_findings += 1
            if f.severity in ("high", "critical"):
                high_sev += 1

    recent_msgs = list(
        db.scalars(
            select(Message)
            .options(selectinload(Message.conversation))
            .where(Message.workspace_id == ws_id, Message.role == "assistant")
            .order_by(Message.created_at.desc())
            .limit(5)
        ).all()
    )
    recent_queries = [
        {
            "query_id": str(m.id),
            "question": m.conversation.title if m.conversation else "",
            "answer_status": m.answer_status,
            "strategy": (m.structured_response or {}).get("strategy", "vector"),
            "created_at": m.created_at.isoformat(),
        }
        for m in recent_msgs
    ]

    jobs = list(
        db.scalars(
            select(ProcessingJob)
            .where(ProcessingJob.workspace_id == ws_id)
            .order_by(ProcessingJob.created_at.desc())
            .limit(6)
        ).all()
    )
    doc_name_by_id = {d.id: d.original_filename for d in docs}
    recent_jobs = [
        {
            "job_id": str(j.id),
            "document_id": str(j.document_id),
            "filename": doc_name_by_id.get(j.document_id, ""),
            "stage": j.stage,
            "status": j.status,
            "created_at": j.created_at.isoformat(),
        }
        for j in jobs
    ]

    recent_audit_events: list[dict] = []
    if Permission.AUDIT_READ.value in ctx.permissions:
        evts = list(
            db.scalars(
                select(AuditEvent)
                .where(AuditEvent.workspace_id == ws_id)
                .order_by(AuditEvent.created_at.desc())
                .limit(6)
            ).all()
        )
        recent_audit_events = [
            {
                "id": str(e.id),
                "action": e.action,
                "actor_email": e.actor_email,
                "resource_type": e.resource_type,
                "outcome": e.outcome,
                "created_at": e.created_at.isoformat(),
            }
            for e in evts
        ]

    result = WorkspaceDashboardRead(
        workspace_id=ws_id,
        workspace_name=ctx.workspace.name,
        workspace_slug=ctx.workspace.slug,
        role=ctx.role,
        total_documents=len(docs),
        processed_documents=processed,
        indexed_documents=indexed,
        needs_attention_documents=needs_attention,
        total_segments=len(segs),
        open_findings=open_findings,
        high_severity_findings=high_sev,
        status_distribution=status_dist,
        doc_type_distribution=doc_type_dist,
        compliance_severity_distribution=sev_dist,
        recent_queries=recent_queries,
        recent_jobs=recent_jobs,
        recent_audit_events=recent_audit_events,
    )
    if settings.CACHE_ENABLED:
        cache.dashboard_summaries.set(cache_key, result.model_dump())
    return result


@router.get("/{workspace_id}/members", response_model=list[WorkspaceMemberRead])
def list_workspace_members(
    ctx: WorkspaceContext = Depends(REQUIRES_WORKSPACE_READ),
    db: Session = Depends(get_db),
) -> list[WorkspaceMemberRead]:
    rows = MembershipRepository(db).list_for_workspace(ctx.workspace_id)
    return [
        WorkspaceMemberRead(
            membership_id=m.id,
            workspace_id=m.workspace_id,
            user_id=m.user_id,
            email=m.user.email,
            display_name=m.user.display_name,
            role=m.role,  # type: ignore[arg-type]
            is_active=m.user.is_active,
            created_at=m.created_at,
            updated_at=m.updated_at,
        )
        for m in rows
        if m.user is not None
    ]


@router.post(
    "/{workspace_id}/members",
    response_model=WorkspaceMemberRead,
    status_code=status.HTTP_201_CREATED,
)
def add_workspace_member(
    payload: WorkspaceMemberAdd,
    ctx: WorkspaceContext = Depends(REQUIRES_WORKSPACE_MANAGE_MEMBERS),
    db: Session = Depends(get_db),
) -> WorkspaceMemberRead:
    user_repo = UserRepository(db)
    mem_repo = MembershipRepository(db)
    target_user = user_repo.get_by_email(payload.email)
    if target_user is None:
        raise NotFoundError("Registered user not found for that email address.")
    if mem_repo.get_membership(ctx.workspace_id, target_user.id) is not None:
        raise ConflictError("User is already a member of this workspace.")

    m = mem_repo.create(
        workspace_id=ctx.workspace_id,
        user_id=target_user.id,
        role=payload.role,
        created_by_user_id=ctx.user.id,
    )
    AuditRepository(db).record(
        action="workspace.member_added",
        resource_type="workspace_membership",
        resource_id=str(target_user.id),
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"member_email": target_user.email, "role": payload.role},
    )
    db.commit()
    db.refresh(m)
    get_cache_registry().invalidate_workspace(ctx.workspace_id)
    return WorkspaceMemberRead(
        membership_id=m.id,
        workspace_id=m.workspace_id,
        user_id=m.user_id,
        email=target_user.email,
        display_name=target_user.display_name,
        role=m.role,  # type: ignore[arg-type]
        is_active=target_user.is_active,
        created_at=m.created_at,
        updated_at=m.updated_at,
    )


@router.patch("/{workspace_id}/members/{member_user_id}", response_model=WorkspaceMemberRead)
def update_workspace_member_role(
    member_user_id: uuid.UUID,
    payload: WorkspaceMemberRoleUpdate,
    ctx: WorkspaceContext = Depends(REQUIRES_WORKSPACE_MANAGE_MEMBERS),
    db: Session = Depends(get_db),
) -> WorkspaceMemberRead:
    mem_repo = MembershipRepository(db)
    m = mem_repo.get_membership(ctx.workspace_id, member_user_id)
    if m is None:
        raise NotFoundError("Workspace member not found.")

    old_role = m.role
    if old_role == WorkspaceRole.OWNER.value and payload.role != WorkspaceRole.OWNER.value:
        if mem_repo.count_owners(ctx.workspace_id) <= 1:
            raise ConflictError("Cannot demote the final remaining owner of the workspace.")

    m.role = payload.role
    target_user = UserRepository(db).get_by_id(member_user_id)
    AuditRepository(db).record(
        action="workspace.member_role_changed",
        resource_type="workspace_membership",
        resource_id=str(member_user_id),
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"old_role": old_role, "new_role": payload.role},
    )
    db.commit()
    db.refresh(m)
    get_cache_registry().invalidate_workspace(ctx.workspace_id)
    assert target_user is not None
    return WorkspaceMemberRead(
        membership_id=m.id,
        workspace_id=m.workspace_id,
        user_id=m.user_id,
        email=target_user.email,
        display_name=target_user.display_name,
        role=m.role,  # type: ignore[arg-type]
        is_active=target_user.is_active,
        created_at=m.created_at,
        updated_at=m.updated_at,
    )


@router.delete(
    "/{workspace_id}/members/{member_user_id}", status_code=status.HTTP_204_NO_CONTENT
)
def remove_workspace_member(
    member_user_id: uuid.UUID,
    response: Response,
    ctx: WorkspaceContext = Depends(REQUIRES_WORKSPACE_MANAGE_MEMBERS),
    db: Session = Depends(get_db),
) -> Response:
    mem_repo = MembershipRepository(db)
    m = mem_repo.get_membership(ctx.workspace_id, member_user_id)
    if m is None:
        raise NotFoundError("Workspace member not found.")

    if m.role == WorkspaceRole.OWNER.value and mem_repo.count_owners(ctx.workspace_id) <= 1:
        raise ConflictError("Cannot remove the final remaining owner of the workspace.")

    removed_role = m.role
    mem_repo.delete(m)
    AuditRepository(db).record(
        action="workspace.member_removed",
        resource_type="workspace_membership",
        resource_id=str(member_user_id),
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"removed_role": removed_role},
    )
    db.commit()
    get_cache_registry().invalidate_workspace(ctx.workspace_id)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post(
    "/{workspace_id}/invitations",
    response_model=WorkspaceInvitationRead,
    status_code=status.HTTP_201_CREATED,
)
def create_workspace_invitation(
    payload: WorkspaceInvitationCreate,
    ctx: WorkspaceContext = Depends(REQUIRES_WORKSPACE_MANAGE_MEMBERS),
    db: Session = Depends(get_db),
) -> WorkspaceInvitationRead:
    raw_token = generate_opaque_token(24)
    expires_at = datetime.now(UTC) + timedelta(hours=payload.expires_hours)
    inv = InvitationRepository(db).create(
        workspace_id=ctx.workspace_id,
        email=payload.email,
        role=payload.role,
        token_hash=hash_token(raw_token),
        invited_by_user_id=ctx.user.id,
        expires_at=expires_at,
    )
    AuditRepository(db).record(
        action="workspace.invitation_created",
        resource_type="workspace_invitation",
        resource_id=str(inv.id),
        workspace_id=ctx.workspace_id,
        actor_user_id=ctx.user.id,
        actor_email=ctx.user.email,
        outcome="success",
        details={"invited_email": inv.email, "role": inv.role},
    )
    db.commit()
    return WorkspaceInvitationRead(
        id=inv.id,
        workspace_id=inv.workspace_id,
        email=inv.email,
        role=inv.role,  # type: ignore[arg-type]
        expires_at=inv.expires_at,
        accepted_at=inv.accepted_at,
        created_at=inv.created_at,
        invitation_token=raw_token,
    )


@router.get("/{workspace_id}/invitations", response_model=list[WorkspaceInvitationRead])
def list_workspace_invitations(
    ctx: WorkspaceContext = Depends(REQUIRES_WORKSPACE_MANAGE_MEMBERS),
    db: Session = Depends(get_db),
) -> list[WorkspaceInvitationRead]:
    rows = InvitationRepository(db).list_for_workspace(ctx.workspace_id)
    return [
        WorkspaceInvitationRead(
            id=r.id,
            workspace_id=r.workspace_id,
            email=r.email,
            role=r.role,  # type: ignore[arg-type]
            expires_at=r.expires_at,
            accepted_at=r.accepted_at,
            created_at=r.created_at,
        )
        for r in rows
    ]


@router.get("/{workspace_id}/audit-events", response_model=PaginatedResponse[AuditEventRead])
def list_workspace_audit_events(
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: WorkspaceContext = Depends(REQUIRES_AUDIT_READ),
    db: Session = Depends(get_db),
) -> PaginatedResponse[AuditEventRead]:
    rows, total = AuditRepository(db).list_for_workspace(
        ctx.workspace_id,
        action=action,
        resource_type=resource_type,
        limit=limit,
        offset=offset,
    )
    return PaginatedResponse[AuditEventRead](
        items=[AuditEventRead.model_validate(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )
