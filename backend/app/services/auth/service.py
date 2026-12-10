import re
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.exceptions import (
    ConflictError,
    ForbiddenError,
    NotFoundError,
    RateLimitError,
    UnauthorizedError,
    ValidationError,
)
from app.core.permissions import WorkspaceRole, get_permissions_for_role
from app.core.security import (
    check_login_rate_limit,
    clear_login_rate_limit,
    generate_opaque_token,
    hash_password,
    hash_token,
    normalize_email,
    password_needs_rehash,
    record_failed_login_attempt,
    verify_dummy_password,
    verify_password,
)
from app.models.auth import AuthSession, User
from app.repositories.audit_repo import AuditRepository
from app.repositories.auth_repo import (
    InvitationRepository,
    MembershipRepository,
    SessionRepository,
    UserRepository,
)
from app.repositories.workspace_repo import WorkspaceRepository
from app.schemas.auth import WorkspaceMembershipSummary


def _slugify(value: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return (base or "workspace")[:80]


class AuthService:
    """Handles local Argon2id registration, login rate limiting, opaque sessions, and RBAC memberships."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.user_repo = UserRepository(db)
        self.session_repo = SessionRepository(db)
        self.membership_repo = MembershipRepository(db)
        self.invitation_repo = InvitationRepository(db)
        self.workspace_repo = WorkspaceRepository(db)
        self.audit_repo = AuditRepository(db)

    def _create_session_for_user(
        self,
        user: User,
        *,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[AuthSession, str, str]:
        raw_session = generate_opaque_token(32)
        raw_csrf = generate_opaque_token(24)
        expires_at = datetime.now(UTC) + timedelta(hours=self.settings.SESSION_TTL_HOURS)
        sess = self.session_repo.create(
            user_id=user.id,
            token_hash=hash_token(raw_session),
            csrf_token_hash=hash_token(raw_csrf),
            expires_at=expires_at,
            user_agent=user_agent,
            ip_address=ip_address,
        )
        return sess, raw_session, raw_csrf

    def register(
        self,
        *,
        email: str,
        password: str,
        display_name: str,
        workspace_name: str | None = None,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, AuthSession, str, str]:
        norm = normalize_email(email)
        if self.user_repo.get_by_email(norm) is not None:
            raise ConflictError("An account with this email could not be created.")

        user = self.user_repo.create(
            email=norm,
            display_name=display_name,
            password_hash=hash_password(password),
        )

        ws_title = (workspace_name or f"{display_name.strip()}'s Workspace").strip()
        base_slug = _slugify(ws_title)
        slug = f"{base_slug}-{str(user.id)[:8]}"
        ws = self.workspace_repo.create(
            name=ws_title,
            slug=slug,
            description="Personal authenticated workspace.",
        )
        self.membership_repo.create(
            workspace_id=ws.id,
            user_id=user.id,
            role=WorkspaceRole.OWNER.value,
            created_by_user_id=user.id,
        )

        sess, raw_session, raw_csrf = self._create_session_for_user(
            user, user_agent=user_agent, ip_address=ip_address
        )
        self.audit_repo.record(
            action="auth.register",
            resource_type="user",
            resource_id=str(user.id),
            workspace_id=ws.id,
            actor_user_id=user.id,
            actor_email=user.email,
            outcome="success",
            details={"workspace_slug": ws.slug},
        )
        self.db.commit()
        return user, sess, raw_session, raw_csrf

    def login(
        self,
        *,
        email: str,
        password: str,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> tuple[User, AuthSession, str, str]:
        norm = normalize_email(email)
        rate_keys = [f"email:{norm}"]
        if ip_address:
            rate_keys.append(f"ip:{ip_address}")

        for rk in rate_keys:
            allowed, retry_after = check_login_rate_limit(
                rk,
                max_attempts=self.settings.LOGIN_RATE_LIMIT_MAX_ATTEMPTS,
                window_seconds=self.settings.LOGIN_RATE_LIMIT_WINDOW_SECONDS,
            )
            if not allowed:
                raise RateLimitError(
                    "Too many failed authentication attempts. Try again later.",
                    details={"retry_after_seconds": retry_after},
                )

        user = self.user_repo.get_by_email(norm)
        if user is None:
            verify_dummy_password(password)
            for rk in rate_keys:
                record_failed_login_attempt(rk)
            self.audit_repo.record(
                action="auth.login_failed",
                resource_type="session",
                actor_email=norm,
                outcome="denied",
                details={"reason": "invalid_credentials"},
            )
            self.db.commit()
            raise UnauthorizedError("Invalid email or password.")

        if not user.is_active or not verify_password(password, user.password_hash):
            for rk in rate_keys:
                record_failed_login_attempt(rk)
            self.audit_repo.record(
                action="auth.login_failed",
                resource_type="session",
                actor_user_id=user.id,
                actor_email=user.email,
                outcome="denied",
                details={"reason": "invalid_credentials"},
            )
            self.db.commit()
            raise UnauthorizedError("Invalid email or password.")

        if password_needs_rehash(user.password_hash):
            user.password_hash = hash_password(password)

        for rk in rate_keys:
            clear_login_rate_limit(rk)

        sess, raw_session, raw_csrf = self._create_session_for_user(
            user, user_agent=user_agent, ip_address=ip_address
        )
        self.audit_repo.record(
            action="auth.login",
            resource_type="session",
            resource_id=str(sess.id),
            actor_user_id=user.id,
            actor_email=user.email,
            outcome="success",
            details={"ip_address": ip_address},
        )
        self.db.commit()
        return user, sess, raw_session, raw_csrf

    def logout(self, session: AuthSession, user: User) -> None:
        self.session_repo.revoke(session)
        self.audit_repo.record(
            action="auth.logout",
            resource_type="session",
            resource_id=str(session.id),
            actor_user_id=user.id,
            actor_email=user.email,
            outcome="success",
        )
        self.db.commit()

    def list_membership_summaries(self, user_id: uuid.UUID) -> list[WorkspaceMembershipSummary]:
        memberships = self.membership_repo.list_for_user(user_id)
        out: list[WorkspaceMembershipSummary] = []
        for m in memberships:
            ws = self.workspace_repo.get_by_id(m.workspace_id)
            if ws is None:
                continue
            out.append(
                WorkspaceMembershipSummary(
                    workspace_id=ws.id,
                    workspace_name=ws.name,
                    workspace_slug=ws.slug,
                    workspace_description=ws.description,
                    role=m.role,  # type: ignore[arg-type]
                    permissions=get_permissions_for_role(m.role),
                )
            )
        return out

    def accept_invitation(self, *, user: User, raw_token: str) -> WorkspaceMembershipSummary:
        inv = self.invitation_repo.get_active_by_token_hash(hash_token(raw_token.strip()))
        if inv is None:
            raise ValidationError("Invitation token is invalid or expired.")
        if normalize_email(inv.email) != normalize_email(user.email):
            raise ForbiddenError("This invitation was issued for a different email address.")

        existing = self.membership_repo.get_membership(inv.workspace_id, user.id)
        if existing is not None:
            existing.role = inv.role
        else:
            self.membership_repo.create(
                workspace_id=inv.workspace_id,
                user_id=user.id,
                role=inv.role,
                created_by_user_id=inv.invited_by_user_id,
            )
        inv.accepted_at = datetime.now(UTC)
        ws = self.workspace_repo.get_by_id(inv.workspace_id)
        if ws is None:
            raise NotFoundError("Invited workspace no longer exists.")

        self.audit_repo.record(
            action="workspace.invitation_accepted",
            resource_type="workspace_membership",
            resource_id=str(user.id),
            workspace_id=ws.id,
            actor_user_id=user.id,
            actor_email=user.email,
            outcome="success",
            details={"role": inv.role},
        )
        self.db.commit()
        return WorkspaceMembershipSummary(
            workspace_id=ws.id,
            workspace_name=ws.name,
            workspace_slug=ws.slug,
            workspace_description=ws.description,
            role=inv.role,  # type: ignore[arg-type]
            permissions=get_permissions_for_role(inv.role),
        )
