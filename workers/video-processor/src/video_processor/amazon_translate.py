"""Amazon Translate adapter that preserves segment IDs and timestamps."""

from __future__ import annotations

import time
from collections.abc import Callable

from video_processor.aws_clients import TranslateClient
from video_processor.aws_config import TranslateAdapterConfig
from video_processor.aws_errors import is_retryable_aws_error, safe_error_message
from video_processor.exceptions import ProviderError
from video_processor.models import TimestampedSegment
from video_processor.retry import retry_call


class AmazonTranslateProvider:
    """Translates segment text while preserving index/start_ms/end_ms."""

    def __init__(
        self,
        *,
        translate_client: TranslateClient,
        config: TranslateAdapterConfig,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._client = translate_client
        self._config = config
        self._sleep = sleep

    def translate_segments(
        self,
        segments: list[TimestampedSegment],
        *,
        source_language: str,
        target_language: str,
    ) -> list[TimestampedSegment]:
        translated: list[TimestampedSegment] = []
        for segment in segments:
            text = self._translate_text(
                segment.text,
                source_language=source_language,
                target_language=target_language,
            )
            translated.append(
                TimestampedSegment(
                    index=segment.index,
                    start_ms=segment.start_ms,
                    end_ms=segment.end_ms,
                    text=text,
                )
            )
        return translated

    def _translate_text(
        self,
        text: str,
        *,
        source_language: str,
        target_language: str,
    ) -> str:
        if not text.strip():
            return text

        def operation() -> str:
            response = self._client.translate_text(
                Text=text,
                SourceLanguageCode=source_language,
                TargetLanguageCode=target_language,
            )
            translated = response.get("TranslatedText")
            if not isinstance(translated, str):
                raise ProviderError("translate response missing TranslatedText")
            return translated

        try:
            return retry_call(
                operation,
                is_retryable=is_retryable_aws_error,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="amazon translate",
            )
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(safe_error_message(exc, context="amazon translate")) from exc
