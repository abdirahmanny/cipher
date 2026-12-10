from dataclasses import dataclass, field
from typing import Any


@dataclass
class RankedCandidateInput:
    """Single candidate from one retrieval channel (1-based rank)."""

    chunk_id: str
    rank: int
    score: float
    payload: Any
    matching_evidence: list[str] = field(default_factory=list)


@dataclass
class FusedCandidate:
    """Candidate fused via Reciprocal Rank Fusion preserving per-channel provenance."""

    chunk_id: str
    rrf_score: float
    rrf_rank: int
    payload: Any
    vector_rank: int | None = None
    keyword_rank: int | None = None
    vector_score: float | None = None
    keyword_score: float | None = None
    retrieval_sources: list[str] = field(default_factory=list)
    matching_evidence: list[str] = field(default_factory=list)


def reciprocal_rank_fusion(
    *,
    vector_candidates: list[RankedCandidateInput],
    keyword_candidates: list[RankedCandidateInput],
    k: int = 60,
    vector_weight: float = 1.0,
    keyword_weight: float = 1.0,
) -> list[FusedCandidate]:
    """
    Combine heterogeneous vector and keyword rankings using Reciprocal Rank Fusion:
        RRF(d) = sum_{s in sources} weight_s / (k + rank_s(d))

    RRF scores are uncalibrated rank-based aggregation values (not probabilities).
    Ranks are strictly 1-based and ties break deterministically by best individual
    rank, vector score, keyword score, and canonical chunk_id string.
    """
    if k < 1:
        raise ValueError("RRF constant k must be >= 1.")

    merged: dict[str, dict[str, Any]] = {}

    for item in vector_candidates:
        entry = merged.setdefault(
            item.chunk_id,
            {
                "payload": item.payload,
                "rrf_score": 0.0,
                "vector_rank": None,
                "keyword_rank": None,
                "vector_score": None,
                "keyword_score": None,
                "sources": [],
                "evidence": [],
            },
        )
        if entry["vector_rank"] is None:
            entry["vector_rank"] = int(item.rank)
            entry["vector_score"] = float(item.score)
            entry["rrf_score"] += vector_weight / (k + int(item.rank))
            if "vector" not in entry["sources"]:
                entry["sources"].append("vector")

    for item in keyword_candidates:
        entry = merged.setdefault(
            item.chunk_id,
            {
                "payload": item.payload,
                "rrf_score": 0.0,
                "vector_rank": None,
                "keyword_rank": None,
                "vector_score": None,
                "keyword_score": None,
                "sources": [],
                "evidence": [],
            },
        )
        if entry["keyword_rank"] is None:
            entry["keyword_rank"] = int(item.rank)
            entry["keyword_score"] = float(item.score)
            entry["rrf_score"] += keyword_weight / (k + int(item.rank))
            if "keyword" not in entry["sources"]:
                entry["sources"].append("keyword")
        for ev in item.matching_evidence:
            if ev not in entry["evidence"]:
                entry["evidence"].append(ev)

    fused_list = [
        FusedCandidate(
            chunk_id=cid,
            rrf_score=round(data["rrf_score"], 8),
            rrf_rank=0,
            payload=data["payload"],
            vector_rank=data["vector_rank"],
            keyword_rank=data["keyword_rank"],
            vector_score=data["vector_score"],
            keyword_score=data["keyword_score"],
            retrieval_sources=data["sources"],
            matching_evidence=data["evidence"],
        )
        for cid, data in merged.items()
    ]

    fused_list.sort(
        key=lambda c: (
            -c.rrf_score,
            min(
                c.vector_rank if c.vector_rank is not None else 10**9,
                c.keyword_rank if c.keyword_rank is not None else 10**9,
            ),
            -(c.vector_score if c.vector_score is not None else -1.0),
            -(c.keyword_score if c.keyword_score is not None else -1.0),
            c.chunk_id,
        )
    )

    for idx, cand in enumerate(fused_list, start=1):
        cand.rrf_rank = idx
    return fused_list
