import re
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.compliance import ComplianceRule
from app.models.document import DocumentMetadata, DocumentSegment
from app.repositories.compliance_repo import ComplianceRepository

_STREET_ADDRESS_RE = re.compile(
    r"^\s*(?:\d+|suite\s+\d+)\b.*\b(?:st|street|ave|avenue|dr|drive|rd|road|way|blvd|park|lane|ln)\b",
    re.IGNORECASE,
)
_ENTITY_SUFFIX_RE = re.compile(
    r"\b(?:inc|corp|llc|ltd|gmbh|labs|biologics|pharma|solutions|partners|works|plant|site|group|co\.?)\b",
    re.IGNORECASE,
)


def _has_entity_name(value: str | None) -> bool:
    if not value or not value.strip():
        return False
    if _STREET_ADDRESS_RE.search(value) and not _ENTITY_SUFFIX_RE.search(value):
        return False
    return True


@dataclass
class ComplianceFindingCandidate:
    rule_id: uuid.UUID | None
    rule_key: str
    document_id: uuid.UUID
    segment_id: uuid.UUID | None
    severity: str
    explanation: str
    supporting_evidence: str | None
    source_page: int | None


DEFAULT_RULES_SPEC: list[dict[str, Any]] = [
    {
        "rule_key": "MISSING_REQUIRED_METADATA",
        "name": "Missing Required Metadata",
        "description": "Flags segments missing required metadata fields defined for their document category.",
        "severity": "high",
        "enabled": True,
        "parameters": {
            "required_fields_by_type": {
                "default": ["doc_identifier", "effective_date", "organization_or_vendor"],
                "certificate_of_analysis": ["doc_identifier", "effective_date", "manufacturer_or_org"],
                "vendor_certificate": ["doc_identifier", "organization_or_vendor", "effective_date", "expiration_date"],
                "supplier_data_form": ["doc_identifier", "organization_or_vendor", "effective_date"],
                "compliance_form": ["doc_identifier", "organization_or_vendor", "effective_date"],
                "manufacturing_record": ["doc_identifier", "organization_or_vendor", "effective_date"],
            }
        },
    },
    {
        "rule_key": "INVALID_DATE_FORMAT",
        "name": "Invalid or Ambiguous Date Format",
        "description": "Flags date fields with unparseable calendar dates or ambiguous numeric formats (e.g. MM/DD vs DD/MM).",
        "severity": "high",
        "enabled": True,
        "parameters": {},
    },
    {
        "rule_key": "EXPIRED_DOCUMENT",
        "name": "Expired Document",
        "description": "Flags segments whose expiration_date is earlier than the evaluation reference date.",
        "severity": "high",
        "enabled": True,
        "parameters": {},
    },
    {
        "rule_key": "OVERDUE_REVIEW",
        "name": "Overdue Document Review (Demo Policy)",
        "description": (
            "Configurable demonstration policy: flags documents past review_date or older than "
            "demo_max_document_age_years since effective_date when no future expiration is set."
        ),
        "severity": "medium",
        "enabled": True,
        "parameters": {"demo_max_document_age_years": 3},
    },
    {
        "rule_key": "MISSING_APPROVAL_INFO",
        "name": "Missing or Pending Approval",
        "description": "Flags segments lacking finalized approval/signature information.",
        "severity": "medium",
        "enabled": True,
        "parameters": {},
    },
    {
        "rule_key": "DATE_INCONSISTENCY",
        "name": "Inconsistent Document Dates",
        "description": "Flags logical date contradictions such as effective_date later than expiration_date or review_date.",
        "severity": "high",
        "enabled": True,
        "parameters": {},
    },
    {
        "rule_key": "INCONSISTENT_IDENTIFIERS",
        "name": "Inconsistent Document Identifiers",
        "description": "Flags conflicting document identifiers across pages of the same segment.",
        "severity": "high",
        "enabled": True,
        "parameters": {},
    },
    {
        "rule_key": "CONFLICTING_METADATA",
        "name": "Conflicting Extracted Metadata",
        "description": "Flags non-identifier metadata fields with conflicting extracted values across pages.",
        "severity": "medium",
        "enabled": True,
        "parameters": {},
    },
    {
        "rule_key": "AMBIGUOUS_SEGMENT_OR_CLASSIFICATION",
        "name": "Ambiguous Boundary or Classification",
        "description": "Flags segments marked for human review due to uncertain splitting or classification confidence.",
        "severity": "low",
        "enabled": True,
        "parameters": {},
    },
]


class ComplianceService:
    """Deterministic configurable compliance rule evaluator for human-in-the-loop review."""

    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.repo = ComplianceRepository(db)

    def ensure_default_rules(self, workspace_id: uuid.UUID) -> list[ComplianceRule]:
        existing = {r.rule_key: r for r in self.repo.list_rules(workspace_id)}
        created_any = False
        for spec in DEFAULT_RULES_SPEC:
            if spec["rule_key"] not in existing:
                params = dict(spec["parameters"])
                if spec["rule_key"] == "OVERDUE_REVIEW":
                    params["demo_max_document_age_years"] = self.settings.COMPLIANCE_DEMO_MAX_DOC_AGE_YEARS
                rule = ComplianceRule(
                    workspace_id=workspace_id,
                    rule_key=spec["rule_key"],
                    name=spec["name"],
                    description=spec["description"],
                    parameters=params,
                    severity=spec["severity"],
                    enabled=spec["enabled"],
                )
                self.db.add(rule)
                created_any = True
            elif spec["rule_key"] == "MISSING_REQUIRED_METADATA":
                rule_obj = existing[spec["rule_key"]]
                req_map = dict((rule_obj.parameters or {}).get("required_fields_by_type") or {})
                if req_map.get("manufacturing_record") == [
                    "doc_identifier",
                    "manufacturer_or_org",
                    "effective_date",
                ]:
                    req_map["manufacturing_record"] = [
                        "doc_identifier",
                        "organization_or_vendor",
                        "effective_date",
                    ]
                    rule_obj.parameters = {**(rule_obj.parameters or {}), "required_fields_by_type": req_map}
                    created_any = True
        if created_any:
            self.db.flush()
        return self.repo.list_rules(workspace_id)

    def evaluate_document(
        self,
        *,
        workspace_id: uuid.UUID,
        document_id: uuid.UUID,
        segments: list[DocumentSegment],
        metadata_by_segment: dict[uuid.UUID, DocumentMetadata],
        reference_date: date | None = None,
    ) -> list[ComplianceFindingCandidate]:
        ref_date = reference_date or date.today()
        rules = {r.rule_key: r for r in self.ensure_default_rules(workspace_id)}
        findings: list[ComplianceFindingCandidate] = []

        for seg in segments:
            meta = metadata_by_segment.get(seg.id)
            if meta is None:
                continue
            findings.extend(
                self._evaluate_segment(
                    rules=rules,
                    document_id=document_id,
                    segment=seg,
                    meta=meta,
                    ref_date=ref_date,
                )
            )
        return findings

    def _evaluate_segment(
        self,
        *,
        rules: dict[str, ComplianceRule],
        document_id: uuid.UUID,
        segment: DocumentSegment,
        meta: DocumentMetadata,
        ref_date: date,
    ) -> list[ComplianceFindingCandidate]:
        out: list[ComplianceFindingCandidate] = []
        details = meta.field_details or {}

        # 1. MISSING_REQUIRED_METADATA
        rule = rules.get("MISSING_REQUIRED_METADATA")
        if rule and rule.enabled:
            req_map = rule.parameters.get("required_fields_by_type", {})
            required = req_map.get(segment.doc_type) or req_map.get(
                "default", ["doc_identifier", "effective_date", "organization_or_vendor"]
            )
            missing: list[str] = []
            for req in required:
                if req == "organization_or_vendor":
                    if not (meta.organization or meta.vendor_name):
                        missing.append("organization/vendor_name")
                elif req == "manufacturer_or_org":
                    if not (_has_entity_name(meta.manufacturer) or _has_entity_name(meta.organization)):
                        missing.append("manufacturer/organization")
                elif not getattr(meta, req, None):
                    # Also check raw detail value in case a date string failed parsing (handled by INVALID_DATE_FORMAT)
                    raw_val = (details.get(req) or {}).get("value")
                    if not raw_val:
                        missing.append(req)
            if missing:
                out.append(
                    ComplianceFindingCandidate(
                        rule_id=rule.id,
                        rule_key=rule.rule_key,
                        document_id=document_id,
                        segment_id=segment.id,
                        severity=rule.severity,
                        explanation=(
                            f"Segment {segment.segment_index} ({segment.doc_type}) is missing required metadata "
                            f"field(s): {', '.join(missing)}. Deterministic policy check for human review."
                        ),
                        supporting_evidence=f"Pages {segment.start_page}-{segment.end_page}",
                        source_page=segment.start_page,
                    )
                )

        # 2. INVALID_DATE_FORMAT
        rule = rules.get("INVALID_DATE_FORMAT")
        if rule and rule.enabled:
            for date_field in ("effective_date", "expiration_date", "review_date"):
                f_info = details.get(date_field) or {}
                f_status = f_info.get("validation_status")
                if f_status in {"invalid_format", "ambiguous"}:
                    out.append(
                        ComplianceFindingCandidate(
                            rule_id=rule.id,
                            rule_key=rule.rule_key,
                            document_id=document_id,
                            segment_id=segment.id,
                            severity=rule.severity,
                            explanation=(
                                f"Field '{date_field}' contains an {f_status} date value "
                                f"('{f_info.get('value')}'). Cannot deterministically validate timeline."
                            ),
                            supporting_evidence=f_info.get("supporting_text"),
                            source_page=f_info.get("source_page") or segment.start_page,
                        )
                    )

        # 3. EXPIRED_DOCUMENT
        rule = rules.get("EXPIRED_DOCUMENT")
        if rule and rule.enabled and meta.expiration_date is not None:
            if meta.expiration_date < ref_date:
                exp_info = details.get("expiration_date") or {}
                out.append(
                    ComplianceFindingCandidate(
                        rule_id=rule.id,
                        rule_key=rule.rule_key,
                        document_id=document_id,
                        segment_id=segment.id,
                        severity=rule.severity,
                        explanation=(
                            f"Document expiration date ({meta.expiration_date.isoformat()}) is earlier than "
                            f"reference date ({ref_date.isoformat()})."
                        ),
                        supporting_evidence=exp_info.get("supporting_text"),
                        source_page=exp_info.get("source_page") or segment.start_page,
                    )
                )

        # 4. OVERDUE_REVIEW (configurable demonstration policy)
        rule = rules.get("OVERDUE_REVIEW")
        if rule and rule.enabled:
            max_age_years = int(
                rule.parameters.get(
                    "demo_max_document_age_years",
                    self.settings.COMPLIANCE_DEMO_MAX_DOC_AGE_YEARS,
                )
            )
            if meta.review_date is not None and meta.review_date < ref_date:
                rev_info = details.get("review_date") or {}
                out.append(
                    ComplianceFindingCandidate(
                        rule_id=rule.id,
                        rule_key=rule.rule_key,
                        document_id=document_id,
                        segment_id=segment.id,
                        severity=rule.severity,
                        explanation=(
                            f"Scheduled review date ({meta.review_date.isoformat()}) is past due as of "
                            f"{ref_date.isoformat()} (configurable demonstration policy)."
                        ),
                        supporting_evidence=rev_info.get("supporting_text"),
                        source_page=rev_info.get("source_page") or segment.start_page,
                    )
                )
            elif meta.effective_date is not None and meta.expiration_date is None:
                age_days = (ref_date - meta.effective_date).days
                if age_days > max_age_years * 365:
                    eff_info = details.get("effective_date") or {}
                    out.append(
                        ComplianceFindingCandidate(
                            rule_id=rule.id,
                            rule_key=rule.rule_key,
                            document_id=document_id,
                            segment_id=segment.id,
                            severity=rule.severity,
                            explanation=(
                                f"Document effective date ({meta.effective_date.isoformat()}) exceeds the "
                                f"configurable {max_age_years}-year demonstration review age policy "
                                "(not a universal regulatory determination)."
                            ),
                            supporting_evidence=eff_info.get("supporting_text"),
                            source_page=eff_info.get("source_page") or segment.start_page,
                        )
                    )

        # 5. MISSING_APPROVAL_INFO
        rule = rules.get("MISSING_APPROVAL_INFO")
        if rule and rule.enabled:
            app_info = details.get("approval_info") or {}
            app_status = app_info.get("validation_status")
            if not meta.approval_info or app_status == "ambiguous":
                out.append(
                    ComplianceFindingCandidate(
                        rule_id=rule.id,
                        rule_key=rule.rule_key,
                        document_id=document_id,
                        segment_id=segment.id,
                        severity=rule.severity,
                        explanation=(
                            "Finalized approval/signature information is missing or pending "
                            f"(observed: '{meta.approval_info or 'none'}')."
                        ),
                        supporting_evidence=app_info.get("supporting_text"),
                        source_page=app_info.get("source_page") or segment.end_page,
                    )
                )

        # 6. DATE_INCONSISTENCY
        rule = rules.get("DATE_INCONSISTENCY")
        if rule and rule.enabled and meta.effective_date is not None:
            if meta.expiration_date is not None and meta.effective_date > meta.expiration_date:
                out.append(
                    ComplianceFindingCandidate(
                        rule_id=rule.id,
                        rule_key=rule.rule_key,
                        document_id=document_id,
                        segment_id=segment.id,
                        severity=rule.severity,
                        explanation=(
                            f"Effective date ({meta.effective_date.isoformat()}) is later than "
                            f"expiration date ({meta.expiration_date.isoformat()})."
                        ),
                        supporting_evidence=(
                            f"Effective: {(details.get('effective_date') or {}).get('supporting_text')} | "
                            f"Expiration: {(details.get('expiration_date') or {}).get('supporting_text')}"
                        ),
                        source_page=(details.get("expiration_date") or {}).get("source_page")
                        or segment.start_page,
                    )
                )
            if meta.review_date is not None and meta.effective_date > meta.review_date:
                out.append(
                    ComplianceFindingCandidate(
                        rule_id=rule.id,
                        rule_key=rule.rule_key,
                        document_id=document_id,
                        segment_id=segment.id,
                        severity=rule.severity,
                        explanation=(
                            f"Effective date ({meta.effective_date.isoformat()}) is later than "
                            f"review date ({meta.review_date.isoformat()})."
                        ),
                        supporting_evidence=(
                            f"Effective: {(details.get('effective_date') or {}).get('supporting_text')} | "
                            f"Review: {(details.get('review_date') or {}).get('supporting_text')}"
                        ),
                        source_page=(details.get("review_date") or {}).get("source_page")
                        or segment.start_page,
                    )
                )

        # 7. INCONSISTENT_IDENTIFIERS
        rule = rules.get("INCONSISTENT_IDENTIFIERS")
        if rule and rule.enabled:
            id_info = details.get("doc_identifier") or {}
            if id_info.get("validation_status") == "conflicting":
                conflicts = id_info.get("conflicts") or []
                conflict_summary = "; ".join(
                    f"{c.get('value')} (p.{c.get('page')})" for c in conflicts
                )
                out.append(
                    ComplianceFindingCandidate(
                        rule_id=rule.id,
                        rule_key=rule.rule_key,
                        document_id=document_id,
                        segment_id=segment.id,
                        severity=rule.severity,
                        explanation=(
                            f"Conflicting document identifiers detected within segment {segment.segment_index}: "
                            f"{conflict_summary}."
                        ),
                        supporting_evidence=conflict_summary,
                        source_page=id_info.get("source_page") or segment.start_page,
                    )
                )

        # 8. CONFLICTING_METADATA
        rule = rules.get("CONFLICTING_METADATA")
        if rule and rule.enabled:
            for fname, f_info in details.items():
                if fname == "doc_identifier":
                    continue
                if f_info.get("validation_status") == "conflicting":
                    conflicts = f_info.get("conflicts") or []
                    conflict_summary = "; ".join(
                        f"{c.get('value')} (p.{c.get('page')})" for c in conflicts
                    )
                    out.append(
                        ComplianceFindingCandidate(
                            rule_id=rule.id,
                            rule_key=rule.rule_key,
                            document_id=document_id,
                            segment_id=segment.id,
                            severity=rule.severity,
                            explanation=(
                                f"Conflicting values detected for metadata field '{fname}': {conflict_summary}."
                            ),
                            supporting_evidence=conflict_summary,
                            source_page=f_info.get("source_page") or segment.start_page,
                        )
                    )

        # 9. AMBIGUOUS_SEGMENT_OR_CLASSIFICATION
        rule = rules.get("AMBIGUOUS_SEGMENT_OR_CLASSIFICATION")
        if rule and rule.enabled and segment.needs_review:
            out.append(
                ComplianceFindingCandidate(
                    rule_id=rule.id,
                    rule_key=rule.rule_key,
                    document_id=document_id,
                    segment_id=segment.id,
                    severity=rule.severity,
                    explanation=(
                        f"Segment {segment.segment_index} (pages {segment.start_page}-{segment.end_page}, "
                        f"classified '{segment.doc_type}' at {segment.classification_confidence:.2f}) "
                        "is flagged for human review due to ambiguous boundary or classification."
                    ),
                    supporting_evidence=segment.classification_rationale,
                    source_page=segment.start_page,
                )
            )

        return out
