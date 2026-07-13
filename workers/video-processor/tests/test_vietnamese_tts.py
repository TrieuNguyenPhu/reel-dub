"""Contract tests for VietnameseTtsProvider."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from video_processor.aws_config import RetryConfig, VietnameseTtsConfig
from video_processor.exceptions import ProviderError
from video_processor.secrets import StaticSecretLoader
from video_processor.vietnamese_tts import VietnameseTtsProvider


class FakeHttp:
    def __init__(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.status = 200
        self.body = b"FAKE_WAV"
        self.headers = {"content-type": "audio/wav"}
        self.failures_remaining = 0

    def post(
        self,
        url: str,
        *,
        headers: dict[str, str],
        body: bytes,
        connect_timeout: float,
        read_timeout: float,
    ) -> tuple[int, bytes, dict[str, str]]:
        self.requests.append(
            {
                "url": url,
                "headers": headers,
                "body": body,
                "connect_timeout": connect_timeout,
                "read_timeout": read_timeout,
            }
        )
        if self.failures_remaining > 0:
            self.failures_remaining -= 1
            return 503, b"unavailable", {"content-type": "text/plain"}
        return self.status, self.body, self.headers


def _config() -> VietnameseTtsConfig:
    return VietnameseTtsConfig(
        base_url="https://tts.example.local",
        synthesize_path="/v1/synthesize",
        secret_name="vi-tts-api-key",
        allowed_hosts=frozenset({"tts.example.local"}),
        connect_timeout_seconds=1.5,
        read_timeout_seconds=7.0,
        retry=RetryConfig(max_attempts=3, base_seconds=0.01, max_seconds=0.02),
    )


def test_tts_sends_text_with_secret_and_timeouts(tmp_path: Path) -> None:
    http = FakeHttp()
    provider = VietnameseTtsProvider(
        config=_config(),
        secret_loader=StaticSecretLoader({"vi-tts-api-key": "super-secret-value"}),
        http_client=http,
        sleep=lambda _d: None,
    )
    out = tmp_path / "seg.wav"
    result = provider.synthesize_segment(
        "Xin chào",
        language="vi",
        output_path=out,
        duration_ms=800,
    )
    assert result == out
    assert out.read_bytes() == b"FAKE_WAV"
    req = http.requests[0]
    assert req["url"] == "https://tts.example.local/v1/synthesize"
    assert req["connect_timeout"] == 1.5
    assert req["read_timeout"] == 7.0
    assert req["headers"]["Authorization"] == "Bearer super-secret-value"
    payload = json.loads(req["body"].decode("utf-8"))
    assert payload["text"] == "Xin chào"
    assert "url" not in payload
    assert "presigned" not in json.dumps(payload).lower()


def test_tts_refuses_presigned_urls(tmp_path: Path) -> None:
    provider = VietnameseTtsProvider(
        config=_config(),
        secret_loader=StaticSecretLoader({"vi-tts-api-key": "secret"}),
        http_client=FakeHttp(),
    )
    with pytest.raises(ProviderError, match="presigned"):
        provider.synthesize_segment(
            "https://bucket.s3.amazonaws.com/obj?X-Amz-Algorithm=AWS4-HMAC-SHA256&X-Amz-Signature=abc",
            language="vi",
            output_path=tmp_path / "x.wav",
            duration_ms=100,
        )


def test_tts_error_does_not_include_secret(tmp_path: Path) -> None:
    http = FakeHttp()
    http.status = 401
    http.body = b'{"error":"invalid token super-secret-value"}'
    provider = VietnameseTtsProvider(
        config=_config(),
        secret_loader=StaticSecretLoader({"vi-tts-api-key": "super-secret-value"}),
        http_client=http,
    )
    with pytest.raises(ProviderError) as exc_info:
        provider.synthesize_segment(
            "text",
            language="vi",
            output_path=tmp_path / "x.wav",
            duration_ms=100,
        )
    assert "super-secret-value" not in str(exc_info.value)


def test_tts_rejects_json_audio_urls(tmp_path: Path) -> None:
    http = FakeHttp()
    http.headers = {"content-type": "application/json"}
    http.body = json.dumps({"audio_url": "https://s3.amazonaws.com/x?X-Amz-Signature=1"}).encode()
    provider = VietnameseTtsProvider(
        config=_config(),
        secret_loader=StaticSecretLoader({"vi-tts-api-key": "secret"}),
        http_client=http,
    )
    with pytest.raises(ProviderError, match="not URLs"):
        provider.synthesize_segment(
            "text",
            language="vi",
            output_path=tmp_path / "x.wav",
            duration_ms=100,
        )


def test_tts_retries_server_errors(tmp_path: Path) -> None:
    http = FakeHttp()
    http.failures_remaining = 1
    provider = VietnameseTtsProvider(
        config=_config(),
        secret_loader=StaticSecretLoader({"vi-tts-api-key": "secret"}),
        http_client=http,
        sleep=lambda _d: None,
    )
    out = provider.synthesize_segment(
        "text",
        language="vi",
        output_path=tmp_path / "x.wav",
        duration_ms=100,
    )
    assert out.exists()
    assert len(http.requests) == 2


def test_tts_rejects_host_outside_allowlist(tmp_path: Path) -> None:
    config = VietnameseTtsConfig(
        base_url="https://evil.example",
        synthesize_path="/v1/synthesize",
        secret_name="vi-tts-api-key",
        allowed_hosts=frozenset({"tts.example.local"}),
        retry=RetryConfig(max_attempts=1, base_seconds=0.01, max_seconds=0.02),
    )
    provider = VietnameseTtsProvider(
        config=config,
        secret_loader=StaticSecretLoader({"vi-tts-api-key": "secret"}),
        http_client=FakeHttp(),
    )
    with pytest.raises(ProviderError, match="allowlist"):
        provider.synthesize_segment(
            "text",
            language="vi",
            output_path=tmp_path / "x.wav",
            duration_ms=100,
        )
