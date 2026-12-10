import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from fastapi import Depends, Header, Query, Request
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.exceptions import ForbiddenError, UnauthorizedError, ValidationError
from app.core.permissions import Permission, get_permissions_for_role, role_has_permission
from app.core.security import hash_token, verify_token_hash
from app.models.auth import AuthSession, User, WorkspaceMembership
from app.models.workspace import Workspace
from app.repositories.auth_repo import MembershipRepository, SessionRepository
from app.repositories.workspace_repo import WorkspaceRepository
from app.services.ingestion.storage import LocalStorageBackend
from app.workers.job_worker import BoundedJobWorker

_UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@dataclass
class AuthContext:
    user: User
    session: AuthSession


@dataclass
class WorkspaceContext:
    workspace: Workspace
    workspace_id: uuid.UUID
    user: User
    session: AuthSession
    membership: WorkspaceMembership
    role: str
    permissions: list[str]


def get_app_settings() -> Settings:
    return get_settings()


def get_storage(settings: Settings = Depends(get_app_settings)) -> LocalStorageBackend:
    return LocalStorageBackend(settings.storage_path)


def get_worker(request: Request) -> BoundedJobWorker:
    return request.app.state.worker


def get_auth_context(
    request: Request,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthContext:
    """Validate opaque HttpOnly session cookie and enforce CSRF on state-changing requests."""
    raw_session = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not raw_session:
        raise UnauthorizedError("Authentication session cookie is required.")

    sess_repo = SessionRepository(db)
    sess = sess_repo.get_active_by_token_hash(hash_token(raw_session))
    if sess is None or sess.user is None:
        raise UnauthorizedError("Session is invalid, expired, or revoked.")

    if request.method.upper() in _UNSAFE_METHODS:
        csrf_header = (request.headers.get(settings.CSRF_HEADER_NAME) or "").strip()
        if not csrf_header or not verify_token_hash(csrf_header, sess.csrf_token_hash):
            raise ForbiddenError(
                "Invalid or missing CSRF protection token.", code="csrf_invalid"
            )

    now = datetime.now(UTC)
    last_seen = sess.last_seen_at if sess.last_seen_at.tzinfo else sess.last_seen_at.replace(tzinfo=UTC)
    if (now - last_seen).total_seconds() > 60:
        sess.last_seen_at = now
        db.commit()

    return AuthContext(user=sess.user, session=sess)


def get_current_user(auth: AuthContext = Depends(get_auth_context)) -> User:
    return auth.user


def _resolve_target_workspace(
    *,
    db: Session,
    auth: AuthContext,
    raw_identifier: str | None,
) -> tuple[Workspace, WorkspaceMembership]:
    ws_repo = WorkspaceRepository(db)
    mem_repo = MembershipRepository(db)

    raw = (raw_identifier or "").strip()
    if not raw:
        memberships = mem_repo.list_for_user(auth.user.id)
        if not memberships:
            raise ForbiddenError("User does not belong to any workspace.")
        first_mem = memberships[0]
        ws = ws_repo.get_by_id(first_mem.workspace_id)
        if ws is None:
            raise ForbiddenError("Workspace access denied.")
        return ws, first_mem

    try:
        parsed_id = uuid.UUID(raw)
        ws = ws_repo.get_by_id(parsed_id)
    except ValueError:
        ws = ws_repo.get_by_slug(raw)
        if ws is None:
            raise ValidationError(
                f"Workspace '{raw}' must be a valid UUID or existing workspace slug."
            ) from None

    if ws is None:
        raise ForbiddenError("Access to requested workspace is denied.")

    membership = mem_repo.get_membership(ws.id, auth.user.id)
    if membership is None:
        raise ForbiddenError("Access to requested workspace is denied.")

    return ws, membership


def get_workspace_context(
    x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
    workspace_id_query: str | None = Query(default=None, alias="workspace_id"),
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> WorkspaceContext:
    """Resolve authenticated workspace membership (server-side RBAC foundation)."""
    raw = x_workspace_id or workspace_id_query
    ws, membership = _resolve_target_workspace(db=db, auth=auth, raw_identifier=raw)
    return WorkspaceContext(
        workspace=ws,
        workspace_id=ws.id,
        user=auth.user,
        session=auth.session,
        membership=membership,
        role=membership.role,
        permissions=get_permissions_for_role(membership.role),
    )


def get_workspace_id(
    ctx: WorkspaceContext = Depends(get_workspace_context),
) -> uuid.UUID:
    return ctx.workspace_id


def require_permission(permission: Permission):
    """Dependency enforcing authenticated workspace membership AND RBAC role permission."""

    def _dependency(
        request: Request,
        x_workspace_id: str | None = Header(default=None, alias="X-Workspace-Id"),
        workspace_id_query: str | None = Query(default=None, alias="workspace_id"),
        auth: AuthContext = Depends(get_auth_context),
        db: Session = Depends(get_db),
    ) -> WorkspaceContext:
        path_ws = request.path_params.get("workspace_id")
        raw = str(path_ws) if path_ws else (x_workspace_id or workspace_id_query)
        ws, membership = _resolve_target_workspace(db=db, auth=auth, raw_identifier=raw)
        if not role_has_permission(membership.role, permission):
            raise ForbiddenError(
                f"Role '{membership.role}' does not have permission '{permission.value}'."
            )
        return WorkspaceContext(
            workspace=ws,
            workspace_id=ws.id,
            user=auth.user,
            session=auth.session,
            membership=membership,
            role=membership.role,
            permissions=get_permissions_for_role(membership.role),
        )

    return _dependency


REQUIRES_WORKSPACE_READ = require_permission(Permission.WORKSPACE_READ)
REQUIRES_WORKSPACE_UPDATE = require_permission(Permission.WORKSPACE_UPDATE)
REQUIRES_WORKSPACE_MANAGE_MEMBERS = require_permission(Permission.WORKSPACE_MANAGE_MEMBERS)
REQUIRES_AUDIT_READ = require_permission(Permission.AUDIT_READ)
REQUIRES_DOCUMENT_READ = require_permission(Permission.DOCUMENT_READ)
REQUIRES_DOCUMENT_UPLOAD = require_permission(Permission.DOCUMENT_UPLOAD)
REQUIRES_DOCUMENT_PROCESS = require_permission(Permission.DOCUMENT_PROCESS)
REQUIRES_DOCUMENT_DELETE = require_permission(Permission.DOCUMENT_DELETE)
REQUIRES_COMPLIANCE_READ = require_permission(Permission.COMPLIANCE_READ)
REQUIRES_COMPLIANCE_REVIEW = require_permission(Permission.COMPLIANCE_REVIEW)
REQUIRES_COMPLIANCE_MANAGE_RULES = require_permission(Permission.COMPLIANCE_MANAGE_RULES)
REQUIRES_RAG_QUERY = require_permission(Permission.RAG_QUERY)
REQUIRES_TRACE_READ = require_permission(Permission.TRACE_READ)
REQUIRES_EVALUATION_READ = require_permission(Permission.EVALUATION_READ)
REQUIRES_EVALUATION_RUN = require_permission(Permission.EVALUATION_RUN)
