import hashlib
import re
from dataclasses import dataclass

import fitz

_DANGEROUS_PDF_ACTION_RE = re.compile(rb"/(?:JavaScript|JS|Launch)(?=[\s/<>\[\](])")


@dataclass(frozen=True)
class PDFValidationResult:
    valid: bool
    sha256_hash: str | None = None
    page_count: int = 0
    error: str | None = None


ALLOWED_CONTENT_TYPES = {
    "application/pdf",
    "application/x-pdf",
    "application/octet-stream",
    "",
}


def validate_pdf_bytes(
    data: bytes,
    *,
    filename: str,
    content_type: str | None,
    max_size_bytes: int,
    max_pages: int = 200,
) -> PDFValidationResult:
    """Validate uploaded PDF bytes for type, size, magic header, encryption, and structure."""
    if not filename.lower().endswith(".pdf"):
        return PDFValidationResult(valid=False, error="Unsupported file extension; only .pdf is allowed.")

    normalized_ct = (content_type or "").split(";")[0].strip().lower()
    if normalized_ct and normalized_ct not in ALLOWED_CONTENT_TYPES:
        return PDFValidationResult(
            valid=False,
            error=f"Unsupported content type '{normalized_ct}'; expected application/pdf.",
        )

    if len(data) == 0:
        return PDFValidationResult(valid=False, error="Uploaded file is empty (0 bytes).")

    if len(data) > max_size_bytes:
        return PDFValidationResult(
            valid=False,
            error=f"File exceeds maximum allowed size of {max_size_bytes // (1024 * 1024)} MB.",
        )

    # Check PDF magic bytes near start of file (PDF spec allows leading bytes within first 1024 bytes)
    if b"%PDF-" not in data[:1024]:
        return PDFValidationResult(valid=False, error="Invalid file signature; missing %PDF- header.")

    if _DANGEROUS_PDF_ACTION_RE.search(data):
        return PDFValidationResult(
            valid=False,
            error="PDF contains unsupported active scripting or launch actions (/JavaScript, /JS, or /Launch).",
        )

    sha256_hash = hashlib.sha256(data).hexdigest()

    try:
        doc = fitz.open(stream=data, filetype="pdf")
    except Exception as exc:
        return PDFValidationResult(
            valid=False,
            sha256_hash=sha256_hash,
            error=f"Corrupted or unreadable PDF structure: {exc}",
        )

    try:
        if doc.is_encrypted or doc.needs_pass:
            return PDFValidationResult(
                valid=False,
                sha256_hash=sha256_hash,
                error="Encrypted or password-protected PDFs are not supported.",
            )
        page_count = doc.page_count
        if page_count <= 0:
            return PDFValidationResult(
                valid=False,
                sha256_hash=sha256_hash,
                error="PDF contains zero pages.",
            )
        if page_count > max_pages:
            return PDFValidationResult(
                valid=False,
                sha256_hash=sha256_hash,
                error=f"PDF page count ({page_count}) exceeds maximum allowed limit of {max_pages} pages.",
            )
        # Smoke-check first page load to catch truncated/broken page trees early
        _ = doc.load_page(0)
    except Exception as exc:
        return PDFValidationResult(
            valid=False,
            sha256_hash=sha256_hash,
            error=f"Invalid PDF page tree: {exc}",
        )
    finally:
        doc.close()

    return PDFValidationResult(valid=True, sha256_hash=sha256_hash, page_count=page_count)
