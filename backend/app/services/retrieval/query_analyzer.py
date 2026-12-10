import re
from dataclasses import dataclass, field
from typing import Any

from app.schemas.rag import MetadataFiltersInput

_STRUCTURED_ID_PATTERN = re.compile(
    r"\b(?:[A-Z]{2,8}(?:-[A-Z0-9]{1,10}){1,4})\b"
)
_REVISION_PATTERN = re.compile(
    r"\b(?:rev(?:ision)?\.?\s*[:#-]?\s*([A-Za-z0-9.\-]+))\b", re.IGNORECASE
)
_COMPARISON_PATTERN = re.compile(
    r"\b(?:compare|comparison|difference|differ|between|both|versus|vs\.?|across|all documents|conflicting)\b",
    re.IGNORECASE,
)

_DOC_TYPE_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "certificate_of_analysis",
        re.compile(r"\b(?:certificate\s+of\s+analysis|coa(?!-))\b", re.IGNORECASE),
    ),
    (
        "supplier_data_form",
        re.compile(r"\b(?:supplier\s+data\s+form|supplier\s+qualification\s+form)\b", re.IGNORECASE),
    ),
    (
        "vendor_certificate",
        re.compile(r"\b(?:vendor\s+(?:qualification\s+)?certificate|gmp\s+certificate)\b", re.IGNORECASE),
    ),
    (
        "compliance_form",
        re.compile(
            r"\b(?:regulatory\s+compliance\s+form|compliance\s+form|declaration\s+of\s+conformity)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "manufacturing_record",
        re.compile(r"\b(?:batch\s+manufacturing\s+record|manufacturing\s+record)\b", re.IGNORECASE),
    ),
)

_NOISE_HYPHENATED = {
    "NON-CONFORMANCE",
    "OUT-OF-SPECIFICATION",
    "FULL-TEXT",
    "CROSS-ENCODER",
    "CROSS-WORKSPACE",
    "IN-PROCESS",
    "ZERO-COST",
    "FREE-TIER",
}


@dataclass
class QueryAnalysis:
    """Deterministic analysis separating explicit user filters from safe inferred hints."""

    identifiers: list[str] = field(default_factory=list)
    revisions: list[str] = field(default_factory=list)
    explicit_filters: dict[str, Any] = field(default_factory=dict)
    inferred_filters: dict[str, Any] = field(default_factory=dict)
    effective_filters: MetadataFiltersInput = field(default_factory=MetadataFiltersInput)
    is_comparative_query: bool = False


def analyze_query(
    query: str,
    explicit: MetadataFiltersInput | None = None,
    *,
    apply_inferred: bool = False,
) -> QueryAnalysis:
    explicit_obj = explicit or MetadataFiltersInput()
    explicit_dict = explicit_obj.model_dump(exclude_none=True, mode="json")

    raw_ids = _STRUCTURED_ID_PATTERN.findall(query.upper())
    identifiers: list[str] = []
    for cand in raw_ids:
        if cand in _NOISE_HYPHENATED:
            continue
        # Require either at least one digit OR at least 3 segments (e.g. COA-NVB-IND)
        if any(ch.isdigit() for ch in cand) or cand.count("-") >= 2:
            if cand not in identifiers:
                identifiers.append(cand)

    revisions = [m.strip() for m in _REVISION_PATTERN.findall(query) if m.strip()]
    is_comparative = bool(_COMPARISON_PATTERN.search(query)) or len(identifiers) > 1

    inferred_dict: dict[str, Any] = {}
    matched_doc_types = [dt for dt, pat in _DOC_TYPE_PATTERNS if pat.search(query)]

    if not is_comparative:
        if len(identifiers) == 1 and "doc_identifier" not in explicit_dict:
            inferred_dict["doc_identifier"] = identifiers[0]
        if len(matched_doc_types) == 1 and "doc_type" not in explicit_dict:
            inferred_dict["doc_type"] = matched_doc_types[0]
        if (
            len(revisions) == 1
            and "revision_number" not in explicit_dict
            and len(identifiers) >= 1
        ):
            inferred_dict["revision_number"] = revisions[0]

    effective_data = dict(explicit_dict)
    if apply_inferred:
        for k, v in inferred_dict.items():
            effective_data.setdefault(k, v)

    effective_filters = MetadataFiltersInput(**effective_data)
    return QueryAnalysis(
        identifiers=identifiers,
        revisions=revisions,
        explicit_filters=explicit_dict,
        inferred_filters=inferred_dict,
        effective_filters=effective_filters,
        is_comparative_query=is_comparative,
    )
