from typing import Any


class CipherError(Exception):
    """Base application error."""

    def __init__(
        self,
        message: str,
        *,
        code: str = "cipher_error",
        status_code: int = 500,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.code = code
        self.status_code = status_code
        self.details = details or {}


class ValidationError(CipherError):
    def __init__(self, message: str, *, code: str = "validation_error", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=422, details=details)


class NotFoundError(CipherError):
    def __init__(self, message: str, *, code: str = "not_found", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=404, details=details)


class ConflictError(CipherError):
    def __init__(self, message: str, *, code: str = "conflict", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=409, details=details)


class StorageError(CipherError):
    def __init__(self, message: str, *, code: str = "storage_error", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=500, details=details)


class ProcessingError(CipherError):
    def __init__(self, message: str, *, code: str = "processing_error", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=500, details=details)


class ProviderConfigurationError(CipherError):
    def __init__(self, message: str, *, code: str = "provider_not_configured", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=503, details=details)


class ProviderUnavailableError(CipherError):
    def __init__(self, message: str, *, code: str = "provider_unavailable", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=502, details=details)


class UnauthorizedError(CipherError):
    def __init__(self, message: str = "Authentication required.", *, code: str = "unauthorized", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=401, details=details)


class ForbiddenError(CipherError):
    def __init__(self, message: str = "Insufficient permissions.", *, code: str = "forbidden", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=403, details=details)


class RateLimitError(CipherError):
    def __init__(self, message: str = "Too many requests. Please try again later.", *, code: str = "rate_limited", details: dict[str, Any] | None = None) -> None:
        super().__init__(message, code=code, status_code=429, details=details)
