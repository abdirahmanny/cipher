import uuid

from fastapi import APIRouter, Depends, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import AuthContext, get_app_settings, get_auth_context
from app.core.cache import get_cache_registry
from app.core.config import Settings
from app.core.database import get_db
from app.core.exceptions import NotFoundError
from app.repositories.audit_repo import AuditRepository
from app.repositories.auth_repo import SessionRepository
from app.schemas.auth import (
    AcceptInvitationRequest,
    AuthResponse,
    AuthSessionRead,
    LoginRequest,
    RegisterRequest,
    UserRead,
    WorkspaceMembershipSummary,
)
from app.services.auth.service import AuthService

router = APIRouter(prefix="/auth", tags=["auth"])


def _set_auth_cookies(
    response: Response,
    settings: Settings,
    *,
    raw_session: str,
    raw_csrf: str,
) -> None:
    max_age = settings.SESSION_TTL_HOURS * 3600
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=raw_session,
        max_age=max_age,
        httponly=True,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        path="/",
    )
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=raw_csrf,
        max_age=max_age,
        httponly=False,
        samesite=settings.COOKIE_SAMESITE,
        secure=settings.COOKIE_SECURE,
        path="/",
    )


def _clear_auth_cookies(response: Response, settings: Settings) -> None:
    response.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
    response.delete_cookie(key=settings.CSRF_COOKIE_NAME, path="/")


@router.post("/register", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def register(
    payload: RegisterRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthResponse:
    service = AuthService(db, settings)
    user_agent = request.headers.get("User-Agent")
    ip_address = request.client.host if request.client else None
    user, _sess, raw_session, raw_csrf = service.register(
        email=payload.email,
        password=payload.password,
        display_name=payload.display_name,
        workspace_name=payload.workspace_name,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    _set_auth_cookies(response, settings, raw_session=raw_session, raw_csrf=raw_csrf)
    memberships = service.list_membership_summaries(user.id)
    return AuthResponse(
        user=UserRead.model_validate(user),
        csrf_token=raw_csrf,
        memberships=memberships,
    )


@router.post("/login", response_model=AuthResponse)
def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthResponse:
    service = AuthService(db, settings)
    user_agent = request.headers.get("User-Agent")
    ip_address = request.client.host if request.client else None
    user, _sess, raw_session, raw_csrf = service.login(
        email=payload.email,
        password=payload.password,
        user_agent=user_agent,
        ip_address=ip_address,
    )
    _set_auth_cookies(response, settings, raw_session=raw_session, raw_csrf=raw_csrf)
    memberships = service.list_membership_summaries(user.id)
    return AuthResponse(
        user=UserRead.model_validate(user),
        csrf_token=raw_csrf,
        memberships=memberships,
    )


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> Response:
    service = AuthService(db, settings)
    service.logout(auth.session, auth.user)
    _clear_auth_cookies(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.get("/me", response_model=AuthResponse)
def get_me(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> AuthResponse:
    service = AuthService(db, settings)
    memberships = service.list_membership_summaries(auth.user.id)
    csrf_cookie = request.cookies.get(settings.CSRF_COOKIE_NAME) or ""
    return AuthResponse(
        user=UserRead.model_validate(auth.user),
        csrf_token=csrf_cookie,
        memberships=memberships,
    )


@router.get("/sessions", response_model=list[AuthSessionRead])
def list_sessions(
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
) -> list[AuthSessionRead]:
    rows = SessionRepository(db).list_for_user(auth.user.id)
    return [
        AuthSessionRead(
            id=r.id,
            user_agent=r.user_agent,
            ip_address=r.ip_address,
            expires_at=r.expires_at,
            revoked_at=r.revoked_at,
            created_at=r.created_at,
            last_seen_at=r.last_seen_at,
            is_current=(r.id == auth.session.id),
        )
        for r in rows
    ]


@router.post("/sessions/{session_id}/revoke", status_code=status.HTTP_204_NO_CONTENT)
def revoke_session(
    session_id: uuid.UUID,
    response: Response,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> Response:
    repo = SessionRepository(db)
    target = repo.get_by_id_for_user(session_id, auth.user.id)
    if target is None:
        raise NotFoundError("Session not found.")
    repo.revoke(target)
    AuditRepository(db).record(
        action="auth.session_revoked",
        resource_type="session",
        resource_id=str(target.id),
        actor_user_id=auth.user.id,
        actor_email=auth.user.email,
        outcome="success",
    )
    db.commit()
    if target.id == auth.session.id:
        _clear_auth_cookies(response, settings)
    response.status_code = status.HTTP_204_NO_CONTENT
    return response


@router.post("/invitations/accept", response_model=WorkspaceMembershipSummary)
def accept_workspace_invitation(
    payload: AcceptInvitationRequest,
    auth: AuthContext = Depends(get_auth_context),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_app_settings),
) -> WorkspaceMembershipSummary:
    service = AuthService(db, settings)
    summary = service.accept_invitation(user=auth.user, raw_token=payload.token)
    get_cache_registry().invalidate_workspace(summary.workspace_id)
    return summary
