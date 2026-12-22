import re
from dataclasses import dataclass, field
from typing import Any


@dataclass
class ClassificationResult:
    doc_type: str
    confidence: float
    rationale: str
    evidence: list[dict[str, Any]] = field(default_factory=list)
    needs_review: bool = False


@dataclass(frozen=True)
class CategoryRuleSet:
    doc_type: str
    header_patterns: tuple[re.Pattern[str], ...]
    body_patterns: tuple[re.Pattern[str], ...]


CATEGORY_RULES: tuple[CategoryRuleSet, ...] = (
    CategoryRuleSet(
        doc_type="certificate_of_analysis",
        header_patterns=(
            re.compile(r"\bcertificate\s+of\s+analysis\b", re.IGNORECASE),
            re.compile(r"\bcoa\s*(?:no\.?|id|#)?\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:lot|batch)\s*(?:no\.?|number|id)\b", re.IGNORECASE),
            re.compile(r"\b(?:assay|purity|acceptance\s+criteria|specification)\b", re.IGNORECASE),
            re.compile(r"\b(?:analytical\s+results?|release\s+testing|test\s+method)\b", re.IGNORECASE),
            re.compile(r"\b(?:meets\s+specification|conforms\s+to\s+usp)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="supplier_data_form",
        header_patterns=(
            re.compile(r"\bsupplier\s+data\s+form\b", re.IGNORECASE),
            re.compile(r"\bsupplier\s+qualification\s+(?:form|document|dossier)\b", re.IGNORECASE),
            re.compile(r"\bvendor\s+information\s+form\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:supplier\s+name|vendor\s+name|facility\s+address)\b", re.IGNORECASE),
            re.compile(r"\b(?:quality\s+contact|primary\s+contact|duns\s*(?:number|#)?)\b", re.IGNORECASE),
            re.compile(r"\b(?:material\s+supplied|scope\s+of\s+supply|questionnaire)\b", re.IGNORECASE),
            re.compile(r"\b(?:quality\s+management\s+system)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="vendor_certificate",
        header_patterns=(
            re.compile(r"\bvendor\s+(?:qualification\s+)?certificate\b", re.IGNORECASE),
            re.compile(r"\bgmp\s+certificate\b", re.IGNORECASE),
            re.compile(r"\biso\s*(?:9001|13485|15378)\s+certificate\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:hereby\s+certifies|is\s+certified|certificate\s+number)\b", re.IGNORECASE),
            re.compile(r"\b(?:good\s+manufacturing\s+practice|cgmp|iso\s*9001|iso\s*13485)\b", re.IGNORECASE),
            re.compile(r"\b(?:audit\s+date|certification\s+body|accreditation)\b", re.IGNORECASE),
            re.compile(r"\b(?:valid\s+until|expiration\s+date)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="compliance_form",
        header_patterns=(
            re.compile(r"\b(?:regulatory\s+)?compliance\s+(?:form|declaration|statement)\b", re.IGNORECASE),
            re.compile(r"\bdeclaration\s+of\s+conformity\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:rohs|reach|svhc|conflict\s+minerals|bse\s*/\s*tse)\b", re.IGNORECASE),
            re.compile(r"\b(?:regulatory\s+compliance|statement\s+of\s+compliance)\b", re.IGNORECASE),
            re.compile(r"\b(?:directive|regulation\s*\(ec\)|ich\s+q\d+)\b", re.IGNORECASE),
            re.compile(r"\b(?:authorized\s+representative|attestation)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="manufacturing_record",
        header_patterns=(
            re.compile(r"\b(?:batch\s+)?manufacturing\s+record\b", re.IGNORECASE),
            re.compile(r"\bmaster\s+batch\s+record\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:theoretical\s+yield|actual\s+yield|reconciliation)\b", re.IGNORECASE),
            re.compile(r"\b(?:in-process\s+control|line\s+clearance|equipment\s+id)\b", re.IGNORECASE),
            re.compile(r"\b(?:dispensing|granulation|compression|coating|blending)\b", re.IGNORECASE),
            re.compile(r"\b(?:operator\s+sign|verified\s+by|step\s+\d+)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="certificate_of_compliance",
        header_patterns=(
            re.compile(r"\bcertificate\s+of\s+compliance\b", re.IGNORECASE),
            re.compile(r"\bcoc\s*(?:no\.?|id|#)\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:conforms\s+to|regulatory\s+requirements|comply\s+with)\b", re.IGNORECASE),
            re.compile(r"\b(?:eu\s+gmp|21\s+cfr|iso\s+15378|part\s+211)\b", re.IGNORECASE),
            re.compile(r"\b(?:quality\s+assurance\s+release|lot\s+compliance)\b", re.IGNORECASE),
            re.compile(r"\b(?:traceability|valid\s+until)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="technical_specification",
        header_patterns=(
            re.compile(r"\b(?:technical|material|product)\s+specification\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:tolerance|tensile|particle\s+size|test\s+parameter)\b", re.IGNORECASE),
            re.compile(r"\b(?:storage\s+condition|packaging\s+configuration|shelf\s+life)\b", re.IGNORECASE),
            re.compile(r"\b(?:critical\s+quality\s+attribute|cqa|limit)\b", re.IGNORECASE),
            re.compile(r"\b(?:analytical\s+method|reference\s+standard)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="safety_data_sheet",
        header_patterns=(
            re.compile(r"\bsafety\s+data\s+sheet\b", re.IGNORECASE),
            re.compile(r"\bsds\s*(?:no\.?|id|#)\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:hazard\s+identification|ghs\s+classification|signal\s+word)\b", re.IGNORECASE),
            re.compile(r"\b(?:first[\s\-]aid\s+measures|fire[\s\-]fighting|exposure\s+control)\b", re.IGNORECASE),
            re.compile(r"\b(?:flash\s+point|personal\s+protective\s+equipment|ppe)\b", re.IGNORECASE),
            re.compile(r"\b(?:handling\s+and\s+storage|toxicological)\b", re.IGNORECASE),
            re.compile(r"\b(?:section\s+1\b|sds-[a-z0-9-]+|composition|emergency)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="quality_agreement",
        header_patterns=(
            re.compile(r"\bquality\s+(?:technical\s+)?agreement\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:change\s+control|notification\s+window|subcontract)\b", re.IGNORECASE),
            re.compile(r"\b(?:responsibility\s+matrix|deviation\s+reporting|capa)\b", re.IGNORECASE),
            re.compile(r"\b(?:right\s+to\s+audit|retain\s+samples)\b", re.IGNORECASE),
            re.compile(r"\b(?:mutual\s+obligations|contract\s+manufacturer)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="audit_summary",
        header_patterns=(
            re.compile(r"\b(?:quality\s+)?audit\s+(?:summary|report)\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:audit\s+scope|lead\s+auditor|audit\s+observation)\b", re.IGNORECASE),
            re.compile(r"\b(?:critical\s+finding|major\s+finding|minor\s+finding)\b", re.IGNORECASE),
            re.compile(r"\b(?:corrective\s+and\s+preventive\s+action|capa\s+due)\b", re.IGNORECASE),
            re.compile(r"\b(?:follow[\s\-]up\s+verification|closure\s+status)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="stability_report",
        header_patterns=(
            re.compile(r"\bstability\s+(?:study\s+)?report\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:ich\s+q1a|accelerated\s+condition|long[\s\-]term\s+storage)\b", re.IGNORECASE),
            re.compile(r"\b(?:time[\s\-]point|30\s*c|40\s*c|25\s*c|60%\s*rh|75%\s*rh)\b", re.IGNORECASE),
            re.compile(r"\b(?:impurity\s+profile|potency|out[\s\-]of[\s\-]trend|shelf[\s\-]life)\b", re.IGNORECASE),
            re.compile(r"\b(?:stability\s+chamber|pull\s+schedule)\b", re.IGNORECASE),
        ),
    ),
    CategoryRuleSet(
        doc_type="revision_notice",
        header_patterns=(
            re.compile(r"\b(?:document\s+)?revision\s+notice\b", re.IGNORECASE),
            re.compile(r"\bchange\s+control\s+notice\b", re.IGNORECASE),
        ),
        body_patterns=(
            re.compile(r"\b(?:supersedes|previous\s+revision|summary\s+of\s+changes)\b", re.IGNORECASE),
            re.compile(r"\b(?:impact\s+assessment|effective\s+transition)\b", re.IGNORECASE),
            re.compile(r"\b(?:change\s+rationale|obsolete\s+version)\b", re.IGNORECASE),
            re.compile(r"\b(?:controlled\s+distribution|training\s+impact)\b", re.IGNORECASE),
            re.compile(r"\b(?:rev-[a-z0-9-]+|revision\s*[:.]?\s*\d+)\b", re.IGNORECASE),
        ),
    ),
)


class ClassificationService:
    """Deterministic rule-based document classifier with ambiguity review flagging."""

    def __init__(
        self,
        *,
        min_confidence: float = 0.55,
        min_margin: float = 0.15,
    ) -> None:
        self.min_confidence = min_confidence
        self.min_margin = min_margin

    def classify_segment(self, pages: list[tuple[int, str]]) -> ClassificationResult:
        if not pages:
            return ClassificationResult(
                doc_type="unknown",
                confidence=0.0,
                rationale="Segment has no extracted pages.",
                needs_review=True,
            )

        first_page_num, first_text = pages[0]
        first_lines = [ln.strip() for ln in first_text.splitlines() if ln.strip()]
        header_zone = "\n".join(first_lines[:10])

        scores: dict[str, float] = {}
        evidences: dict[str, list[dict[str, Any]]] = {}

        for ruleset in CATEGORY_RULES:
            cat_score = 0.0
            cat_evidence: list[dict[str, Any]] = []
            has_header_match = False

            for pat in ruleset.header_patterns:
                m = pat.search(header_zone)
                if m:
                    cat_score += 0.55
                    has_header_match = True
                    cat_evidence.append(
                        {
                            "zone": "header",
                            "page": first_page_num,
                            "phrase": m.group(0),
                            "weight": 0.55,
                        }
                    )
                    break

            body_hits = 0
            for pat in ruleset.body_patterns:
                for p_num, p_text in pages:
                    m = pat.search(p_text)
                    if m:
                        body_hits += 1
                        cat_evidence.append(
                            {
                                "zone": "body",
                                "page": p_num,
                                "phrase": m.group(0),
                                "weight": 0.15,
                            }
                        )
                        break

            cat_score += min(0.45, body_hits * 0.15)
            scores[ruleset.doc_type] = min(1.0, round(cat_score, 4))
            evidences[ruleset.doc_type] = cat_evidence
            if has_header_match:
                cat_evidence[0]["header_matched"] = True

        ranked = sorted(
            scores.items(),
            key=lambda kv: (kv[1], any(ev.get("header_matched") for ev in evidences[kv[0]])),
            reverse=True,
        )
        top_type, top_score = ranked[0]
        second_type, second_score = ranked[1] if len(ranked) > 1 else ("unknown", 0.0)

        if top_score < 0.25:
            return ClassificationResult(
                doc_type="unknown",
                confidence=top_score,
                rationale=(
                    f"No category reached minimum evidence threshold (highest={top_type}:{top_score:.2f}). "
                    "Flagged for human review."
                ),
                evidence=evidences.get(top_type, []),
                needs_review=True,
            )

        margin = round(top_score - second_score, 4)
        top_has_header = any(ev.get("header_matched") for ev in evidences[top_type])
        second_has_header = any(ev.get("header_matched") for ev in evidences.get(second_type, []))
        # Explicit formal category header wins cleanly unless runner-up also asserts a distinct header
        ambiguous_margin = (second_score > 0.0 and margin < self.min_margin) and not (
            top_has_header and not second_has_header
        )
        needs_review = (top_score < self.min_confidence) or ambiguous_margin

        matched_phrases = ", ".join(ev["phrase"] for ev in evidences[top_type][:5])
        rationale = (
            f"Classified as '{top_type}' (score={top_score:.2f}, runner-up={second_type}:{second_score:.2f}) "
            f"based on matched cues: [{matched_phrases}]."
        )
        if needs_review:
            rationale += " Flagged for human review due to low confidence or narrow margin."

        return ClassificationResult(
            doc_type=top_type,
            confidence=top_score,
            rationale=rationale,
            evidence=evidences[top_type],
            needs_review=needs_review,
        )
