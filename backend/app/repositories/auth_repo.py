import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.security import normalize_email
from app.models.auth import (
    AuthSession,
    User,
    WorkspaceInvitation,
    WorkspaceMembership,
)


class UserRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    def get_by_email(self, email: str) -> User | None:
        norm = normalize_email(email)
        return self.db.scalar(select(User).where(func.lower(User.email) == norm))

    def create(
        self,
        *,
        email: str,
        display_name: str,
        password_hash: str,
        is_active: bool = True,
    ) -> User:
        user = User(
            email=normalize_email(email),
            display_name=display_name.strip(),
            password_hash=password_hash,
            is_active=is_active,
        )
        self.db.add(user)
        self.db.flush()
        return user


class SessionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        user_id: uuid.UUID,
        token_hash: str,
        csrf_token_hash: str,
        expires_at: datetime,
        user_agent: str | None = None,
        ip_address: str | None = None,
    ) -> AuthSession:
        sess = AuthSession(
            user_id=user_id,
            token_hash=token_hash,
            csrf_token_hash=csrf_token_hash,
            expires_at=expires_at,
            user_agent=(user_agent or "")[:255] or None,
            ip_address=(ip_address or "")[:64] or None,
        )
        self.db.add(sess)
        self.db.flush()
        return sess

    def get_active_by_token_hash(self, token_hash: str) -> AuthSession | None:
        sess = self.db.scalar(
            select(AuthSession)
            .options(selectinload(AuthSession.user))
            .where(AuthSession.token_hash == token_hash)
        )
        if sess is None or sess.revoked_at is not None:
            return None
        now = datetime.now(UTC)
        exp = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=UTC)
        if exp <= now:
            return None
        if not sess.user or not sess.user.is_active:
            return None
        return sess

    def list_for_user(self, user_id: uuid.UUID) -> list[AuthSession]:
        stmt = (
            select(AuthSession)
            .where(AuthSession.user_id == user_id)
            .order_by(AuthSession.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())

    def get_by_id_for_user(self, session_id: uuid.UUID, user_id: uuid.UUID) -> AuthSession | None:
        return self.db.scalar(
            select(AuthSession).where(
                AuthSession.id == session_id,
                AuthSession.user_id == user_id,
            )
        )

    def revoke(self, session: AuthSession) -> None:
        session.revoked_at = datetime.now(UTC)
        self.db.flush()


class MembershipRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_membership(
        self, workspace_id: uuid.UUID, user_id: uuid.UUID
    ) -> WorkspaceMembership | None:
        return self.db.scalar(
            select(WorkspaceMembership).where(
                WorkspaceMembership.workspace_id == workspace_id,
                WorkspaceMembership.user_id == user_id,
            )
        )

    def list_for_user(self, user_id: uuid.UUID) -> list[WorkspaceMembership]:
        stmt = (
            select(WorkspaceMembership)
            .where(WorkspaceMembership.user_id == user_id)
            .order_by(WorkspaceMembership.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def list_for_workspace(self, workspace_id: uuid.UUID) -> list[WorkspaceMembership]:
        stmt = (
            select(WorkspaceMembership)
            .options(selectinload(WorkspaceMembership.user))
            .where(WorkspaceMembership.workspace_id == workspace_id)
            .order_by(WorkspaceMembership.created_at.asc())
        )
        return list(self.db.scalars(stmt).all())

    def count_owners(self, workspace_id: uuid.UUID) -> int:
        stmt = select(func.count()).where(
            WorkspaceMembership.workspace_id == workspace_id,
            WorkspaceMembership.role == "owner",
        )
        return int(self.db.scalar(stmt) or 0)

    def create(
        self,
        *,
        workspace_id: uuid.UUID,
        user_id: uuid.UUID,
        role: str,
        created_by_user_id: uuid.UUID | None = None,
    ) -> WorkspaceMembership:
        m = WorkspaceMembership(
            workspace_id=workspace_id,
            user_id=user_id,
            role=role,
            created_by_user_id=created_by_user_id,
        )
        self.db.add(m)
        self.db.flush()
        return m

    def delete(self, membership: WorkspaceMembership) -> None:
        self.db.delete(membership)
        self.db.flush()


class InvitationRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def create(
        self,
        *,
        workspace_id: uuid.UUID,
        email: str,
        role: str,
        token_hash: str,
        invited_by_user_id: uuid.UUID,
        expires_at: datetime,
    ) -> WorkspaceInvitation:
        inv = WorkspaceInvitation(
            workspace_id=workspace_id,
            email=normalize_email(email),
            role=role,
            token_hash=token_hash,
            invited_by_user_id=invited_by_user_id,
            expires_at=expires_at,
        )
        self.db.add(inv)
        self.db.flush()
        return inv

    def get_active_by_token_hash(self, token_hash: str) -> WorkspaceInvitation | None:
        inv = self.db.scalar(
            select(WorkspaceInvitation).where(WorkspaceInvitation.token_hash == token_hash)
        )
        if inv is None or inv.accepted_at is not None:
            return None
        now = datetime.now(UTC)
        exp = inv.expires_at if inv.expires_at.tzinfo else inv.expires_at.replace(tzinfo=UTC)
        if exp <= now:
            return None
        return inv

    def list_for_workspace(self, workspace_id: uuid.UUID) -> list[WorkspaceInvitation]:
        stmt = (
            select(WorkspaceInvitation)
            .where(WorkspaceInvitation.workspace_id == workspace_id)
            .order_by(WorkspaceInvitation.created_at.desc())
        )
        return list(self.db.scalars(stmt).all())
