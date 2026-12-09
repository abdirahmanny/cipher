from datetime import UTC, datetime
from typing import Any

from pgvector.sqlalchemy import Vector
from sqlalchemy import JSON, Text
from sqlalchemy.dialects.postgresql import JSONB, TSVECTOR

# Use native PostgreSQL types and portable fallbacks on SQLite for unit tests.
JSONType = JSONB().with_variant(JSON(), "sqlite")
Vector384Type = Vector(384).with_variant(JSON(), "sqlite")
TSVectorType = TSVECTOR().with_variant(Text(), "sqlite")


def utc_now() -> datetime:
    return datetime.now(UTC)


def default_dict() -> dict[str, Any]:
    return {}


def default_list() -> list[Any]:
    return []
