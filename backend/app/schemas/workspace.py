import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")
    description: str | None = None


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = Field(default=None, max_length=500)


class WorkspaceRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    slug: str
    description: str | None
    created_at: datetime
    updated_at: datetime
    role: Literal["owner", "analyst", "viewer"] | None = None
    permissions: list[str] = Field(default_factory=list)


class WorkspaceMemberAdd(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    role: Literal["owner", "analyst", "viewer"] = "viewer"


class WorkspaceMemberRoleUpdate(BaseModel):
    role: Literal["owner", "analyst", "viewer"]


class WorkspaceMemberRead(BaseModel):
    membership_id: uuid.UUID
    workspace_id: uuid.UUID
    user_id: uuid.UUID
    email: str
    display_name: str
    role: Literal["owner", "analyst", "viewer"]
    is_active: bool
    created_at: datetime
    updated_at: datetime


class WorkspaceInvitationCreate(BaseModel):
    email: str = Field(min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    role: Literal["owner", "analyst", "viewer"] = "viewer"
    expires_hours: int = Field(default=72, ge=1, le=336)


class WorkspaceInvitationRead(BaseModel):
    id: uuid.UUID
    workspace_id: uuid.UUID
    email: str
    role: Literal["owner", "analyst", "viewer"]
    expires_at: datetime
    accepted_at: datetime | None = None
    created_at: datetime
    invitation_token: str | None = None  # Only returned once upon creation for local delivery


class WorkspaceDashboardRead(BaseModel):
    workspace_id: uuid.UUID
    workspace_name: str
    workspace_slug: str
    role: str
    total_documents: int
    processed_documents: int
    indexed_documents: int
    needs_attention_documents: int
    total_segments: int
    open_findings: int
    high_severity_findings: int
    status_distribution: dict[str, int] = Field(default_factory=dict)
    doc_type_distribution: dict[str, int] = Field(default_factory=dict)
    compliance_severity_distribution: dict[str, int] = Field(default_factory=dict)
    recent_queries: list[dict[str, Any]] = Field(default_factory=list)
    recent_jobs: list[dict[str, Any]] = Field(default_factory=list)
    recent_audit_events: list[dict[str, Any]] = Field(default_factory=list)
