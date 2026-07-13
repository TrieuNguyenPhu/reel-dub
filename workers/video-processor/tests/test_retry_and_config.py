"""Unit tests for retry helpers and region config."""

from __future__ import annotations

import pytest

from fake_aws import FakeClientError
from video_processor.aws_config import AwsRegionsConfig
from video_processor.aws_errors import is_retryable_aws_error, safe_error_message
from video_processor.exceptions import ProviderError
from video_processor.retry import compute_backoff_seconds, retry_call


def test_compute_backoff_is_bounded(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("video_processor.retry.random.uniform", lambda _a, b: b)
    delay = compute_backoff_seconds(10, base_seconds=0.5, max_seconds=2.0, jitter_ratio=1.0)
    assert delay == 2.0


def test_retry_call_retries_then_succeeds() -> None:
    calls = {"n": 0}

    def operation() -> str:
        calls["n"] += 1
        if calls["n"] < 3:
            raise FakeClientError("ThrottlingException")
        return "ok"

    result = retry_call(
        operation,
        is_retryable=is_retryable_aws_error,
        max_attempts=5,
        base_seconds=0.01,
        max_seconds=0.02,
        sleep=lambda _d: None,
        operation_name="demo",
    )
    assert result == "ok"
    assert calls["n"] == 3


def test_retry_call_raises_original_non_retryable() -> None:
    def operation() -> None:
        raise FakeClientError("AccessDeniedException")

    with pytest.raises(FakeClientError):
        retry_call(
            operation,
            is_retryable=is_retryable_aws_error,
            max_attempts=5,
            sleep=lambda _d: None,
            operation_name="demo",
        )


def test_retry_exhaustion_wraps_provider_error() -> None:
    def operation() -> None:
        raise FakeClientError("ThrottlingException")

    with pytest.raises(ProviderError, match="failed after"):
        retry_call(
            operation,
            is_retryable=is_retryable_aws_error,
            max_attempts=2,
            base_seconds=0.01,
            max_seconds=0.02,
            sleep=lambda _d: None,
            operation_name="demo",
        )


def test_safe_error_message_excludes_secret_like_text() -> None:
    exc = FakeClientError("ThrottlingException", message="token=super-secret")
    message = safe_error_message(exc, context="demo")
    assert "ThrottlingException" in message
    assert "super-secret" not in message


def test_regions_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AWS_REGION", "us-west-2")
    monkeypatch.delenv("AWS_TRANSCRIBE_REGION", raising=False)
    monkeypatch.setenv("AWS_TRANSLATE_REGION", "eu-west-1")
    monkeypatch.delenv("AWS_S3_REGION", raising=False)
    monkeypatch.delenv("AWS_DYNAMODB_REGION", raising=False)
    cfg = AwsRegionsConfig.from_env()
    assert cfg.transcribe_region == "us-west-2"
    assert cfg.translate_region == "eu-west-1"
    assert cfg.s3_region == "us-west-2"
    assert cfg.dynamodb_region == "us-west-2"
