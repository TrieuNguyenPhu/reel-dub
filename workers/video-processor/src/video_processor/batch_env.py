"""AWS Batch environment contract for the video processor worker."""

from __future__ import annotations

import os
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

from video_processor.security import assert_input_key_allowed


class BatchJobEnv(BaseModel):
    """Environment variables injected by the Batch job definition / overrides."""

    job_id: str
    user_id: str
    input_bucket: str
    input_key: str
    job_table: str
    target_language: str
    voice_id: str
    subtitle_style: str
    rewrite_enabled: bool = False
    work_root: Path = Field(default_factory=lambda: Path("/tmp/reel-dub"))
    max_download_bytes: int = Field(default=500 * 1024 * 1024, gt=0)
    max_artifact_bytes: int = Field(default=500 * 1024 * 1024, gt=0)
    tts_allowed_hosts: frozenset[str] = Field(default_factory=frozenset)

    @field_validator("job_id", "user_id", "input_bucket", "job_table")
    @classmethod
    def _non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("must not be empty")
        return cleaned

    @classmethod
    def from_environ(cls, environ: dict[str, str] | None = None) -> BatchJobEnv:
        env = environ if environ is not None else dict(os.environ)
        job_id = _require(env, "JOB_ID")
        user_id = _require(env, "USER_ID")
        input_key = assert_input_key_allowed(
            key=_require(env, "INPUT_KEY"),
            user_id=user_id,
            job_id=job_id,
        )
        allowlist_raw = env.get("VI_TTS_ALLOWED_HOSTS", "")
        work_root_raw = env.get("WORKER_WORK_ROOT", "/tmp/reel-dub")
        return cls(
            job_id=job_id,
            user_id=user_id,
            input_bucket=_require(env, "INPUT_BUCKET"),
            input_key=input_key,
            job_table=_require(env, "JOB_TABLE"),
            target_language=_require(env, "TARGET_LANGUAGE"),
            voice_id=_require(env, "VOICE_ID"),
            subtitle_style=_require(env, "SUBTITLE_STYLE"),
            rewrite_enabled=_bool(env.get("REWRITE_ENABLED"), default=False),
            work_root=Path(work_root_raw),
            max_download_bytes=_int(env.get("MAX_DOWNLOAD_BYTES"), 500 * 1024 * 1024),
            max_artifact_bytes=_int(env.get("MAX_ARTIFACT_BYTES"), 500 * 1024 * 1024),
            tts_allowed_hosts=_parse_host_allowlist(allowlist_raw),
        )


def _require(env: dict[str, str], name: str) -> str:
    value = env.get(name)
    if value is None or value == "":
        raise ValueError(f"missing required environment variable: {name}")
    return value


def _bool(raw: str | None, *, default: bool) -> bool:
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _int(raw: str | None, default: int) -> int:
    if raw is None or raw == "":
        return default
    return int(raw)


def _parse_host_allowlist(raw: str) -> frozenset[str]:
    return frozenset(part.strip().lower() for part in raw.split(",") if part.strip())
