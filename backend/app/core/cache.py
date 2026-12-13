"""Workspace-isolated, bounded, observable in-process caches for Phase 5.

Zero Redis dependency: uses thread-safe OrderedDict LRU + monotonic TTL expiration.
All workspace-scoped caches enforce explicit workspace_id keys and immediate invalidation
on document mutation, deletion, or membership/role revocation. Never caches secrets.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
import uuid
from collections import OrderedDict
from dataclasses import dataclass
from typing import Any


@dataclass
class _CacheEntry:
    value: Any
    expires_at: float


class BoundedLRUTTLCache:
    """Thread-safe bounded LRU cache with TTL and observability counters."""

    def __init__(self, *, name: str, max_entries: int = 256, ttl_seconds: float = 120.0) -> None:
        self.name = name
        self.max_entries = max(1, max_entries)
        self.ttl_seconds = max(0.0, ttl_seconds)
        self._lock = threading.RLock()
        self._store: OrderedDict[str, _CacheEntry] = OrderedDict()
        self.hits = 0
        self.misses = 0
        self.evictions = 0
        self.invalidations = 0

    def get(self, key: str) -> tuple[bool, Any]:
        now = time.monotonic()
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self.misses += 1
                return False, None
            if self.ttl_seconds > 0 and now >= entry.expires_at:
                del self._store[key]
                self.misses += 1
                return False, None
            self._store.move_to_end(key)
            self.hits += 1
            return True, entry.value

    def set(self, key: str, value: Any) -> None:
        expires_at = time.monotonic() + self.ttl_seconds if self.ttl_seconds > 0 else float("inf")
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
                self._store[key] = _CacheEntry(value=value, expires_at=expires_at)
                return
            if len(self._store) >= self.max_entries:
                self._store.popitem(last=False)
                self.evictions += 1
            self._store[key] = _CacheEntry(value=value, expires_at=expires_at)

    def invalidate_prefix(self, prefix: str) -> int:
        removed = 0
        with self._lock:
            keys = [k for k in self._store if k.startswith(prefix)]
            for k in keys:
                del self._store[k]
                removed += 1
            if removed:
                self.invalidations += removed
        return removed

    def clear(self) -> int:
        with self._lock:
            count = len(self._store)
            self._store.clear()
            self.invalidations += count
            return count

    def stats(self) -> dict[str, Any]:
        with self._lock:
            total = self.hits + self.misses
            return {
                "name": self.name,
                "size": len(self._store),
                "max_entries": self.max_entries,
                "ttl_seconds": self.ttl_seconds,
                "hits": self.hits,
                "misses": self.misses,
                "hit_rate": round(self.hits / total, 4) if total > 0 else 0.0,
                "evictions": self.evictions,
                "invalidations": self.invalidations,
            }


def stable_cache_key(*parts: Any) -> str:
    payload = json.dumps(parts, sort_keys=True, default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


class CipherCacheRegistry:
    """Process-wide registry managing bounded query embedding & workspace-scoped caches."""

    def __init__(self) -> None:
        self.query_embeddings = BoundedLRUTTLCache(
            name="query_embeddings", max_entries=512, ttl_seconds=1800.0
        )
        self.retrieval_results = BoundedLRUTTLCache(
            name="retrieval_results", max_entries=256, ttl_seconds=120.0
        )
        self.dashboard_summaries = BoundedLRUTTLCache(
            name="dashboard_summaries", max_entries=128, ttl_seconds=30.0
        )
        self._lock = threading.RLock()
        self._workspace_epochs: dict[str, int] = {}

    def workspace_epoch(self, workspace_id: uuid.UUID | str) -> int:
        ws = str(workspace_id)
        with self._lock:
            return self._workspace_epochs.get(ws, 0)

    def invalidate_workspace(self, workspace_id: uuid.UUID | str) -> dict[str, int]:
        """Bump workspace epoch & purge workspace-keyed retrieval/dashboard caches atomically."""
        ws = str(workspace_id)
        prefix = f"ws:{ws}:"
        with self._lock:
            self._workspace_epochs[ws] = self._workspace_epochs.get(ws, 0) + 1
            ret_removed = self.retrieval_results.invalidate_prefix(prefix)
            dash_removed = self.dashboard_summaries.invalidate_prefix(prefix)
        return {
            "workspace_id": ws,  # type: ignore[dict-item]
            "retrieval_invalidated": ret_removed,
            "dashboard_invalidated": dash_removed,
        }

    def retrieval_key(
        self,
        *,
        workspace_id: uuid.UUID | str,
        strategy: str,
        query: str,
        top_k: int,
        min_similarity: float,
        filters: dict[str, Any],
        extra: dict[str, Any] | None = None,
    ) -> str:
        ws = str(workspace_id)
        epoch = self.workspace_epoch(ws)
        digest = stable_cache_key(strategy, query.strip(), top_k, min_similarity, filters, extra or {})
        return f"ws:{ws}:e{epoch}:{digest}"

    def dashboard_key(self, workspace_id: uuid.UUID | str) -> str:
        ws = str(workspace_id)
        epoch = self.workspace_epoch(ws)
        return f"ws:{ws}:e{epoch}:summary"

    def all_stats(self) -> dict[str, Any]:
        return {
            "query_embeddings": self.query_embeddings.stats(),
            "retrieval_results": self.retrieval_results.stats(),
            "dashboard_summaries": self.dashboard_summaries.stats(),
        }

    def reset_all(self) -> None:
        self.query_embeddings.clear()
        self.retrieval_results.clear()
        self.dashboard_summaries.clear()
        with self._lock:
            self._workspace_epochs.clear()


_CACHE_REGISTRY = CipherCacheRegistry()


def get_cache_registry() -> CipherCacheRegistry:
    return _CACHE_REGISTRY
