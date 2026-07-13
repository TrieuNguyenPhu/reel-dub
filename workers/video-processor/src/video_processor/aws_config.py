"""Environment-driven configuration for production AWS / TTS adapters."""

from __future__ import annotations

import os

from pydantic import BaseModel, Field


def _env(name: str, default: str | None = None) -> str:
    value = os.environ.get(name, default)
    if value is None or value == "":
        raise ValueError(f"missing required environment variable: {name}")
    return value


def _env_float(name: str, default: float) -> float:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return float(raw)


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None or raw == "":
        return default
    return int(raw)


class AwsRegionsConfig(BaseModel):
    """Per-service AWS regions sourced from environment variables."""

    transcribe_region: str
    translate_region: str
    s3_region: str
    dynamodb_region: str

    @classmethod
    def from_env(cls) -> AwsRegionsConfig:
        default_region = os.environ.get("AWS_REGION") or os.environ.get("AWS_DEFAULT_REGION")

        def resolve(specific: str) -> str:
            value = os.environ.get(specific) or default_region
            if value:
                return value
            return _env(specific)

        return cls(
            transcribe_region=resolve("AWS_TRANSCRIBE_REGION"),
            translate_region=resolve("AWS_TRANSLATE_REGION"),
            s3_region=resolve("AWS_S3_REGION"),
            dynamodb_region=resolve("AWS_DYNAMODB_REGION"),
        )


class RetryConfig(BaseModel):
    max_attempts: int = Field(default=5, ge=1)
    base_seconds: float = Field(default=0.2, gt=0)
    max_seconds: float = Field(default=8.0, gt=0)
    jitter_ratio: float = Field(default=1.0, ge=0)

    @classmethod
    def from_env(cls, prefix: str = "AWS_RETRY") -> RetryConfig:
        return cls(
            max_attempts=_env_int(f"{prefix}_MAX_ATTEMPTS", 5),
            base_seconds=_env_float(f"{prefix}_BASE_SECONDS", 0.2),
            max_seconds=_env_float(f"{prefix}_MAX_SECONDS", 8.0),
            jitter_ratio=_env_float(f"{prefix}_JITTER_RATIO", 1.0),
        )


class HttpTimeoutConfig(BaseModel):
    connect_timeout_seconds: float = Field(default=3.0, gt=0)
    read_timeout_seconds: float = Field(default=30.0, gt=0)

    @classmethod
    def from_env(cls, prefix: str) -> HttpTimeoutConfig:
        return cls(
            connect_timeout_seconds=_env_float(f"{prefix}_CONNECT_TIMEOUT_SECONDS", 3.0),
            read_timeout_seconds=_env_float(f"{prefix}_READ_TIMEOUT_SECONDS", 30.0),
        )


class TranscribeAdapterConfig(BaseModel):
    region: str
    bucket: str
    media_key_prefix: str = "transcribe-input"
    poll_deadline_seconds: float = Field(default=600.0, gt=0)
    language_map: dict[str, str] = Field(
        default_factory=lambda: {
            "en": "en-US",
            "es": "es-ES",
            "fr": "fr-FR",
            "de": "de-DE",
            "ja": "ja-JP",
            "ko": "ko-KR",
            "zh": "zh-CN",
            "pt": "pt-BR",
            "vi": "vi-VN",
        }
    )
    retry: RetryConfig = Field(default_factory=RetryConfig)
    connect_timeout_seconds: float = Field(default=3.0, gt=0)
    read_timeout_seconds: float = Field(default=60.0, gt=0)

    @classmethod
    def from_env(cls) -> TranscribeAdapterConfig:
        regions = AwsRegionsConfig.from_env()
        timeouts = HttpTimeoutConfig.from_env("AWS_TRANSCRIBE")
        return cls(
            region=regions.transcribe_region,
            bucket=_env("MEDIA_BUCKET_NAME"),
            media_key_prefix=os.environ.get("AWS_TRANSCRIBE_MEDIA_PREFIX", "transcribe-input"),
            poll_deadline_seconds=_env_float("AWS_TRANSCRIBE_POLL_DEADLINE_SECONDS", 600.0),
            retry=RetryConfig.from_env("AWS_TRANSCRIBE_RETRY"),
            connect_timeout_seconds=timeouts.connect_timeout_seconds,
            read_timeout_seconds=timeouts.read_timeout_seconds,
        )


class TranslateAdapterConfig(BaseModel):
    region: str
    retry: RetryConfig = Field(default_factory=RetryConfig)
    connect_timeout_seconds: float = Field(default=3.0, gt=0)
    read_timeout_seconds: float = Field(default=30.0, gt=0)

    @classmethod
    def from_env(cls) -> TranslateAdapterConfig:
        regions = AwsRegionsConfig.from_env()
        timeouts = HttpTimeoutConfig.from_env("AWS_TRANSLATE")
        return cls(
            region=regions.translate_region,
            retry=RetryConfig.from_env("AWS_TRANSLATE_RETRY"),
            connect_timeout_seconds=timeouts.connect_timeout_seconds,
            read_timeout_seconds=timeouts.read_timeout_seconds,
        )


class VietnameseTtsConfig(BaseModel):
    """HTTP TTS API settings. Secrets are loaded separately via SecretLoader."""

    base_url: str
    synthesize_path: str = "/v1/synthesize"
    secret_name: str
    auth_header: str = "Authorization"
    auth_scheme: str = "Bearer"
    audio_format: str = "wav"
    voice: str = "default"
    allowed_hosts: frozenset[str] = Field(default_factory=frozenset)
    connect_timeout_seconds: float = Field(default=3.0, gt=0)
    read_timeout_seconds: float = Field(default=60.0, gt=0)
    retry: RetryConfig = Field(default_factory=RetryConfig)

    @classmethod
    def from_env(cls) -> VietnameseTtsConfig:
        timeouts = HttpTimeoutConfig.from_env("VI_TTS")
        allowed_raw = os.environ.get("VI_TTS_ALLOWED_HOSTS", "")
        allowed = frozenset(part.strip().lower() for part in allowed_raw.split(",") if part.strip())
        return cls(
            base_url=_env("VI_TTS_BASE_URL").rstrip("/"),
            synthesize_path=os.environ.get("VI_TTS_SYNTHESIZE_PATH", "/v1/synthesize"),
            secret_name=_env("VI_TTS_SECRET_NAME"),
            auth_header=os.environ.get("VI_TTS_AUTH_HEADER", "Authorization"),
            auth_scheme=os.environ.get("VI_TTS_AUTH_SCHEME", "Bearer"),
            audio_format=os.environ.get("VI_TTS_AUDIO_FORMAT", "wav"),
            voice=os.environ.get("VI_TTS_VOICE", "default"),
            allowed_hosts=allowed,
            connect_timeout_seconds=timeouts.connect_timeout_seconds,
            read_timeout_seconds=timeouts.read_timeout_seconds,
            retry=RetryConfig.from_env("VI_TTS_RETRY"),
        )


class S3ArtifactStoreConfig(BaseModel):
    bucket: str
    region: str
    connect_timeout_seconds: float = Field(default=3.0, gt=0)
    read_timeout_seconds: float = Field(default=60.0, gt=0)
    retry: RetryConfig = Field(default_factory=RetryConfig)

    @classmethod
    def from_env(cls) -> S3ArtifactStoreConfig:
        regions = AwsRegionsConfig.from_env()
        timeouts = HttpTimeoutConfig.from_env("AWS_S3")
        return cls(
            bucket=_env("MEDIA_BUCKET_NAME"),
            region=regions.s3_region,
            connect_timeout_seconds=timeouts.connect_timeout_seconds,
            read_timeout_seconds=timeouts.read_timeout_seconds,
            retry=RetryConfig.from_env("AWS_S3_RETRY"),
        )


class DynamoDbJobRepositoryConfig(BaseModel):
    table_name: str
    region: str
    connect_timeout_seconds: float = Field(default=3.0, gt=0)
    read_timeout_seconds: float = Field(default=10.0, gt=0)
    retry: RetryConfig = Field(default_factory=RetryConfig)

    @classmethod
    def from_env(cls) -> DynamoDbJobRepositoryConfig:
        regions = AwsRegionsConfig.from_env()
        timeouts = HttpTimeoutConfig.from_env("AWS_DYNAMODB")
        return cls(
            table_name=_env("JOBS_TABLE_NAME"),
            region=regions.dynamodb_region,
            connect_timeout_seconds=timeouts.connect_timeout_seconds,
            read_timeout_seconds=timeouts.read_timeout_seconds,
            retry=RetryConfig.from_env("AWS_DYNAMODB_RETRY"),
        )
