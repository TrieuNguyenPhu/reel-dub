"""Shared Pydantic models for segments, checkpoints, and pipeline results."""

from __future__ import annotations

from typing import Self

from pydantic import BaseModel, Field, model_validator


class TimestampedSegment(BaseModel):
    """A single timed text segment used across ASR, translation, and TTS."""

    index: int = Field(ge=0)
    start_ms: int = Field(ge=0)
    end_ms: int = Field(ge=0)
    text: str

    @model_validator(mode="after")
    def validate_time_range(self) -> Self:
        if self.end_ms < self.start_ms:
            raise ValueError("end_ms must be >= start_ms")
        return self


class MediaProbeInfo(BaseModel):
    """Normalized FFprobe result used by validation."""

    container: str
    duration_seconds: float = Field(ge=0)
    width: int = Field(ge=0)
    height: int = Field(ge=0)
    has_video: bool
    has_audio: bool
    file_size_bytes: int = Field(ge=0)
    format_name: str = ""


class CheckpointRecord(BaseModel):
    """Persisted stage checkpoint with input hashes for idempotency."""

    stage: str
    input_hashes: dict[str, str]
    outputs: dict[str, str]
    created_at: str
    metadata: dict[str, object] = Field(default_factory=dict)


class PipelineResult(BaseModel):
    """Machine-readable result written after a successful pipeline run."""

    job_id: str
    status: str
    source_language: str
    target_language: str
    stages_completed: list[str]
    input_video: str
    work_dir: str
    extracted_audio: str
    transcript_path: str
    translated_path: str
    tts_manifest_path: str
    subtitles_path: str
    dubbed_audio_path: str
    output_video: str
    result_path: str
    segments: list[TimestampedSegment]
    probe: MediaProbeInfo
