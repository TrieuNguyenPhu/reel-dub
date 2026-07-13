"""Amazon Transcribe ASR adapter."""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from video_processor.aws_clients import S3Client, TranscribeClient
from video_processor.aws_config import TranscribeAdapterConfig
from video_processor.aws_errors import is_retryable_aws_error, safe_error_message
from video_processor.exceptions import ProviderError
from video_processor.models import TimestampedSegment
from video_processor.retry import compute_backoff_seconds, retry_call


class AmazonTranscribeProvider:
    """
    Production ASR adapter using Amazon Transcribe.

    Interfaces remain domain-oriented (`Path` in, `TimestampedSegment` out).
    boto3 response shapes never leak into the shared provider Protocol.
    """

    def __init__(
        self,
        *,
        transcribe_client: TranscribeClient,
        s3_client: S3Client,
        config: TranscribeAdapterConfig,
        user_id: str,
        job_id: str,
        sleep: Callable[[float], None] = time.sleep,
        monotonic: Callable[[], float] = time.monotonic,
        http_get_json: Callable[..., dict[str, Any]] | None = None,
    ) -> None:
        self._transcribe = transcribe_client
        self._s3 = s3_client
        self._config = config
        self._user_id = user_id
        self._job_id = job_id
        self._sleep = sleep
        self._monotonic = monotonic
        self._http_get_json = http_get_json or _default_http_get_json

    def transcribe(self, audio_path: Path, *, language: str) -> list[TimestampedSegment]:
        if not audio_path.exists():
            raise ProviderError(f"audio file not found for transcription: {audio_path.name}")

        language_code = self._config.language_map.get(language, language)
        media_key = (
            f"users/{self._user_id}/jobs/{self._job_id}/"
            f"{self._config.media_key_prefix}/{audio_path.name}"
        )
        self._upload_audio(audio_path, media_key)

        transcribe_job_name = f"reeldub-{self._job_id}-{uuid.uuid4().hex[:10]}"
        media_uri = f"s3://{self._config.bucket}/{media_key}"

        try:
            self._start_job(transcribe_job_name, media_uri, language_code)
            transcript_uri = self._poll_until_complete(transcribe_job_name)
            payload = self._fetch_transcript_json(transcript_uri)
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(safe_error_message(exc, context="amazon transcribe")) from exc

        return _segments_from_transcribe_payload(payload)

    def _upload_audio(self, audio_path: Path, media_key: str) -> None:
        def operation() -> None:
            self._s3.upload_file(
                str(audio_path),
                self._config.bucket,
                media_key,
                ExtraArgs={"ContentType": "audio/wav"},
            )

        try:
            retry_call(
                operation,
                is_retryable=is_retryable_aws_error,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="transcribe media upload",
            )
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(safe_error_message(exc, context="transcribe media upload")) from exc

    def _start_job(self, job_name: str, media_uri: str, language_code: str) -> None:
        def operation() -> None:
            self._transcribe.start_transcription_job(
                TranscriptionJobName=job_name,
                LanguageCode=language_code,
                MediaFormat=_media_format(media_uri),
                Media={"MediaFileUri": media_uri},
            )

        retry_call(
            operation,
            is_retryable=is_retryable_aws_error,
            max_attempts=self._config.retry.max_attempts,
            base_seconds=self._config.retry.base_seconds,
            max_seconds=self._config.retry.max_seconds,
            jitter_ratio=self._config.retry.jitter_ratio,
            sleep=self._sleep,
            operation_name="start transcription job",
        )

    def _poll_until_complete(self, job_name: str) -> str:
        deadline = self._monotonic() + self._config.poll_deadline_seconds
        attempt = 0
        while self._monotonic() < deadline:

            def operation() -> dict[str, Any]:
                return self._transcribe.get_transcription_job(TranscriptionJobName=job_name)

            try:
                response = retry_call(
                    operation,
                    is_retryable=is_retryable_aws_error,
                    max_attempts=self._config.retry.max_attempts,
                    base_seconds=self._config.retry.base_seconds,
                    max_seconds=self._config.retry.max_seconds,
                    jitter_ratio=self._config.retry.jitter_ratio,
                    sleep=self._sleep,
                    operation_name="get transcription job",
                )
            except ProviderError:
                raise
            except Exception as exc:  # noqa: BLE001
                raise ProviderError(
                    safe_error_message(exc, context="get transcription job")
                ) from exc

            job = response.get("TranscriptionJob") or {}
            status = str(job.get("TranscriptionJobStatus") or "")
            if status == "COMPLETED":
                transcript = job.get("Transcript")
                uri = None
                if isinstance(transcript, dict):
                    uri = transcript.get("TranscriptFileUri")
                if not uri:
                    raise ProviderError("transcription completed without transcript URI")
                return str(uri)
            if status in {"FAILED", "COMPLETED_WITH_FAILURES"}:
                reason = str(job.get("FailureReason") or "unknown")
                raise ProviderError(f"transcription job failed: {reason}")

            delay = compute_backoff_seconds(
                attempt,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=min(self._config.retry.max_seconds, 5.0),
                jitter_ratio=self._config.retry.jitter_ratio,
            )
            remaining = deadline - self._monotonic()
            if remaining <= 0:
                break
            self._sleep(min(delay, remaining))
            attempt += 1

        raise ProviderError(
            f"transcription polling exceeded deadline of {self._config.poll_deadline_seconds:.0f}s"
        )

    def _fetch_transcript_json(self, transcript_uri: str) -> dict[str, Any]:
        parsed = urlparse(transcript_uri)
        if parsed.scheme == "s3":
            bucket = parsed.netloc
            key = parsed.path.lstrip("/")

            def s3_operation() -> dict[str, Any]:
                obj = self._s3.get_object(Bucket=bucket, Key=key)
                body = obj["Body"].read()
                payload = json.loads(body.decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ProviderError("transcript JSON must be an object")
                return payload

            return retry_call(
                s3_operation,
                is_retryable=is_retryable_aws_error,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="download transcript json",
            )

        def http_operation() -> dict[str, Any]:
            return self._http_get_json(
                transcript_uri,
                connect_timeout=self._config.connect_timeout_seconds,
                read_timeout=self._config.read_timeout_seconds,
            )

        try:
            return retry_call(
                http_operation,
                is_retryable=_is_retryable_http,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="download transcript json",
            )
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(
                safe_error_message(exc, context="download transcript json")
            ) from exc


def _media_format(media_uri: str) -> str:
    lower = media_uri.lower()
    for fmt in ("mp3", "mp4", "wav", "flac", "ogg", "amr", "webm", "m4a"):
        if lower.endswith(f".{fmt}"):
            return fmt
    return "wav"


def _segments_from_transcribe_payload(payload: dict[str, Any]) -> list[TimestampedSegment]:
    results = payload.get("results") or {}
    items = results.get("items") or []
    segments: list[TimestampedSegment] = []
    current_words: list[str] = []
    start_ms: int | None = None
    end_ms: int | None = None
    index = 0

    def flush() -> None:
        nonlocal index, current_words, start_ms, end_ms
        if not current_words or start_ms is None or end_ms is None:
            current_words = []
            start_ms = None
            end_ms = None
            return
        segments.append(
            TimestampedSegment(
                index=index,
                start_ms=start_ms,
                end_ms=max(end_ms, start_ms),
                text=" ".join(current_words).strip(),
            )
        )
        index += 1
        current_words = []
        start_ms = None
        end_ms = None

    for item in items:
        if not isinstance(item, dict):
            continue
        alternatives = item.get("alternatives") or []
        content = ""
        if alternatives and isinstance(alternatives[0], dict):
            content = str(alternatives[0].get("content") or "")
        item_type = str(item.get("type") or "")
        if item_type == "punctuation":
            if current_words and content:
                current_words[-1] = f"{current_words[-1]}{content}"
            if content in {".", "?", "!"}:
                flush()
            continue
        if "start_time" not in item or "end_time" not in item:
            continue
        word_start = int(float(item["start_time"]) * 1000)
        word_end = int(float(item["end_time"]) * 1000)
        if start_ms is None:
            start_ms = word_start
        end_ms = word_end
        if content:
            current_words.append(content)
        if len(current_words) >= 12:
            flush()

    flush()

    if segments:
        return segments

    transcripts = results.get("transcripts") or []
    text = ""
    if transcripts and isinstance(transcripts[0], dict):
        text = str(transcripts[0].get("transcript") or "").strip()
    if not text:
        raise ProviderError("transcription returned empty transcript")
    return [TimestampedSegment(index=0, start_ms=0, end_ms=1000, text=text)]


def _default_http_get_json(
    url: str,
    *,
    connect_timeout: float,
    read_timeout: float,
) -> dict[str, Any]:
    import urllib.error
    import urllib.request

    request = urllib.request.Request(url, method="GET")
    try:
        with urllib.request.urlopen(  # noqa: S310
            request,
            timeout=connect_timeout + read_timeout,
        ) as response:
            body = response.read()
    except urllib.error.URLError as exc:
        raise ProviderError("transcript download failed") from exc
    payload = json.loads(body.decode("utf-8"))
    if not isinstance(payload, dict):
        raise ProviderError("transcript JSON must be an object")
    return payload


def _is_retryable_http(exc: BaseException) -> bool:
    name = type(exc).__name__
    return name in {"URLError", "TimeoutError"} or is_retryable_aws_error(exc)
