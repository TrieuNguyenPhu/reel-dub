"""Configurable Vietnamese TTS provider over an HTTP API."""

from __future__ import annotations

import base64
import json
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol

from video_processor.aws_config import VietnameseTtsConfig
from video_processor.exceptions import ProviderError, ValidationError
from video_processor.retry import retry_call
from video_processor.secrets import SecretLoader
from video_processor.security import assert_host_allowed


class HttpClient(Protocol):
    def post(
        self,
        url: str,
        *,
        headers: dict[str, str],
        body: bytes,
        connect_timeout: float,
        read_timeout: float,
    ) -> tuple[int, bytes, dict[str, str]]:
        """Return status, body, and response headers (lower-cased keys)."""


class HttpxHttpClient:
    """HTTP client using httpx with explicit connect and read timeouts."""

    def post(
        self,
        url: str,
        *,
        headers: dict[str, str],
        body: bytes,
        connect_timeout: float,
        read_timeout: float,
    ) -> tuple[int, bytes, dict[str, str]]:
        import httpx

        timeout = httpx.Timeout(
            connect=connect_timeout, read=read_timeout, write=read_timeout, pool=connect_timeout
        )
        try:
            with httpx.Client(timeout=timeout) as client:
                response = client.post(url, content=body, headers=headers)
        except httpx.TimeoutException as exc:
            raise ProviderError("vietnamese TTS request timed out") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("vietnamese TTS request failed") from exc

        response_headers = {k.lower(): v for k, v in response.headers.items()}
        return response.status_code, response.content, response_headers


class VietnameseTtsProvider:
    """
    HTTP TTS adapter for Vietnamese synthesis.

    Never accepts or forwards S3 presigned URLs — only plain text is sent.
    API secrets come from an injected SecretLoader and are never placed in errors.
    """

    def __init__(
        self,
        *,
        config: VietnameseTtsConfig,
        secret_loader: SecretLoader,
        http_client: HttpClient | None = None,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._config = config
        self._secret_loader = secret_loader
        self._http = http_client or HttpxHttpClient()
        self._sleep = sleep

    def synthesize_segment(
        self,
        text: str,
        *,
        language: str,
        output_path: Path,
        duration_ms: int,
    ) -> Path:
        if language.lower() not in {"vi", "vi-vn", "vietnamese"}:
            raise ProviderError(f"VietnameseTtsProvider does not support language '{language}'")

        if _looks_like_presigned_url(text):
            raise ProviderError("TTS provider refuses S3 presigned URLs; pass plain text only")

        try:
            assert_host_allowed(self._config.base_url, self._config.allowed_hosts)
        except ValidationError as exc:
            raise ProviderError(str(exc)) from exc

        secret = self._load_secret()
        url = f"{self._config.base_url}{self._config.synthesize_path}"
        request_body = {
            "text": text,
            "language": "vi",
            "voice": self._config.voice,
            "format": self._config.audio_format,
            "target_duration_ms": duration_ms,
        }
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/octet-stream",
            self._config.auth_header: _auth_value(self._config.auth_scheme, secret),
        }

        def operation() -> bytes:
            status, body, response_headers = self._http.post(
                url,
                headers=headers,
                body=json.dumps(request_body).encode("utf-8"),
                connect_timeout=self._config.connect_timeout_seconds,
                read_timeout=self._config.read_timeout_seconds,
            )
            if status >= 500:
                raise _RetryableHttpError(f"TTS upstream status {status}")
            if status >= 400:
                raise ProviderError(f"vietnamese TTS request rejected with status {status}")
            content_type = response_headers.get("content-type", "")
            if "application/json" in content_type:
                audio = _audio_from_json_response(body)
            else:
                audio = body
            if not audio:
                raise ProviderError("vietnamese TTS returned empty audio")
            return audio

        try:
            audio_bytes = retry_call(
                operation,
                is_retryable=_is_retryable_tts,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="vietnamese TTS synthesize",
            )
        except ProviderError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"vietnamese TTS failed with {type(exc).__name__}") from exc

        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_bytes(audio_bytes)
        return output_path

    def _load_secret(self) -> str:
        try:
            secret = self._secret_loader.get_secret(self._config.secret_name)
        except Exception as exc:  # noqa: BLE001
            raise ProviderError(f"failed to load TTS secret '{self._config.secret_name}'") from exc
        if not secret:
            raise ProviderError(f"TTS secret '{self._config.secret_name}' is empty")
        return secret


class _RetryableHttpError(Exception):
    """Internal marker for retryable HTTP upstream failures."""


def _auth_value(scheme: str, secret: str) -> str:
    if not scheme:
        return secret
    return f"{scheme} {secret}"


def _looks_like_presigned_url(text: str) -> bool:
    lowered = text.strip().lower()
    if not lowered.startswith("http"):
        return False
    return (
        "x-amz-algorithm=" in lowered or "x-amz-signature=" in lowered or "amazonaws.com" in lowered
    )


def _audio_from_json_response(body: bytes) -> bytes:
    try:
        payload: dict[str, Any] = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise ProviderError("vietnamese TTS returned invalid JSON") from exc
    for key in ("audio_base64", "audio", "data"):
        value = payload.get(key)
        if isinstance(value, str) and value and not value.startswith("http"):
            try:
                return base64.b64decode(value, validate=False)
            except Exception as exc:  # noqa: BLE001
                raise ProviderError("vietnamese TTS audio payload was not valid base64") from exc
    if any(k in payload for k in ("url", "presigned_url", "audio_url", "s3_url")):
        raise ProviderError("vietnamese TTS must return audio bytes, not URLs")
    raise ProviderError("vietnamese TTS JSON response missing audio payload")


def _is_retryable_tts(exc: BaseException) -> bool:
    return isinstance(exc, _RetryableHttpError)
