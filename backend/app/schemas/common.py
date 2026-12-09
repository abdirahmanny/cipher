from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class PaginatedResponse(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int


class ErrorDetail(BaseModel):
    code: str
    message: str
    details: dict = Field(default_factory=dict)


class HealthComponent(BaseModel):
    status: str
    detail: str | None = None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    environment: str
    components: dict[str, HealthComponent]
    workspace_scoping_note: str = (
        "Workspace scoping uses X-Workspace-Id / workspace_id parameter; "
        "full authentication and RBAC are scheduled for Phase 4."
    )
