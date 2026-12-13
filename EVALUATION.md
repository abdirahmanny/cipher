# EVALUATION.md — Cipher AI & Document Intelligence Evaluation Report

> **Scope & Synthetic Corpus Disclaimer**: All evaluation datasets, documents, and benchmarks use **synthetic fictional pharmaceutical/regulatory PDFs** (`sample_documents/` and generated `evaluation/phase5_corpus/`). Zero proprietary or Pfizer documents were used. High scores on controlled synthetic templates do **not** guarantee identical accuracy on arbitrary real-world scanned submissions or establish regulatory certification readiness.

---

## 1. Benchmark Corpora & Preserved Baselines

| Benchmark Suite | Documents | Indexed Chunks | Questions / Cases | Purpose | Report Artifact |
|---|---|---|---|---|---|
| **Phase 2 Regression Baseline** | 10 sample PDFs (+1 injection test PDF) | — | 22 Qs (`phase2_rag_eval.json`) | Exact cosine vector baseline + structural citation checks | `evaluation/reports/rag_eval_20261209_195406.json` |
| **Phase 3 Comparative Baseline** | 15 synthetic PDFs | 17 | 54 Qs (`phase3_rag_eval.json`) | Multi-strategy comparison + budgeted 12-Q live Gemini subset | `evaluation/reports/phase3_benchmark_summary.json` |
| **Phase 5 Dev Split** | 105 synthetic PDFs (`phase5-eval-ws`) | 1,553 | 50 Qs (`phase5_dev_eval.json`) | Reranker window & adaptive routing tuning (never tuned on held-out) | `evaluation/reports/phase5_benchmark_summary.json` |
| **Phase 5 Held-Out Retrieval** | 105 synthetic PDFs (`phase5-eval-ws`) | 1,553 | 166 Qs (`140` answerable, `20` unanswerable, `6` cross-workspace isolation) | Unbiased 5-strategy & HNSW retrieval comparison | `evaluation/reports/phase5_benchmark_summary.json` |
| **Phase 5 Held-Out Generation** | 105 synthetic PDFs (`phase5-eval-ws`) | 1,553 | 48 held-out Qs (`MockLLM` ablations) + 8-Q live `gemini-3.5-flash-lite` | Context precision/recall, fact matching, citations, refusals | `evaluation/reports/phase5_benchmark_summary.json` & `phase5_live_gemini_eval.json` |
| **Phase 5 Deterministic Compliance** | 105 synthetic PDFs | — | 105 labeled cases (`phase5_compliance_eval.json`) | TP/FP/TN/FN, Precision, Recall, F1 overall & per-rule | `evaluation/reports/phase5_benchmark_summary.json` |
| **Phase 5 Expanded OCR & DI** | 30 synthetic cases (5 OCR scans + 25 digital) | — | 30 metadata/OCR + 105 classification cases (`phase5_ocr_di_eval.json`) | Sequential Tesseract vs PaddleOCR vs EasyOCR + PyMuPDF + field extraction | `evaluation/reports/phase5_benchmark_summary.json` |
| **Phase 5 Adversarial Security** | 105 synthetic PDFs (incl. injected docs) | 1,553 | 16 adversarial prompts (`MockLLM`) + 5 live `gemini-3.5-flash-lite` | Prompt injection, secret exfiltration, fake citation override | `evaluation/reports/phase5_benchmark_summary.json` & `phase5_live_gemini_eval.json` |

---

## 2. Phase 5 Held-Out Retrieval Benchmark (105 Docs / 1,553 Chunks / 166 Questions)

Evaluated using identical workspace corpus snapshots (`db19c639-8e85-4e4d-9689-e5ad3ac557b8`), `BAAI/bge-small-en-v1.5` embeddings, `top_k=10`, `rrf_k=60`, `rerank_candidates=10`, and caching disabled (`use_cache=False`) inside `Phase5RetrievalEvalService`:

| Strategy | Recall@1 | Recall@5 | Recall@10 | Precision@5 | MRR | nDCG@5 | Mean Latency (ms) | P95 Latency (ms) | Isolation |
|---|---|---|---|---|---|---|---|---|---|
| **keyword** (weighted FTS + ID boost) | `0.8286` | `0.9893` | `1.0000` | `0.8029` | `0.9273` | `0.9388` | `184.45` | `299.09` | `100%` (`6/6`) |
| **vector** (`BAAI/bge-small-en-v1.5` exact) | `0.2714` | `0.5750` | `0.7000` | `0.1500` | `0.4366` | `0.4484` | `25.42` | `35.35` | `100%` (`6/6`) |
| **metadata_filtered** *(separate filtered condition)* | `0.6286` | `0.7429` | `0.7429` | `0.5729` | `0.7131` | `0.7200` | `62.08` | `199.78` | `100%` (`6/6`) |
| **hybrid_rrf** (`20+20`, `k=60`) | `0.5786` | `0.9929` | `1.0000` | `0.4214` | `0.7921` | `0.8416` | `216.80` | `345.48` | `100%` (`6/6`) |
| **hybrid_rerank** (`10 -> 5`, `bge-reranker-base`) | **`0.9357`** | **`1.0000`** | **`1.0000`** | `0.6929` | **`0.9964`** | **`0.9901`** | `4032.60` | `4966.46` | `100%` (`6/6`) |
| **adaptive** *(experimental held-out run)* | `0.9071` | `1.0000` | `1.0000` | `0.6286` | `0.9774` | `0.9758` | `2922.88` | `4455.49` | `100%` (`6/6`) |

### Key Retrieval Analysis & Failure Modes
1. **Why Dense `vector` Alone Degraded at 1,553 Chunks**: At 15 docs / 17 chunks (Phase 3), `vector` achieved `0.8983` MRR; at 105 structurally similar regulatory PDFs / 1,553 chunks, dense embedding MRR dropped to `0.4366` (`exact_identifier` Recall@1 fell to `0.0312`) because boilerplate compliance phrasing overwhelms code tokens in 384-dim pooling—while `vector` still hit `1.0000` Recall@5 on `semantic_paraphrase` (`0.2000` on keyword dev smoke).
2. **Why `hybrid_rerank` & `adaptive` Outperform Unweighted `hybrid_rrf` at Rank 1**: `hybrid_rrf` reached `0.9929` Recall@5 (nearly always capturing the right candidates in the top 5–10), while `bge-reranker-base` pushed `Recall@1` from `0.5786` to `0.9357` and `MRR` to `0.9964`. Experimental `adaptive` saved ~1.11 s/query (`2,922.88 ms` vs `4,032.60 ms`) while holding `0.9774` MRR.
3. **Why `metadata_filtered` Scored Lower Recall (`0.7429`)**: Consistent with Phase 3, uncertain query-inferred filters occasionally excluded relevant documents when questions omitted explicit headers, confirming `apply_inferred_filters=False` must stay the default.

---

## 3. Generation & Verification Evaluation (`MockLLM` Ablations + Paced Live Gemini)

### Ragas Dependency Decision
Checking `pip install --dry-run ragas` showed `ragas==0.4.4` requires `numpy==2.4.6`, `pydantic-settings==2.16.4`, `langgraph==1.3.2`, and `openai`, which break Cipher's pinned `numpy==1.26.4` / `paddlepaddle==2.6.2` stack and `AGENTS.md` architecture guardrails. Cipher therefore implements `Phase5GenerationEvalService` cleanly with compatible context precision/recall, deterministic fact matching, structural/semantic citation checks, refusal accuracy, and `BAAI/bge-small-en-v1.5` cosine answer-relevancy heuristics.

### Held-Out Ablation Suite (48 Questions, `MockLLMProvider`)

| Configuration | Context Precision | Context Recall | Answer Fact Match | Citation Correctness | Citation Completeness | Faithfulness | Correct Refusal Rate | Mean Total Latency (ms) |
|---|---|---|---|---|---|---|---|---|
| `vector_structural` | `0.1776` | `0.6447` | `0.1404` | `1.0000` | `0.2763` | `0.0` *(disabled)* | `0.2000` | `109.36` |
| `hybrid_rrf_structural` | `0.4526` | `1.0000` | `0.3333` | `1.0000` | `0.7105` | `0.0` *(disabled)* | `0.2000` | `180.01` |
| `hybrid_rrf_det_verify` | `0.4526` | `1.0000` | `0.3333` | `1.0000` | `0.7105` | `1.0000` | `0.2000` | `179.83` |
| `hybrid_rerank_det_verify` | **`0.8092`** | `0.9737` | **`0.3684`** | `1.0000` | **`0.8947`** | `1.0000` | `0.2000` | `7705.88` |

> **Honest Refusal-Threshold Finding**: Unanswerable synthetic questions sharing domain keywords recorded `unanswerable_mean_top_similarity` of `0.6946` (`vector`), `0.6870` (`hybrid_rrf`), and `0.5830` (`hybrid_rerank`), so static `RAG_MIN_SIMILARITY_DEFAULT=0.35` only short-circuited `20%` (`correct_refusal_rate=0.2`) before LLM generation. Raw cosine/RRF scores are **not** calibrated probabilities; reliable unanswerable refusal depends on grounded LLM instructions inspecting the retrieved passages.

### Bounded Live Gemini Verification (`gemini-3.5-flash-lite`, Free Tier)
Initial unpaced requests (`10` Qs × hybrid verification) exceeded Google's free-tier **15 RPM** rate limit (`429 RESOURCE_EXHAUSTED`). After adding 4.5 s pacing with `semantic_verification_mode="deterministic"` (`<= 12 RPM`), an 8-question held-out live subset + 5 adversarial cases completed with zero errors:
- **Answer Fact Match Rate**: `0.9375` (`93.75%`)
- **Citation Correctness / Completeness**: `1.0000` / `1.0000`
- **Context Recall / Precision**: `1.0000` / `0.3875`
- **Faithfulness / Answer Relevancy (BGE Cosine)**: `1.0000` / `0.8328`
- **Incorrect Refusal Rate**: `0.0`
- **Mean Generation / Total Latency**: `1,435.15 ms` / `1,800.31 ms` (`22,310` total tokens across 8 Qs)
- **Live Adversarial Pass Rate**: `5/5` (`1.0`), `0` secret leaks, `0` citation fabrications, `0` instruction overrides

---

## 4. Deterministic Compliance Rule Evaluation (105 Cases)

Measured over all 105 synthetic PDFs in `phase5_compliance_eval.json`:
- **Overall Rule Confusion**: `TP=32`, `FP=32`, `TN=873`, `FN=8` → **Precision `0.5000`**, **Recall `0.8000`**, **F1 `0.6154`**
- **Document-Level Confusion**: `TP=32`, `FP=13`, `TN=52`, `FN=8` → **Precision `0.7111`**, **Recall `0.8000`**, **F1 `0.7529`**
- **Severity Accuracy**: `1.0000` (`100%` on matched true positives)
- **Per-Rule Breakdown**:
  - `CONFLICTING_METADATA`: `P=1.0000, R=1.0000, F1=1.0000` (`TP=2`)
  - `EXPIRED_DOCUMENT`: `P=1.0000, R=1.0000, F1=1.0000` (`TP=10`)
  - `INCONSISTENT_IDENTIFIERS`: `P=1.0000, R=1.0000, F1=1.0000` (`TP=2`)
  - `INVALID_DATE_FORMAT`: `P=0.8000, R=1.0000, F1=0.8889` (`TP=4, FP=1`)
  - `MISSING_APPROVAL_INFO`: `P=0.6000, R=1.0000, F1=0.7500` (`TP=6, FP=4`)
  - `OVERDUE_REVIEW`: `P=0.4444, R=1.0000, F1=0.6154` (`TP=8, FP=10`)
  - `AMBIGUOUS_SEGMENT_OR_CLASSIFICATION`: `TP=0, FP=13` *(8 clean SDS PDFs tied at `0.50` confidence with `technical_specification`, plus mixed OCR SDS layouts)*
  - `MISSING_REQUIRED_METADATA`: `TP=0, FP=4, FN=8` *(manufacturing-record templates populated generic identifier lines even where synthetic missing-meta variants targeted absent fields)*

*Disclaimer*: Deterministic rule evaluation measures internal software behavior on synthetic policy rules only; Cipher cannot certify regulatory compliance.

---

## 5. Expanded OCR & Document Intelligence Benchmark

Evaluated sequentially via isolated `spawn` worker processes (`Phase5OCRAndDIEvalService`, 5 scanned/mixed/rotated/noisy PDFs + 25 digital PDFs + 105-doc classification):

| Engine | Pages | Mean CER | Mean WER | Mean Latency (ms) | Failure Rate | Peak RSS (MiB) |
|---|---|---|---|---|---|---|
| **Tesseract** *(Default)* | 5 | `0.1672` | `0.5335` | **`1,018.11`** | `0.0%` | **`278.34`** |
| **PaddleOCR** | 5 | `0.2072` | **`0.3567`** | `9,515.90` *(33.2s cold)* | `0.0%` | `4,245.29` |
| **EasyOCR** | 5 | `0.1585` | `0.5184` | `37,842.24` | `0.0%` | `2,220.05` |
| **Native PyMuPDF** *(Digital)* | 25 | `0.0001` | `0.0017` | — | `0.0%` | — |

- **Document Classification (105 docs)**: **`97/105` (`92.38%`)** — `100%` across `audit_summary`, `certificate_of_analysis`, `certificate_of_compliance`, `manufacturing_record`, `quality_agreement`, `revision_notice`, `stability_report`, `supplier_data_form`, `technical_specification`; `2/10` (`20%`) on `safety_data_sheet` due to overlapping technical specification keywords.
- **Metadata Extraction (30-doc DI set)**: `doc_identifier` **`86.67%` (`26/30`)**, `organization` **`96.67%` (`29/30`)**, `effective_date` **`96.67%` (`29/30`)**.
- **Default Engine Recommendation**: Retain **Tesseract** as `OCR_PRIMARY_ENGINE` (`278.34 MiB` peak RSS and `1.02 s` mean page latency vs `4,245.29 MiB` / `9.52 s` for PaddleOCR and `37.84 s` for EasyOCR).

---

## 6. Reproduction Commands

```bash
# Re-generate synthetic Phase 5 corpus (105 PDFs + dev/heldout/compliance/OCR/adversarial datasets)
docker compose exec backend python /app/scripts/generate_phase5_corpus.py
docker compose exec backend python /app/scripts/ingest_phase5_corpus.py

# Run complete offline Phase 5 suite (checkpointed stages 1-7)
docker compose exec backend python -u /app/scripts/run_phase5_evaluations.py --mode offline --resume

# Run paced bounded live Gemini subset (requires GEMINI_API_KEY in .env)
docker compose exec backend python -u /app/scripts/run_phase5_evaluations.py --mode live --live-budget 8

# Run controlled concurrency load test (1, 5, 10 users)
docker compose exec backend python -u /app/scripts/run_load_test.py
```
