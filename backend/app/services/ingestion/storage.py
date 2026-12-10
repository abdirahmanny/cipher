import re
import uuid
from pathlib import Path

from app.core.exceptions import StorageError


def sanitize_filename(filename: str) -> str:
    """Return a safe basename without directory traversal or control characters."""
    name = Path(filename.replace("\\", "/")).name
    name = re.sub(r"[^A-Za-z0-9._-]", "_", name).strip("._")
    if not name:
        name = "document.pdf"
    if not name.lower().endswith(".pdf"):
        name = f"{name}.pdf"
    return name[:200]


class LocalStorageBackend:
    """Local private file storage with strict path-traversal protection."""

    def __init__(self, base_dir: str | Path) -> None:
        self.base_dir = Path(base_dir).resolve()
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def _safe_resolve(self, relative_key: str) -> Path:
        candidate = (self.base_dir / relative_key).resolve()
        if not candidate.is_relative_to(self.base_dir):
            raise StorageError("Invalid storage key: path traversal detected")
        return candidate

    def save_pdf(self, workspace_id: uuid.UUID, document_id: uuid.UUID, content: bytes) -> str:
        """Persist raw PDF bytes under an isolated UUID-keyed path and return storage URI."""
        relative_key = f"{workspace_id}/{document_id}/original.pdf"
        target_path = self._safe_resolve(relative_key)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            target_path.write_bytes(content)
        except OSError as exc:
            raise StorageError(f"Failed to write file to local storage: {exc}") from exc
        return relative_key

    def resolve_path(self, storage_uri: str) -> Path:
        path = self._safe_resolve(storage_uri)
        if not path.is_file():
            raise StorageError(f"Stored file not found for key '{storage_uri}'")
        return path

    def read_bytes(self, storage_uri: str) -> bytes:
        return self.resolve_path(storage_uri).read_bytes()

    def delete_object(self, storage_uri: str) -> None:
        path = self._safe_resolve(storage_uri)
        if path.is_file():
            path.unlink(missing_ok=True)
            parent = path.parent
            try:
                if parent.is_relative_to(self.base_dir) and parent != self.base_dir and not any(parent.iterdir()):
                    parent.rmdir()
            except OSError:
                pass

    def is_writable(self) -> bool:
        try:
            probe = self.base_dir / ".health_probe"
            probe.write_text("ok", encoding="utf-8")
            probe.unlink(missing_ok=True)
            return True
        except OSError:
            return False
