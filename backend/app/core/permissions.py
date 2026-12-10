from enum import Enum


class WorkspaceRole(str, Enum):
    OWNER = "owner"
    ANALYST = "analyst"
    VIEWER = "viewer"


class Permission(str, Enum):
    WORKSPACE_READ = "workspace:read"
    WORKSPACE_UPDATE = "workspace:update"
    WORKSPACE_MANAGE_MEMBERS = "workspace:manage_members"
    AUDIT_READ = "audit:read"

    DOCUMENT_READ = "document:read"
    DOCUMENT_UPLOAD = "document:upload"
    DOCUMENT_PROCESS = "document:process"
    DOCUMENT_DELETE = "document:delete"

    COMPLIANCE_READ = "compliance:read"
    COMPLIANCE_REVIEW = "compliance:review"
    COMPLIANCE_MANAGE_RULES = "compliance:manage_rules"

    RAG_QUERY = "rag:query"
    TRACE_READ = "trace:read"

    EVALUATION_READ = "evaluation:read"
    EVALUATION_RUN = "evaluation:run"


ROLE_PERMISSIONS: dict[WorkspaceRole, frozenset[Permission]] = {
    WorkspaceRole.OWNER: frozenset(Permission),
    WorkspaceRole.ANALYST: frozenset(
        {
            Permission.WORKSPACE_READ,
            Permission.DOCUMENT_READ,
            Permission.DOCUMENT_UPLOAD,
            Permission.DOCUMENT_PROCESS,
            Permission.COMPLIANCE_READ,
            Permission.COMPLIANCE_REVIEW,
            Permission.RAG_QUERY,
            Permission.TRACE_READ,
            Permission.EVALUATION_READ,
            Permission.EVALUATION_RUN,
        }
    ),
    WorkspaceRole.VIEWER: frozenset(
        {
            Permission.WORKSPACE_READ,
            Permission.DOCUMENT_READ,
            Permission.COMPLIANCE_READ,
            Permission.RAG_QUERY,
            Permission.EVALUATION_READ,
        }
    ),
}


def get_permissions_for_role(role: str | WorkspaceRole) -> list[str]:
    try:
        enum_role = WorkspaceRole(role)
    except ValueError:
        return []
    return sorted(p.value for p in ROLE_PERMISSIONS[enum_role])


def role_has_permission(role: str | WorkspaceRole, permission: Permission) -> bool:
    try:
        enum_role = WorkspaceRole(role)
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS[enum_role]
