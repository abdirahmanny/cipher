"""Controlled local load & concurrency harness for Cipher (1, 5, 10 concurrent users).

Uses httpx.AsyncClient with authenticated session cookies & CSRF tokens against
http://localhost:8000 without calling paid APIs or generating uncontrolled LLM traffic.
"""

from __future__ import annotations

import asyncio
import json
import math
import statistics
import time
from pathlib import Path
from typing import Any

import httpx


def _pct(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    ordered = sorted(vals)
    idx = max(0, min(len(ordered) - 1, math.ceil((p / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 2)


async def _run_scenario(
    base_url: str,
    cookies: dict[str, str],
    csrf: str,
    workspace_id: str,
    *,
    name: str,
    method: str,
    path: str,
    body: dict[str, Any] | None,
    concurrency: int,
    requests_per_worker: int,
) -> dict[str, Any]:
    latencies: list[float] = []
    errors = 0
    headers = {"X-Workspace-Id": workspace_id}
    if method != "GET":
        headers["X-CSRF-Token"] = csrf

    t_start = time.perf_counter()

    async def worker(client: httpx.AsyncClient) -> None:
        nonlocal errors
        for _ in range(requests_per_worker):
            req_t0 = time.perf_counter()
            try:
                if method == "GET":
                    resp = await client.get(f"{base_url}{path}", headers=headers)
                else:
                    resp = await client.post(f"{base_url}{path}", headers=headers, json=body)
                ms = (time.perf_counter() - req_t0) * 1000.0
                latencies.append(round(ms, 2))
                if resp.status_code >= 400:
                    errors += 1
            except Exception:
                ms = (time.perf_counter() - req_t0) * 1000.0
                latencies.append(round(ms, 2))
                errors += 1

    limits = httpx.Limits(max_connections=concurrency + 10, max_keepalive_connections=concurrency + 5)
    async with httpx.AsyncClient(cookies=cookies, timeout=60.0, limits=limits) as client:
        await asyncio.gather(*[worker(client) for _ in range(concurrency)])

    wall_s = max(0.001, time.perf_counter() - t_start)
    total = len(latencies)
    return {
        "scenario": name,
        "concurrency": concurrency,
        "total_requests": total,
        "errors": errors,
        "error_rate": round(errors / max(1, total), 4),
        "throughput_rps": round(total / wall_s, 2),
        "wall_seconds": round(wall_s, 2),
        "mean_ms": round(statistics.mean(latencies), 2) if latencies else 0.0,
        "median_ms": round(statistics.median(latencies), 2) if latencies else 0.0,
        "p95_ms": _pct(latencies, 95),
    }


async def main() -> dict[str, Any]:
    base_url = "http://localhost:8000"
    async with httpx.AsyncClient(timeout=30.0) as client:
        login_resp = await client.post(
            f"{base_url}/api/v1/auth/login",
            json={"email": "owner@cipher.local", "password": "CipherDevDemo!2026"},
        )
        login_resp.raise_for_status()
        auth_data = login_resp.json()
        csrf = auth_data["csrf_token"]
        memberships = auth_data["memberships"]
        ws = next((m for m in memberships if m["workspace_slug"] == "phase5-eval-ws"), memberships[0])
        ws_id = ws["workspace_id"]
        cookies = dict(login_resp.cookies)

    scenarios = [
        ("documents_list", "GET", "/api/v1/documents?limit=20&offset=0", None, [1, 5, 10], 4),
        ("dashboard_summary", "GET", f"/api/v1/workspaces/{ws_id}/dashboard", None, [1, 5, 10], 4),
        ("vector_search", "POST", "/api/v1/rag/search", {"query": "HPLC assay purity moisture specification", "strategy": "vector", "top_k": 5, "min_similarity": 0.0}, [1, 5, 10], 3),
        ("hybrid_rrf_search", "POST", "/api/v1/rag/search", {"query": "COA-P5-0001-R2 batch yield reconciliation", "strategy": "hybrid_rrf", "top_k": 5, "min_similarity": 0.0}, [1, 5, 10], 3),
        ("hybrid_rerank_search", "POST", "/api/v1/rag/search", {"query": "compare stability moisture envelope ICH Q1A", "strategy": "hybrid_rerank", "top_k": 5, "rerank_candidates": 10, "min_similarity": 0.0}, [1, 5], 2),
    ]

    results: list[dict[str, Any]] = []
    for name, method, path, body, levels, per_worker in scenarios:
        for conc in levels:
            res = await _run_scenario(
                base_url,
                cookies,
                csrf,
                ws_id,
                name=name,
                method=method,
                path=path,
                body=body,
                concurrency=conc,
                requests_per_worker=per_worker,
            )
            results.append(res)
            print(f"[{name} c={conc}] rps={res['throughput_rps']} mean={res['mean_ms']}ms p95={res['p95_ms']}ms err={res['error_rate']}")

    # Capture observability snapshot cleanly after load test
    async with httpx.AsyncClient(cookies=cookies, timeout=15.0) as client:
        obs_resp = await client.get(
            f"{base_url}/api/v1/observability/metrics",
            headers={"X-Workspace-Id": ws_id},
        )
        obs = obs_resp.json() if obs_resp.status_code == 200 else {}

    out = {
        "workspace_slug": ws["workspace_slug"],
        "workspace_id": ws_id,
        "results": results,
        "observability_after_load": obs,
    }
    report_path = Path("evaluation/reports/phase5_load_test.json")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    return out


if __name__ == "__main__":
    asyncio.run(main())
