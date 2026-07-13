"""Contract tests for AmazonTranslateProvider."""

from __future__ import annotations

from typing import Any

import pytest

from fake_aws import FakeClientError
from video_processor.amazon_translate import AmazonTranslateProvider
from video_processor.aws_config import RetryConfig, TranslateAdapterConfig
from video_processor.exceptions import ProviderError
from video_processor.models import TimestampedSegment


class FakeTranslate:
    def __init__(self) -> None:
        self.calls: list[dict[str, Any]] = []
        self.fail_codes: list[str] = []

    def translate_text(self, **kwargs: Any) -> dict[str, Any]:
        if self.fail_codes:
            code = self.fail_codes.pop(0)
            raise FakeClientError(code)
        self.calls.append(kwargs)
        return {"TranslatedText": f"VI:{kwargs['Text']}"}


def test_translate_preserves_segment_ids_and_timestamps() -> None:
    client = FakeTranslate()
    provider = AmazonTranslateProvider(
        translate_client=client,
        config=TranslateAdapterConfig(
            region="ap-southeast-1",
            retry=RetryConfig(max_attempts=2, base_seconds=0.01, max_seconds=0.02),
        ),
        sleep=lambda _d: None,
    )
    source = [
        TimestampedSegment(index=3, start_ms=100, end_ms=500, text="Hello"),
        TimestampedSegment(index=7, start_ms=600, end_ms=900, text="World"),
    ]
    result = provider.translate_segments(source, source_language="en", target_language="vi")
    assert [(s.index, s.start_ms, s.end_ms) for s in result] == [
        (3, 100, 500),
        (7, 600, 900),
    ]
    assert result[0].text == "VI:Hello"
    assert result[1].text == "VI:World"
    assert client.calls[0]["SourceLanguageCode"] == "en"
    assert client.calls[0]["TargetLanguageCode"] == "vi"


def test_translate_retries_throttling() -> None:
    client = FakeTranslate()
    client.fail_codes = ["ThrottlingException"]
    provider = AmazonTranslateProvider(
        translate_client=client,
        config=TranslateAdapterConfig(
            region="us-east-1",
            retry=RetryConfig(max_attempts=3, base_seconds=0.01, max_seconds=0.02),
        ),
        sleep=lambda _d: None,
    )
    result = provider.translate_segments(
        [TimestampedSegment(index=0, start_ms=0, end_ms=10, text="x")],
        source_language="en",
        target_language="vi",
    )
    assert result[0].text == "VI:x"


def test_translate_non_retryable_error() -> None:
    client = FakeTranslate()
    client.fail_codes = ["AccessDeniedException"]
    provider = AmazonTranslateProvider(
        translate_client=client,
        config=TranslateAdapterConfig(
            region="us-east-1",
            retry=RetryConfig(max_attempts=3, base_seconds=0.01, max_seconds=0.02),
        ),
        sleep=lambda _d: None,
    )
    with pytest.raises(ProviderError, match="AccessDeniedException"):
        provider.translate_segments(
            [TimestampedSegment(index=0, start_ms=0, end_ms=10, text="x")],
            source_language="en",
            target_language="vi",
        )
