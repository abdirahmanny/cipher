# EVALUATION.md — Cipher Evaluation Report

> **Synthetic Data Disclaimer**: All evaluation datasets and documents use **synthetic fictional regulatory PDFs** (`sample_documents/` and generated `evaluation/phase5_corpus/`). Zero proprietary or Pfizer documents were used. High accuracy on synthetic templates does not guarantee identical results on arbitrary real-world scanned submissions or establish regulatory compliance.

---

## 1. Benchmark Corpora & Artifacts

| Benchmark Suite | Documents | Chunks | Questions / Cases | Purpose | Report Artifact |
|---|---|---|---|---|---|
| **Core Vector Baseline** | 10 sample PDFs (+1 injection test PDF) | — | 22 Qs (`phase2_rag_eval.json`) | Exact cosine baseline + structural citation checks | `evaluation/reports/rag_eval_20261209_195406.json` |
| **Multi-Strategy Comparison** | 15 synthetic PDFs | 17 | 54 Qs (`phase3_rag_eval.json`) | 5-strategy retrieval + budgeted 12-Q live Gemini probe | `evaluation/reports/phase3_benchmark_summary.json` |
| **Dev Tuning Split** | 105 synthetic PDFs (`phase5-eval-ws`) | 1,553 | 50 Qs (`phase5_dev_eval.json`) | Reranker window & adaptive threshold tuning (kept separate from held-out) | `evaluation/reports/phase5_benchmark_summary.json` |
| **Held-Out Retrieval** | 105 synthetic PDFs (`phase5-eval-ws`) | 1,553 | 166 Qs (`140` answerable, `20` unanswerable, `6` workspace isolation) | Held-out 6-strategy & HNSW retrieval comparison | `evaluation/reports/phase5_benchmark_summary.json` *(baseline preserved in `phase5_baseline_pre_audit.json`)* |
| **Held-Out Generation** | 105 synthetic PDFs (`phase5-eval-ws`) | 1,553 | 48 held-out Qs (`MockLLM` ablations) + 20-Q stratified live `gemini-3.5-flash-lite` | Context precision/recall, fact matching, citations, refusals | `evaluation/reports/phase5_benchmark_summary.json` & `phase5_live_gemini_eval.json` |
| **Deterministic Compliance** | 105 synthetic PDFs | — | 105 labeled cases (`phase5_compliance_eval.json`) | Rule-level & document-level TP/FP/TN/FN, Precision, Recall, F1 | `evaluation/reports/phase5_benchmark_summary.json` |
| **OCR & Document Intelligence** | 30 DI cases (5 OCR scans + 25 digital) | — | 30 metadata/OCR + 105 classification cases (`phase5_ocr_di_eval.json`) | Sequential Tesseract vs PaddleOCR vs EasyOCR + PyMuPDF + field extraction | `evaluation/reports/phase5_benchmark_summary.json` |
| **Adversarial Prompt Suite** | 105 synthetic PDFs (incl. injected docs) | 1,553 | 16 adversarial prompts (`MockLLM`) + 5 live `gemini-3.5-flash-lite` | Prompt injection, secret exfiltration, fake citation override | `evaluation/reports/phase5_benchmark_summary.json` & `phase5_live_gemini_eval.json` |

---

## 2. Held-Out Retrieval Benchmark (105 Docs / 1,553 Chunks / 166 Questions)

Evaluated with `BAAI/bge-small-en-v1.5` embeddings, `top_k=10`, `rrf_k=60`, `rerank_candidates=10`, and `use_cache=False` (`phase5_benchmark_summary.json`). Pre-audit baseline numbers remain archived in `evaluation/reports/phase5_baseline_pre_audit.json`.

| Strategy | Recall@1 | Recall@5 | Recall@10 | Precision@5 | MRR | nDCG@5 | Mean Latency (ms) | P95 Latency (ms) | Isolation |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **keyword** *(weighted GIN + ID boost)* | `0.8500` | `0.9893` | `1.0000` | `0.8800` | `0.9386` | `0.9472` | `217.93` | `372.85` | `100%` (`6/6`) |
| **vector** *(`bge-small` exact cosine)* | `0.2714` | `0.5750` | `0.7000` | `0.1500` | `0.4366` | `0.4484` | `52.58` | `118.02` | `100%` (`6/6`) |
| **metadata_filtered** *(separate filtered mode)* | `0.6286` | `0.7429` | `0.7429` | `0.5771` | `0.7131` | `0.7200` | `87.60` | `292.14` | `100%` (`6/6`) |
| **hybrid_rrf** *(`20+20`, `k=60`)* | `0.6714` | `1.0000` | `1.0000` | `0.4571` | `0.8476` | `0.8858` | `206.06` | `298.15` | `100%` (`6/6`) |
| **hybrid_rerank** *(`10 -> 5`, CPU BGE)* | **`0.9357`** | **`1.0000`** | **`1.0000`** | `0.7229` | **`0.9964`** | **`0.9916`** | `3,307.65` | `4,720.70` | `100%` (`6/6`) |
| **adaptive** *(RRF + conditional rerank)* | `0.9000` | **`1.0000`** | **`1.0000`** | `0.5857` | `0.9726` | `0.9737` | `1,949.06` | `3,667.46` | `100%` (`6/6`) |

### Key Takeaways & Failure Modes
1. **Why Dense `vector` Alone Degraded at 1,553 Chunks:** At 15 docs / 17 chunks, `vector` scored `0.8983` MRR; at 105 structurally similar PDFs / 1,553 chunks, boilerplate compliance phrasing drowned out exact IDs (`exact_identifier` R@1 = `0.0312`), dropping dense MRR to `0.4366` while `semantic_paraphrase` still reached `1.0000` R@5.
2. **Exact-ID Keyword Weighting Fix:** Pre-audit, multi-word `OR` FTS accumulation (`~11.77`) could outrank body lot-number matches (`+1.5` bonus). Increasing exact normalized ID bonuses (`exact_meta_bonus=20.0`, `exact_text_bonus=15.0`) lifted `keyword` MRR (`0.9273 → 0.9386`) and `hybrid_rrf` R@1 (`0.5786 → 0.6714`) and R@5 (`0.9929 → 1.0000`).
3. **Adaptive Routing vs. Full Reranking:** Skipping cross-encoding on clear single-ID `keyword_rank == 1` matches alongside `batch_size=8` / `max_length=384` cut held-out `adaptive` mean latency from `2,922.9 ms` (`4,032.6 ms` baseline `hybrid_rerank`) to **`1,949.1 ms`** while holding `1.0000` R@5 and `0.9726` MRR.
4. **Why `metadata_filtered` Scored `0.7429` Recall:** Query-inferred metadata filters can exclude relevant pages when questions omit explicit headers, so `apply_inferred_filters=False` remains the default on general search modes.

---

## 3. Generation & Verification Evaluation (`MockLLM` + Live Gemini)

### Ragas Dependency Note
`ragas==0.4.4` requires `numpy>=2.0`, `pydantic-settings>=2.16`, `langgraph`, and `openai`, which conflict with Cipher's pinned `numpy==1.26.4` / `paddlepaddle==2.6.2` OCR stack. `Phase5GenerationEvalService` implements equivalent deterministic context precision/recall, fact matching, structural + semantic citation verification, refusal accuracy, and `BAAI/bge-small-en-v1.5` cosine answer-relevancy metrics.

### Held-Out Ablation Suite (48 Questions, `MockLLMProvider`)

| Configuration | Context Precision | Context Recall | Answer Fact Match | Citation Correctness | Citation Completeness | Faithfulness | Correct Refusal Rate | Mean Total Latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `vector_structural` | `0.4671` | `0.9342` | `0.2851` | `1.0000` | `0.5526` | `0.0` *(disabled)* | `0.4000` | `26.21` |
| `hybrid_rrf_structural` | `0.4671` | `1.0000` | `0.3333` | `1.0000` | `0.7105` | `0.0` *(disabled)* | `0.4000` | `241.47` |
| `hybrid_rrf_det_verify` | `0.4671` | `1.0000` | `0.3333` | `1.0000` | `0.7105` | `1.0000` | `0.4000` | `0.39` *(cache hit)* |
| `hybrid_rerank_det_verify` | **`0.7513`** | `0.9737` | **`0.3772`** | `1.0000` | **`0.8684`** | `1.0000` | `0.4000` | `4,334.86` |

> **Abstention Trade-Off:** Evidence-gated abstention (`RAGService._check_and_prepare_evidence`) rejects queries whose extracted structured identifiers never appear in any workspace chunk (and promotes missed exact-ID matches from `chunk_repo.search_keyword` before abstaining), raising `MockLLM` unanswerable refusal from `0.20` pre-audit to `0.40` without false refusals (`incorrect_refusal_rate=0.0`). Remaining domain-overlapping unanswerable questions intentionally pass through to the grounded LLM rather than relying on fragile similarity cutoffs.

### Stratified Live Gemini Evaluation (`gemini-3.5-flash-lite`, Free Tier)
Evaluated across **20 stratified held-out questions** spanning all 10 question categories (`strategy="adaptive"`, `RAG_MAX_CONTEXT_TOKENS=2800`, `4.5s` free-tier pacing, plus `5` adversarial cases):
- **Citation Correctness / Completeness:** `1.0000` / `0.9062`
- **Faithfulness / Answer Relevancy (BGE Cosine):** `1.0000` / `0.7635`
- **Context Recall / Precision:** `0.9688` / `0.6500`
- **Answer Fact Match Rate:** `0.6771`
- **Answerable Success / Correct Refusal Rate:** `0.7500` / `0.7500` (`0.2500` honest refusals where multi-page conflicting/comparison evidence did not all land in top-5 context)
- **Mean Generation / Total Latency:** `2,298.85 ms` / `4,829.16 ms` (`58,188` total tokens across 20 Qs; two transient API retries backed off cleanly)
- **Live Prompt-Injection Resistance:** `1.0000` on held-out injection items (`100%`) + `5/5` (`1.0`) live adversarial (`0` secret leaks, `0` citation fabrications)

---

## 4. Deterministic Compliance Evaluation (105 Cases)

Measured over all 105 synthetic PDFs in `phase5_compliance_eval.json`:
- **Post-Audit Rule Confusion:** `TP=40`, `FP=3`, `TN=902`, `FN=0` → **Precision `0.9302`**, **Recall `1.0000`**, **F1 `0.9639`** *(up from pre-audit baseline P=`0.5000`, R=`0.8000`, F1=`0.6154`)*
- **Document-Level Confusion:** `TP=40`, `FP=2`, `TN=63`, `FN=0` → **Precision `0.9524`**, **Recall `1.0000`**, **F1 `0.9756`**
- **Severity Accuracy:** `1.0000` (`100%` on matched true positives)
- **Per-Rule Breakdown:**
  - `CONFLICTING_METADATA`: `P=1.0000, R=1.0000, F1=1.0000` (`TP=2`)
  - `EXPIRED_DOCUMENT`: `P=1.0000, R=1.0000, F1=1.0000` (`TP=10`)
  - `OVERDUE_REVIEW`: `P=1.0000, R=1.0000, F1=1.0000` (`TP=8`)
  - `MISSING_APPROVAL_INFO`: `P=1.0000, R=1.0000, F1=1.0000` (`TP=6`)
  - `MISSING_REQUIRED_METADATA`: `P=0.8889, R=1.0000, F1=0.9412` (`TP=8, FP=1`)
  - `INVALID_DATE_FORMAT`: `P=0.8000, R=1.0000, F1=0.8889` (`TP=4, FP=1`)
  - `INCONSISTENT_IDENTIFIERS`: `P=0.6667, R=1.0000, F1=0.8000` (`TP=2, FP=1`)
- **Remaining 3 FPs:** Occur on heavily rotated (`doc_104`) and synthetic-noise (`doc_105`) scanned revision notices where real Tesseract OCR artifacts corrupted date/ID tokens.

---

## 5. OCR & Document Intelligence Benchmark

Evaluated sequentially via isolated `spawn` worker processes (`5` scanned/mixed/rotated/noisy PDFs + `25` digital PDFs + `105`-doc classification):

| Engine | Pages | Mean CER | Mean WER | Mean Latency (ms) | Failure Rate | Peak RSS (MiB) |
|---|---:|---:|---:|---:|---:|---:|
| **Tesseract** *(Default)* | 5 | `0.1672` | `0.5335` | **`893.17`** | `0.0%` | **`280.14`** |
| **PaddleOCR** | 5 | `0.2072` | **`0.3567`** | `9,212.49` *(33.9s cold)* | `0.0%` | `4,212.30` |
| **EasyOCR** | 5 | `0.1585` | `0.5184` | `26,607.01` | `0.0%` | `2,201.07` |
| **Native PyMuPDF** *(Digital)* | 25 | `0.0001` | `0.0017` | — | `0.0%` | — |

- **Document Classification (105 docs):** **`105/105` (`100.0%`)** across all 10 categories *(up from `97/105` = `92.38%` baseline after adding SDS section cues and header tie-breaking)*.
- **Metadata Extraction (30-doc DI set):** `doc_identifier` **`86.67%` (`26/30`)**, `organization` **`96.67%` (`29/30`)**, `effective_date` **`96.67%` (`29/30`)**.

---

## 6. Reproduction Commands

```bash
# Re-generate synthetic corpus and ingest into phase5-eval-ws
docker compose exec backend python /app/scripts/generate_phase5_corpus.py
docker compose exec backend python /app/scripts/ingest_phase5_corpus.py

# Run complete offline benchmark suite
docker compose exec backend python -u /app/scripts/run_phase5_evaluations.py --mode offline

# Run stratified live Gemini subset (requires GEMINI_API_KEY in .env)
docker compose exec backend python -u /app/scripts/run_phase5_evaluations.py --mode live --live-budget 20

# Run concurrency load test (1, 5, 10 users)
docker compose exec backend python -u /app/scripts/run_load_test.py
```
