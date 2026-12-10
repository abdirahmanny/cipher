import hashlib
import hmac
import secrets
import threading
import time
from collections import defaultdict, deque

from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_PASSWORD_HASHER = PasswordHasher(
    time_cost=2,
    memory_cost=65536,  # 64 MiB
    parallelism=1,
)
# Dummy hash computed once at import time so unknown emails still exercise Argon2id work.
_DUMMY_HASH = _PASSWORD_HASHER.hash("cipher-constant-timing-dummy-secret")

_RATE_LOCK = threading.Lock()
_ATTEMPTS: dict[str, deque[float]] = defaultdict(deque)


def normalize_email(email: str) -> str:
    return email.strip().lower()


def hash_password(password: str) -> str:
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bool(_PASSWORD_HASHER.verify(password_hash, password))
    except VerifyMismatchError:
        return False
    except Exception:
        return False


def verify_dummy_password(password: str) -> None:
    """Run constant-cost verification when email is absent to reduce account-enumeration timing leak."""
    try:
        _PASSWORD_HASHER.verify(_DUMMY_HASH, password)
    except Exception:
        pass


def password_needs_rehash(password_hash: str) -> bool:
    return bool(_PASSWORD_HASHER.check_needs_rehash(password_hash))


def generate_opaque_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def verify_token_hash(raw_token: str, expected_hash: str) -> bool:
    computed = hash_token(raw_token)
    return hmac.compare_digest(computed, expected_hash)


def check_login_rate_limit(
    key: str, *, max_attempts: int, window_seconds: int
) -> tuple[bool, int]:
    """Sliding-window rate limiter; returns (allowed, retry_after_seconds)."""
    now = time.monotonic()
    cutoff = now - window_seconds
    with _RATE_LOCK:
        dq = _ATTEMPTS[key]
        while dq and dq[0] < cutoff:
            dq.popleft()
        if len(dq) >= max_attempts:
            retry_after = max(1, int(dq[0] + window_seconds - now))
            return False, retry_after
        return True, 0


def record_failed_login_attempt(key: str) -> None:
    with _RATE_LOCK:
        _ATTEMPTS[key].append(time.monotonic())


def clear_login_rate_limit(key: str) -> None:
    with _RATE_LOCK:
        _ATTEMPTS.pop(key, None)


def reset_rate_limiter_for_tests() -> None:
    with _RATE_LOCK:
        _ATTEMPTS.clear()
