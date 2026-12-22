import re
from dataclasses import dataclass, field
from datetime import date, datetime
from typing import Any

from app.schemas.document import ExtractedFieldSchema

_FIELD_PATTERNS: dict[str, tuple[tuple[re.Pattern[str], str], ...]] = {
    "title": (
        (
            re.compile(r"^\s*(?:document\s*title|title)\s*[:\-]\s*(.+)$", re.IGNORECASE),
            "regex_key_value",
        ),
    ),
    "doc_identifier": (
        (
            re.compile(
                r"^\s*(?:document\s*(?:id|identifier|no\.?|number)|doc\.?\s*(?:id|no\.?)|certificate\s*(?:id|no\.?|number)|form\s*(?:id|no\.?)|record\s*(?:id|no\.?)|coa\s*(?:no\.?|id)|reference\s*no\.?)(?:\s*[:#.\-]\s*|\s+)([A-Z0-9][A-Z0-9._/-]{1,60})",
                re.IGNORECASE,
            ),
            "regex_key_value",
        ),
    ),
    "organization": (
        (
            re.compile(
                r"^\s*(?:organization|company|issuing\s*organization|issued\s*by|entity)\s*[:.\-]\s*(.+)$",
                re.IGNORECASE,
            ),
            "regex_key_value",
        ),
    ),
    "vendor_name": (
        (
            re.compile(
                r"^\s*(?:vendor\s*name|vendor|supplier\s*name|supplier)\s*[:.\-]\s*(.+)$",
                re.IGNORECASE,
            ),
            "regex_key_value",
        ),
    ),
    "manufacturer": (
        (
            re.compile(
                r"^\s*(?:manufacturer|manufacturing\s*site|mfg\.?\s*site)\s*[:.\-]\s*(.+)$",
                re.IGNORECASE,
            ),
            "regex_key_value",
        ),
    ),
    "doc_type": (
        (
            re.compile(r"^\s*(?:document\s*type|doc\.?\s*type)\s*[:.\-]\s*(.+)$", re.IGNORECASE),
            "regex_key_value",
        ),
    ),
    "revision_number": (
        (
            re.compile(
                r"^\s*(?:revision(?:\s*(?:no\.?|number))?|rev\.?|version)\s*[:#.\-]\s*([A-Za-z0-9._-]{1,24})",
                re.IGNORECASE,
            ),
            "regex_key_value",
        ),
    ),
    "effective_date": (
        (
            re.compile(
                r"^\s*(?:effective\s*date|date\s*effective|issue\s*date|date\s*issued|valid\s*from)\s*[:.\-]\s*(.+)$",
                re.IGNORECASE,
            ),
            "regex_key_value",
        ),
    ),
    "expiration_date": (
        (
            re.compile(
                r"^\s*(?:expiration\s*date|expiry\s*date|expires\s*on|valid\s*until|valid\s*through)\s*[:.\-]\s*(.+)$",
                re.IGNORECASE,
            ),
            "regex_key_value",
        ),
    ),
    "review_date": (
        (
            re.compile(
                r"^\s*(?:next\s*review\s*date|review\s*date|due\s*for\s*review)\s*[:.\-]\s*(.+)$",
                re.IGNORECASE,
            ),
            "regex_key_value",
        ),
    ),
    "approval_info": (
        (
            re.compile(
                r"^\s*(?:approved\s*by|qa\s*approval|authorized\s*by|approval|signed\s*by)\s*[:.\-]\s*(.+)$",
                re.IGNORECASE,
            ),
            "regex_key_value",
        ),
    ),
}

_DATE_FIELD_NAMES = {"effective_date", "expiration_date", "review_date"}

_HEADER_CANDIDATE_PATTERN = re.compile(
    r"(?:certificate\s+of\s+analysis|supplier\s+data\s+form|vendor\s+(?:qualification\s+)?certificate|(?:regulatory\s+)?compliance\s+(?:form|declaration|statement)|(?:batch\s+)?manufacturing\s+record|gmp\s+certificate|quality\s+agreement)",
    re.IGNORECASE,
)

_PENDING_APPROVAL_RE = re.compile(r"\b(?:pending|unsigned|not\s+approved|tbd|draft)\b", re.IGNORECASE)


def parse_date_deterministic(raw: str) -> tuple[date | None, str]:
    """Parse a date string strictly without guessing ambiguous numeric formats.

    Returns (parsed_date, status) where status is 'valid', 'ambiguous', or 'invalid_format'.
    """
    cleaned = raw.strip()
    # Strip trailing parenthetical notes or extra tokens separated by '|'
    cleaned = re.split(r"\s+\|\s+|\s{2,}", cleaned)[0].strip()

    # 1. ISO YYYY-MM-DD or YYYY/MM/DD
    iso_m = re.fullmatch(r"(\d{4})[-/](\d{1,2})[-/](\d{1,2})", cleaned)
    if iso_m:
        y, m, d = int(iso_m.group(1)), int(iso_m.group(2)), int(iso_m.group(3))
        try:
            return date(y, m, d), "valid"
        except ValueError:
            return None, "invalid_format"

    # 2. Named month formats
    for fmt in ("%d-%b-%Y", "%d %b %Y", "%d-%B-%Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y", "%B %d %Y"):
        try:
            return datetime.strptime(cleaned, fmt).date(), "valid"
        except ValueError:
            continue

    # 3. Numeric MM/DD/YYYY or DD/MM/YYYY or with hyphens
    num_m = re.fullmatch(r"(\d{1,2})[-/](\d{1,2})[-/](\d{4})", cleaned)
    if num_m:
        a, b, y = int(num_m.group(1)), int(num_m.group(2)), int(num_m.group(3))
        if a > 12 and b <= 12:
            try:
                return date(y, b, a), "valid"
            except ValueError:
                return None, "invalid_format"
        if b > 12 and a <= 12:
            try:
                return date(y, a, b), "valid"
            except ValueError:
                return None, "invalid_format"
        if a <= 12 and b <= 12:
            if a == b:
                try:
                    return date(y, a, b), "valid"
                except ValueError:
                    return None, "invalid_format"
            return None, "ambiguous"
        return None, "invalid_format"

    return None, "invalid_format"


@dataclass
class ExtractedMetadataBundle:
    title: str | None = None
    doc_identifier: str | None = None
    organization: str | None = None
    vendor_name: str | None = None
    manufacturer: str | None = None
    doc_type: str | None = None
    revision_number: str | None = None
    effective_date: date | None = None
    expiration_date: date | None = None
    review_date: date | None = None
    approval_info: str | None = None
    field_details: dict[str, ExtractedFieldSchema] = field(default_factory=dict)
    validation_status: str = "incomplete"
    validation_errors: list[str] = field(default_factory=list)


class MetadataExtractionService:
    """Deterministic regex & structural metadata extractor with provenance and conflict detection."""

    def extract_for_segment(
        self,
        pages: list[tuple[int, str]],
        *,
        classified_doc_type: str | None = None,
    ) -> ExtractedMetadataBundle:
        candidates: dict[str, list[dict[str, Any]]] = {k: [] for k in _FIELD_PATTERNS}

        for page_num, text in pages:
            lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
            for line in lines:
                for field_name, patterns in _FIELD_PATTERNS.items():
                    for pattern, method in patterns:
                        m = pattern.match(line)
                        if m:
                            val = m.group(1).strip().rstrip(".,;")
                            if val:
                                candidates[field_name].append(
                                    {
                                        "raw_value": val,
                                        "page": page_num,
                                        "supporting_text": line[:300],
                                        "method": method,
                                    }
                                )
                            break

            # Fallback title extraction from top header on first page of segment if explicit Title label absent
            if page_num == pages[0][0] and not candidates["title"]:
                for line in lines[:8]:
                    if _HEADER_CANDIDATE_PATTERN.search(line) and ":" not in line:
                        candidates["title"].append(
                            {
                                "raw_value": line[:200],
                                "page": page_num,
                                "supporting_text": line[:300],
                                "method": "header_heuristic",
                            }
                        )
                        break

        # If organization wasn't explicitly labeled, optionally mirror explicit vendor/manufacturer only as fallback?
        # Wait: keep organization distinct unless explicitly labeled, or record explicitly if absent.
        # Let's NOT fabricate organization from vendor_name unless explicitly present; compliance checks can accept organization or vendor_name.

        field_details: dict[str, ExtractedFieldSchema] = {}
        parsed_dates: dict[str, date | None] = {}
        validation_errors: list[str] = []

        for field_name in _FIELD_PATTERNS:
            hits = candidates[field_name]
            if not hits:
                if field_name == "doc_type" and classified_doc_type and classified_doc_type != "unknown":
                    field_details[field_name] = ExtractedFieldSchema(
                        value=classified_doc_type,
                        source_page=pages[0][0] if pages else None,
                        supporting_text="Derived from deterministic segment classification.",
                        extraction_method="segment_classifier",
                        validation_status="valid",
                    )
                else:
                    field_details[field_name] = ExtractedFieldSchema(
                        value=None,
                        source_page=None,
                        supporting_text=None,
                        extraction_method="not_found",
                        validation_status="missing",
                    )
                continue

            if field_name in _DATE_FIELD_NAMES:
                field_schema, parsed_val, errs = self._resolve_date_candidates(field_name, hits)
                field_details[field_name] = field_schema
                parsed_dates[field_name] = parsed_val
                validation_errors.extend(errs)
            else:
                field_schema, errs = self._resolve_text_candidates(field_name, hits)
                field_details[field_name] = field_schema
                validation_errors.extend(errs)

        # Compute overall validation status
        statuses = {fd.validation_status for fd in field_details.values()}
        if "conflicting" in statuses:
            overall_status = "conflicting"
        elif "invalid_format" in statuses or "ambiguous" in statuses:
            overall_status = "invalid"
        elif not field_details["doc_identifier"].value or not field_details["effective_date"].value:
            overall_status = "incomplete"
        else:
            overall_status = "valid"

        return ExtractedMetadataBundle(
            title=field_details["title"].value,
            doc_identifier=field_details["doc_identifier"].value,
            organization=field_details["organization"].value,
            vendor_name=field_details["vendor_name"].value,
            manufacturer=field_details["manufacturer"].value,
            doc_type=field_details["doc_type"].value,
            revision_number=field_details["revision_number"].value,
            effective_date=parsed_dates.get("effective_date"),
            expiration_date=parsed_dates.get("expiration_date"),
            review_date=parsed_dates.get("review_date"),
            approval_info=field_details["approval_info"].value,
            field_details=field_details,
            validation_status=overall_status,
            validation_errors=validation_errors,
        )

    def _resolve_text_candidates(
        self, field_name: str, hits: list[dict[str, Any]]
    ) -> tuple[ExtractedFieldSchema, list[str]]:
        errors: list[str] = []
        norm_map: dict[str, dict[str, Any]] = {}
        for h in hits:
            norm_key = " ".join(h["raw_value"].split()).lower()
            if norm_key not in norm_map:
                norm_map[norm_key] = h

        first = hits[0]
        if len(norm_map) > 1:
            conflicts = [
                {
                    "value": item["raw_value"],
                    "page": item["page"],
                    "supporting_text": item["supporting_text"],
                }
                for item in norm_map.values()
            ]
            errors.append(
                f"Conflicting values detected for '{field_name}': "
                + ", ".join(c["value"] for c in conflicts)
            )
            return (
                ExtractedFieldSchema(
                    value=first["raw_value"],
                    source_page=first["page"],
                    supporting_text=first["supporting_text"],
                    extraction_method=first["method"],
                    validation_status="conflicting",
                    conflicts=conflicts,
                ),
                errors,
            )

        val_status = "valid"
        if field_name == "approval_info" and _PENDING_APPROVAL_RE.search(first["raw_value"]):
            val_status = "ambiguous"
            errors.append(f"Approval info indicates non-final/pending status: '{first['raw_value']}'")

        return (
            ExtractedFieldSchema(
                value=first["raw_value"],
                source_page=first["page"],
                supporting_text=first["supporting_text"],
                extraction_method=first["method"],
                validation_status=val_status,
            ),
            errors,
        )

    def _resolve_date_candidates(
        self, field_name: str, hits: list[dict[str, Any]]
    ) -> tuple[ExtractedFieldSchema, date | None, list[str]]:
        errors: list[str] = []
        first = hits[0]
        parsed_entries: list[tuple[date | None, str, dict[str, Any]]] = []
        for h in hits:
            dt, status = parse_date_deterministic(h["raw_value"])
            parsed_entries.append((dt, status, h))

        valid_dates = {dt.isoformat(): (dt, h) for dt, status, h in parsed_entries if dt is not None}

        if len(valid_dates) > 1:
            conflicts = [
                {
                    "value": iso_val,
                    "page": item[1]["page"],
                    "supporting_text": item[1]["supporting_text"],
                }
                for iso_val, item in valid_dates.items()
            ]
            errors.append(
                f"Conflicting dates detected for '{field_name}': "
                + ", ".join(c["value"] for c in conflicts)
            )
            first_dt = next(iter(valid_dates.values()))[0]
            return (
                ExtractedFieldSchema(
                    value=first_dt.isoformat(),
                    source_page=first["page"],
                    supporting_text=first["supporting_text"],
                    extraction_method=first["method"],
                    validation_status="conflicting",
                    conflicts=conflicts,
                ),
                first_dt,
                errors,
            )

        # Check first entry status if no valid date or invalid/ambiguous encountered
        dt0, status0, h0 = parsed_entries[0]
        if status0 in {"invalid_format", "ambiguous"}:
            errors.append(
                f"Date field '{field_name}' has {status0} value '{h0['raw_value']}' on page {h0['page']}."
            )
            return (
                ExtractedFieldSchema(
                    value=h0["raw_value"],
                    source_page=h0["page"],
                    supporting_text=h0["supporting_text"],
                    extraction_method=h0["method"],
                    validation_status=status0,
                ),
                None,
                errors,
            )

        assert dt0 is not None
        return (
            ExtractedFieldSchema(
                value=dt0.isoformat(),
                source_page=h0["page"],
                supporting_text=h0["supporting_text"],
                extraction_method=h0["method"],
                validation_status="valid",
            ),
            dt0,
            errors,
        )
