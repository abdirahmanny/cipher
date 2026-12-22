# PERFORMANCE.md — Optimization, Indexing, Caching & Load Testing

> **Environment**: Windows 11 WSL2 Docker Desktop, Python 3.11 Linux containers, PostgreSQL 16 + `pgvector`, `8` logical CPU threads (`7.558 GiB` Docker memory limit, CPU-only inference).

---

## 1. pgvector Index Study: Exact Cosine vs. HNSW (`1,553` Chunks)

Migration `0005_phase5_hnsw_and_indexes` creates an HNSW cosine index (`m=16, ef_construction=64`, `vector_cosine_ops`) and a workspace + `doc_identifier` expression index.

| Vector Mode | Recall@1 | Recall@5 | MRR | Mean Latency (ms) | P95 Latency (ms) | Table / Index Size |
|---|---:|---:|---:|---:|---:|---|
| **Exact Cosine (`VECTOR_SEARCH_USE_HNSW=false`)** | `0.2714` | `0.5750` | `0.4366` | `23.14` | `32.09` | Table: `1,856 kB` |
| **HNSW (`ef_search=40`)** | `0.2714` | `0.5750` | `0.4366` | `22.44` | `29.02` | Index: `3,200 kB` |
| **HNSW (`ef_search=100`)** | `0.2714` | `0.5750` | `0.4366` | `21.51` | `28.43` | Index: `3,200 kB` |

- **`EXPLAIN (ANALYZE, BUFFERS)` Finding:** At `1,553` chunks under a workspace + `indexing_status = 'INDEXED'` join filter, PostgreSQL used `Bitmap Index Scan on ix_document_chunks_ws_doc_id_expr` (`Execution Time: 6.843 ms`, `Planning Time: 0.199 ms`, `Buffers: shared hit=4892 read=1`). `VECTOR_SEARCH_USE_HNSW=false` remains default at `<10K` chunks for exact cosine parity, with the HNSW index ready for larger corpora.

---

## 2. CPU Cross-Encoder & Adaptive Retrieval Tuning (`BAAI/bge-reranker-base`)

### Isolated Thread, Batch & Length Micro-Benchmark (10 Candidate Pairs)

| Config (`threads`, `batch_size`, `max_length`) | Mean Latency (ms) | Notes |
|---|---:|---|
| `threads=1, bs=4, len=512` *(Old container default)* | `6,104.33` | Single-core saturation |
| `threads=4, bs=4, len=512` | `1,942.66` | Multi-core OpenMP speedup (~3.14x) |
| `threads=8, bs=8, len=512` | `1,912.32` | Full worker parallelism |
| `threads=4, bs=4, len=384` | `2,048.30` | Short sequence cap |

Production config uses `CPU_TORCH_THREADS=4`, `RERANKER_BATCH_SIZE=8`, and `RERANKER_MAX_LENGTH=384`. In full held-out evaluation (`166` Qs), this lowered `hybrid_rerank` (`10 → 5`) mean latency from `4,032.60 ms` to **`3,307.65 ms`**.

### Dev Tuning (`phase5_dev_eval.json`, 50 Qs) & Held-Out `adaptive` Trade-Off

| Strategy / Window | Dev R@1 | Dev R@5 | Dev MRR | Dev Mean (ms) | Held-Out MRR | Held-Out Mean (ms) |
|---|---:|---:|---:|---:|---:|---:|
| `hybrid_rerank` (`window=5`) | `0.9500` | `1.0000` | `0.9750` | `1,840.80` | — | — |
| `hybrid_rerank` (`window=10`) | `0.9750` | `1.0000` | `0.9875` | `3,542.79` | `0.9964` | `3,307.65` |
| `hybrid_rerank` (`window=15`) | `1.0000` | `1.0000` | `1.0000` | `4,973.68` | — | — |
| **`adaptive`** *(conditional rerank)* | `0.9750` | `1.0000` | `0.9833` | `1,662.03` | **`0.9726`** | **`1,949.06`** |

`adaptive` skips the cross-encoder on high-confidence non-comparative single-ID queries where `keyword_rank == 1` has an exact normalized ID match and on clear top score margins, cutting held-out mean latency **41%** vs `hybrid_rerank` (`1,949.1 ms` vs `3,307.7 ms`) while preserving `1.0000` R@5.

---

## 3. Bounded In-Process Caching (`CipherCacheRegistry`)

Replaced external Redis with bounded thread-safe `OrderedDict` LRU + monotonic TTL caches (`app/core/cache.py`):
- **`query_embeddings`**: `max_entries=512`, `ttl=1800s`
- **`retrieval_results`**: `max_entries=256`, `ttl=120s`, prefixed with `ws:{workspace_id}:e{epoch}:`
- **`dashboard_summaries`**: `max_entries=128`, `ttl=30s`, prefixed with `ws:{workspace_id}:e{epoch}:summary:{role}`
- **Mutation Invalidation:** Uploads, deletes, reindexing, compliance reviews/rules, and membership changes atomically bump `workspace_epoch` and purge matching entries.
- **Measured Cache Benchmark (`4_cache`):** Cold mean `179.99 ms` → Warm mean `< 0.01 ms` (`0.0 ms` rounded, `retrieval_results` `71.43%` hit rate), **`0` cross-workspace leaks** against `eval-empty-isolation-ws`.

---

## 4. Concurrency Load Test & Container Memory (`scripts/run_load_test.py`)

Measured under `1`, `5`, and `10` concurrent authenticated users (`260` total HTTP requests, **`0.0%` error rate**):

| Endpoint | `c=1` RPS / Mean / P95 | `c=5` RPS / Mean / P95 | `c=10` RPS / Mean / P95 |
|---|---|---|---|
| `GET /api/v1/documents` | `28.14` · `34.45 ms` · `96.99 ms` | `37.57` · `127.21 ms` · `343.07 ms` | `80.77` · `114.97 ms` · `156.51 ms` |
| `GET /api/v1/workspaces/{id}/dashboard` | `67.33` · `13.77 ms` · `36.13 ms` | `210.55` · `21.29 ms` · `28.96 ms` | `190.25` · `48.52 ms` · `69.68 ms` |
| `POST /api/v1/rag/search` (`vector`) | `0.70` · `1428.98 ms` *(cold)* | `131.91` · `34.67 ms` · `43.03 ms` | `77.93` · `124.71 ms` · `261.70 ms` |
| `POST /api/v1/rag/search` (`hybrid_rrf`) | `20.47` · `47.53 ms` · `123.49 ms` | `150.98` · `30.29 ms` · `39.94 ms` | `140.66` · `65.39 ms` · `93.37 ms` |
| `POST /api/v1/rag/search` (`hybrid_rerank`) | `0.28` · `3592.37 ms` *(cold)* | `127.22` · `34.26 ms` · `49.95 ms` *(cached)* | — |

Active process RSS measured post-load (`phase5_load_test.json`): `cipher_backend` **`1,382.5 MiB`** (`1,461.0 MiB` peak RSS; `278–280 MiB` for Tesseract subprocess vs `4,212.3 MiB` PaddleOCR peak).
