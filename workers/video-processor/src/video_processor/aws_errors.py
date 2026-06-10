"""Helpers for classifying retryable AWS / HTTP failures without leaking secrets."""

from __future__ import annotations

from typing import Any

RETRYABLE_AWS_ERROR_CODES = frozenset(
    {
        "ThrottlingException",
        "Throttling",
        "TooManyRequestsException",
        "ProvisionedThroughputExceededException",
        "RequestLimitExceeded",
        "InternalServerError",
        "ServiceUnavailable",
        "SlowDown",
        "RequestTimeout",
        "Timeout",
    }
)


def aws_error_code(exc: BaseException) -> str | None:
    """Extract an AWS error code when present; never includes response bodies."""
    response = getattr(exc, "response", None)
    if not isinstance(response, dict):
        return None
    error = response.get("Error")
    if not isinstance(error, dict):
        return None
    code = error.get("Code")
    return str(code) if code is not None else None


def is_retryable_aws_error(exc: BaseException) -> bool:
    code = aws_error_code(exc)
    if code in RETRYABLE_AWS_ERROR_CODES:
        return True
    # botocore often raises ClientError; ConnectionError / timeouts are also retryable.
    name = type(exc).__name__
    if name in {
        "EndpointConnectionError",
        "ConnectTimeoutError",
        "ReadTimeoutError",
        "ConnectionClosedError",
    }:
        return True
    return False


def safe_error_message(exc: BaseException, *, context: str) -> str:
    """Build an error string that never embeds secret material."""
    code = aws_error_code(exc)
    if code:
        return f"{context} failed with AWS error {code}"
    return f"{context} failed with {type(exc).__name__}"


def content_type_for_suffix(path_suffix: str) -> str:
    mapping = {
        ".wav": "audio/wav",
        ".mp3": "audio/mpeg",
        ".mp4": "video/mp4",
        ".json": "application/json",
        ".ass": "text/plain",
    }
    return mapping.get(path_suffix.lower(), "application/octet-stream")


def as_dict(value: Any) -> dict[str, Any]:
    return value if isinstance(value, dict) else {}
