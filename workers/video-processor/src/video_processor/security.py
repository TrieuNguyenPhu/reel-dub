"""Security helpers for job-scoped S3 keys and host allowlists."""

from __future__ import annotations

from urllib.parse import urlparse

from video_processor.exceptions import StorageError, ValidationError


def job_prefix(*, user_id: str, job_id: str) -> str:
    """Return the canonical object-key prefix for a user job."""
    user = _require_token(user_id, field="user_id")
    job = _require_token(job_id, field="job_id")
    return f"users/{user}/jobs/{job}/"


def assert_input_key_allowed(*, key: str, user_id: str, job_id: str) -> str:
    """
    Reject object keys outside users/{userId}/jobs/{jobId}/.

    Never treats key fragments as shell commands — callers must pass the
    validated key only as opaque S3 object identifiers.
    """
    cleaned = key.strip().lstrip("/")
    if not cleaned or ".." in cleaned.split("/"):
        raise StorageError("invalid input object key")
    expected = job_prefix(user_id=user_id, job_id=job_id)
    if not cleaned.startswith(expected):
        raise StorageError("input key is outside the expected user/job prefix")
    return cleaned


def assert_host_allowed(url: str, allowed_hosts: frozenset[str]) -> str:
    """Validate that a URL host is present in the configured allowlist."""
    if not allowed_hosts:
        raise ValidationError("TTS host allowlist is empty")
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in {"http", "https"} or not host:
        raise ValidationError("TTS base URL must be an absolute http(s) URL")
    if host not in allowed_hosts:
        raise ValidationError("TTS host is not on the configured allowlist")
    return host


def _require_token(value: str, *, field: str) -> str:
    cleaned = value.strip()
    if not cleaned or "/" in cleaned or ".." in cleaned:
        raise StorageError(f"invalid {field}")
    return cleaned
