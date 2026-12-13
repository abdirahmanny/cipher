# PERFORMANCE.md — Cipher Optimization, Indexing, Caching & Load Testing

> **Hardware Environment**: Windows 11 WSL2 Docker Desktop, Python 3.11 Linux containers, PostgreSQL 16 + `pgvector`, `8` logical CPU processors (CPU-only inference), `15.6 GB` physical RAM (`7.558 GiB` Docker memory limit).

---

## 1. pgvector Index Study: Exact Cosine vs. HNSW (`1,553` Chunks)

Migration `0005_phase5_hnsw_and_indexes` adds an HNSW cosine index (`m=16, ef_construction=64`, `vector_cosine_ops`) alongside an expression index on `(workspace_id, (metadata_snapshot->>'doc_identifier'))`.

### Measured Comparison on 166 Held-Out Queries (`phase5-eval-ws`)

| Vector Mode | Recall@1 | Recall@5 | MRR | Mean Latency (ms) | P95 Latency (ms) | Index / Table Size |
|---|---|---|---|---|---|---|
| **Exact Cosine (`VECTOR_SEARCH_USE_HNSW=false`)** | `0.2714` | `0.5750` | `0.4366` | `23.11` | `28.92` | Table: `1,808 kB` |
| **HNSW (`ef_search=40`)** | `0.2714` | `0.5750` | `0.4366` | `23.02` | `27.80` | Index: `3,160 kB` |
| **HNSW (`ef_search=100`)** | `0.2714` | `0.5750` | `0.4366` | `22.90` | `27.71` | Index: `3,160 kB` |

### `EXPLAIN (ANALYZE, BUFFERS)` Findings
- **Forced Index/Seq Scan Comparison**:
  - **Exact Sequential Scan** (`enable_indexscan=off, enable_bitmapscan=off`): `Seq Scan on document_chunks dc` + `Hash Join documents d` -> **`Execution Time: 4.072 ms`** (`Planning Time: 0.620 ms`, `Buffers: shared hit=4894`).
  - **Index-Favored Plan** (`enable_seqscan=off, hnsw.ef_search=100`): PostgreSQL planned `Bitmap Index Scan on ix_document_chunks_ws_doc_id_expr` + `Bitmap Heap Scan` + `Sort` -> **`Execution Time: 6.129 ms`** (`Planning Time: 0.336 ms`) rather than scanning the HNSW index due to the workspace + `d.indexing_status = 'INDEXED'` join predicate and small `1,553`-row table size.
- **Architectural Decision**: Keep `VECTOR_SEARCH_USE_HNSW=false` as the default at `<10K` chunks (exact cosine parity, zero recall loss under workspace filters, ~`4.1 ms` DB scan), while retaining the HNSW index and runtime flag (`VECTOR_SEARCH_USE_HNSW=true`, `VECTOR_HNSW_EF_SEARCH=100`) for larger multi-hundred-thousand-chunk datasets.

---

## 2. CPU Cross-Encoder Optimization (`BAAI/bge-reranker-base`)

During baseline profiling, PyTorch defaulted inside the Linux container to **`torch.get_num_threads() == 1`**, causing `bge-reranker-base` (278M params, 10 candidate pairs, `max_length=512`, `batch_size=4`) to take `4,744.5 ms` per query.

### Isolated Thread, Batch Size & Sequence-Length Micro-Benchmark (10 Pairs, ~250 Tokens)

| Config (`threads`, `batch_size`, `max_length`) | Measured Latency (ms) | Notes |
|---|---|---|
| `threads=1, bs=4, max_len=512` *(Old container default)* | `4,744.5` | Single-core saturation |
| **`threads=4, bs=4, max_len=512`** *(New `CPU_TORCH_THREADS=4`)* | **`1,680.6`** | **2.82x speedup** on isolated micro-pass |
| `threads=4, bs=8, max_len=512` | `2,036.9` | Padding overhead increases slightly at `bs=8` |
| `threads=8, bs=4, max_len=512` | `3,418.5` | OpenMP barrier contention at small batch size |
| `threads=8, bs=10, max_len=512` | `1,899.6` | Parallelizes well only at full candidate batch |
| `threads=8, bs=8, max_len=384` | `1,693.3` | Shorter sequence cap improves throughput cleanly |

*Note on Long Full-Chunk Inputs*: When reranking full `480`-token corpus chunks (~`512` token sequence ceiling), CPU latency measures `~4.03 s` mean (`4.97 s` P95) in full benchmark sweeps because attention is quadratic up to `max_length=512`.

### Dev Split Reranker Window Tuning (`phase5_dev_eval.json`, 50 Qs) & Adaptive Strategy

| Strategy / Window | Dev Recall@1 | Dev Recall@5 | Dev MRR | Dev Mean Latency (ms) | Held-Out MRR | Held-Out Mean (ms) |
|---|---|---|---|---|---|---|
| `hybrid_rerank` (`window=5`) | `0.7750` | `0.8000` | `0.7875` | `1,940.76` | — | — |
| `hybrid_rerank` (`window=10`) | `0.7750` | `0.8250` | `0.8000` | `4,099.49` | `0.9964` | `4,032.60` |
| `hybrid_rerank` (`window=15`) | `0.8000` | `0.8250` | `0.8250` | `5,959.42` | — | — |
| **`adaptive`** *(Experimental RRF + conditional rerank)* | `0.7750` | `0.8250` | `0.7958` | `2,766.10` | **`0.9774`** | **`2,922.88`** |

- **Default Strategy Recommendation**: Keep `RETRIEVAL_DEFAULT_STRATEGY=hybrid_rerank` (`window=10`) for maximum accuracy (`0.9964` MRR, `0.9357` R@1), expose **`hybrid_rrf`** (`216.8 ms` mean latency, `0.9929` R@5) as the fast interactive default, and offer **`adaptive`** as an experimental middle ground (~27.5% latency reduction vs full reranking with `0.9774` MRR).

---

## 3. Bounded In-Process Caching (`CipherCacheRegistry`)

Replaced distributed Redis with a bounded, thread-safe `OrderedDict` LRU + monotonic TTL cache (`app/core/cache.py`):
- **`query_embeddings`**: `max_entries=512`, `ttl=1800s` (keyed by model, version, normalized query).
- **`retrieval_results`**: `max_entries=256`, `ttl=120s` (keyed by `ws:{workspace_id}:e{epoch}:{sha256(strategy, query, filters)}`).
- **`dashboard_summaries`**: `max_entries=128`, `ttl=30s` (keyed by `ws:{workspace_id}:e{epoch}:summary:{role}` so Owner audit-event counts never leak to Viewers).
- **Strict Invalidation**: Every document upload, reprocess, reindex, deletion, pipeline job completion/failure, compliance finding/rule mutation, workspace update, membership role change, or member removal increments `workspace_epoch` and purges `ws:{workspace_id}:` entries atomically.

### Cache Benchmark Results (`4_cache`)
- **Cold Mean Latency**: `1,761.79 ms` (includes cold BGE query-encoder init on query 1)
- **Warm Cached Mean Latency**: **`< 0.01 ms`** (`0.0 ms` rounded, `retrieval_results` hit rate `71.43%` across 15 hits / 6 misses)
- **Cross-Workspace Cache Leakage**: **`0` leaked results** verified against `eval-empty-isolation-ws`

---

## 4. Controlled Concurrency Load Test & Memory Footprint

Executed via `scripts/run_load_test.py` (`1`, `5`, `10` concurrent authenticated users against Docker FastAPI + PostgreSQL 16):

| Endpoint / Scenario | `c=1` RPS / Mean / P95 | `c=5` RPS / Mean / P95 | `c=10` RPS / Mean / P95 | Error Rate |
|---|---|---|---|---|
| `GET /api/v1/documents` | `28.14 rps` · `34.45 ms` · `96.99 ms` | `37.57 rps` · `127.21 ms` · `343.07 ms` | `80.77 rps` · `114.97 ms` · `156.51 ms` | **`0.0%`** |
| `GET /api/v1/workspaces/{id}/dashboard` | `67.33 rps` · `13.77 ms` · `36.13 ms` | `210.55 rps` · `21.29 ms` · `28.96 ms` | `190.25 rps` · `48.52 ms` · `69.68 ms` | **`0.0%`** |
| `POST /api/v1/rag/search` (`vector`) | `0.70 rps` · `1428.98 ms` *(cold model)* | `131.91 rps` · `34.67 ms` · `43.03 ms` | `77.93 rps` · `124.71 ms` · `261.70 ms` | **`0.0%`** |
| `POST /api/v1/rag/search` (`hybrid_rrf`) | `20.47 rps` · `47.53 ms` · `123.49 ms` | `150.98 rps` · `30.29 ms` · `39.94 ms` | `140.66 rps` · `65.39 ms` · `93.37 ms` | **`0.0%`** |
| `POST /api/v1/rag/search` (`hybrid_rerank`) | `0.28 rps` · `3592.37 ms` *(cold reranker)* | `127.22 rps` · `34.26 ms` · `49.95 ms` *(cached)* | — | **`0.0%`** |

### Container Memory Footprint (`docker stats --no-stream`)
- **Post-Load Active Stack**:
  - `cipher_backend`: **`1.154 GiB`** (`15.27%` of `7.558 GiB` Docker limit)
  - `cipher_postgres`: **`103.4 MiB`** (`1.34%`)
  - `cipher_frontend`: **`51.62 MiB`** (`0.67%`)
- **Total Multi-Container Footprint Under Load**: **~`1.31 GiB`** (~17% of the 7.56 GiB container allocation).
