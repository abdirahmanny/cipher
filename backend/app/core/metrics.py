"""Lightweight in-process observability & stage telemetry collector (Phase 5).

Tracks API request counts/latencies/errors, pipeline stage durations, provider failures,
background job outcomes, and process RSS memory without requiring external paid stacks.
Never stores authentication tokens, passwords, API keys, or document text.
"""

from __future__ import annotations

import math
import threading
import time
from collections import defaultdict, deque
from pathlib import Path
from typing import Any


def read_process_memory_mb() -> dict[str, float | None]:
    """Read Linux /proc/self/status VmRSS and VmHWM (peak RSS) when available."""
    status_path = Path("/proc/self/status")
    if not status_path.is_file():
        return {"rss_mb": None, "peak_rss_mb": None}
    rss_kb = None
    hwm_kb = None
    for line in status_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        if line.startswith("VmRSS:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                rss_kb = int(parts[1])
        elif line.startswith("VmHWM:"):
            parts = line.split()
            if len(parts) >= 2 and parts[1].isdigit():
                hwm_kb = int(parts[1])
    return {
        "rss_mb": round(rss_kb / 1024.0, 2) if rss_kb is not None else None,
        "peak_rss_mb": round(hwm_kb / 1024.0, 2) if hwm_kb is not None else None,
    }


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


class TelemetryCollector:
    """Thread-safe ring-buffered operational metrics collector."""

    def __init__(self, *, window_size: int = 500) -> None:
        self._lock = threading.RLock()
        self._started_at = time.time()
        self._window = window_size
        self._request_counts: dict[str, int] = defaultdict(int)
        self._status_counts: dict[str, int] = defaultdict(int)
        self._error_count = 0
        self._api_latencies: deque[float] = deque(maxlen=window_size)
        self._stage_latencies: dict[str, deque[float]] = defaultdict(
            lambda: deque(maxlen=window_size)
        )
        self._job_outcomes: dict[str, int] = defaultdict(int)
        self._provider_failures: dict[str, int] = defaultdict(int)

    def record_http_request(self, method: str, path: str, status_code: int, duration_ms: float) -> None:
        # Normalize UUID segments in paths so cardinality stays bounded
        segments = []
        for seg in path.split("/"):
            if len(seg) == 36 and seg.count("-") == 4:
                segments.append("{id}")
            else:
                segments.append(seg)
        route_key = f"{method.upper()} {'/'.join(segments)}"
        with self._lock:
            self._request_counts[route_key] += 1
            self._status_counts[str(status_code)] += 1
            if status_code >= 500:
                self._error_count += 1
            self._api_latencies.append(round(duration_ms, 2))

    def record_stage(self, stage_name: str, duration_ms: float) -> None:
        with self._lock:
            self._stage_latencies[stage_name].append(round(duration_ms, 2))

    def record_job_outcome(self, outcome: str) -> None:
        with self._lock:
            self._job_outcomes[outcome.upper()] += 1

    def record_provider_failure(self, provider: str) -> None:
        with self._lock:
            self._provider_failures[provider.lower()] += 1

    def snapshot(self, *, cache_stats: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._lock:
            api_vals = list(self._api_latencies)
            total_req = sum(self._request_counts.values())
            stages = {}
            for name, vals_dq in sorted(self._stage_latencies.items()):
                vals = list(vals_dq)
                stages[name] = {
                    "count": len(vals),
                    "mean_ms": round(sum(vals) / len(vals), 2) if vals else 0.0,
                    "p50_ms": _percentile(vals, 50),
                    "p95_ms": _percentile(vals, 95),
                }
            return {
                "uptime_seconds": round(time.time() - self._started_at, 1),
                "total_requests": total_req,
                "server_error_count": self._error_count,
                "error_rate": round(self._error_count / total_req, 4) if total_req else 0.0,
                "status_distribution": dict(self._status_counts),
                "top_routes": dict(
                    sorted(self._request_counts.items(), key=lambda kv: kv[1], reverse=True)[:15]
                ),
                "api_latency_ms": {
                    "samples": len(api_vals),
                    "mean_ms": round(sum(api_vals) / len(api_vals), 2) if api_vals else 0.0,
                    "p50_ms": _percentile(api_vals, 50),
                    "p95_ms": _percentile(api_vals, 95),
                },
                "stage_latencies_ms": stages,
                "job_outcomes": dict(self._job_outcomes),
                "provider_failures": dict(self._provider_failures),
                "process_memory": read_process_memory_mb(),
                "caches": cache_stats or {},
            }

    def prometheus_text(self, *, cache_stats: dict[str, Any] | None = None) -> str:
        snap = self.snapshot(cache_stats=cache_stats)
        lines = [
            "# HELP cipher_http_requests_total Total HTTP requests recorded.",
            "# TYPE cipher_http_requests_total counter",
            f"cipher_http_requests_total {snap['total_requests']}",
            "# HELP cipher_http_server_errors_total Total 5xx responses recorded.",
            "# TYPE cipher_http_server_errors_total counter",
            f"cipher_http_server_errors_total {snap['server_error_count']}",
            "# HELP cipher_api_latency_p95_ms P95 HTTP request latency in milliseconds.",
            "# TYPE cipher_api_latency_p95_ms gauge",
            f"cipher_api_latency_p95_ms {snap['api_latency_ms']['p95_ms']}",
        ]
        rss = snap["process_memory"].get("rss_mb")
        if rss is not None:
            lines.extend([
                "# HELP cipher_process_rss_mb Process resident set size in MiB.",
                "# TYPE cipher_process_rss_mb gauge",
                f"cipher_process_rss_mb {rss}",
            ])
        for stage, st in snap["stage_latencies_ms"].items():
            safe_stage = stage.replace("-", "_")
            lines.append(f'cipher_stage_mean_ms{{stage="{safe_stage}"}} {st["mean_ms"]}')
        return "\n".join(lines) + "\n"


_TELEMETRY = TelemetryCollector()


def get_telemetry() -> TelemetryCollector:
    return _TELEMETRY
