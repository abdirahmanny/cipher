from datetime import UTC, datetime
from typing import Any

from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

# Use native JSONB on PostgreSQL and portable JSON on SQLite for unit tests.
JSONType = JSONB().with_variant(JSON(), "sqlite")


def utc_now() -> datetime:
    return datetime.now(UTC)


def default_dict() -> dict[str, Any]:
    return {}


def default_list() -> list[Any]:
    return []
