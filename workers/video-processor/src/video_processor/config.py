"""Pydantic configuration for the local localization pipeline."""

from __future__ import annotations

from pydantic import BaseModel, Field


class PipelineLimits(BaseModel):
    """Hard limits applied during media validation."""

    max_duration_seconds: float = Field(default=600.0, gt=0)
    max_width: int = Field(default=1920, gt=0)
    max_height: int = Field(default=1080, gt=0)
    max_file_size_bytes: int = Field(default=500 * 1024 * 1024, gt=0)
    supported_containers: frozenset[str] = frozenset({"mp4", "mov", "mkv", "webm"})


class MediaToolConfig(BaseModel):
    """External media tool paths and execution safeguards."""

    ffmpeg_path: str = "ffmpeg"
    ffprobe_path: str = "ffprobe"
    timeout_seconds: float = Field(default=300.0, gt=0)
    max_stderr_bytes: int = Field(default=64 * 1024, gt=0)


class PipelineConfig(BaseModel):
    """Top-level pipeline configuration."""

    limits: PipelineLimits = Field(default_factory=PipelineLimits)
    media: MediaToolConfig = Field(default_factory=MediaToolConfig)
    source_language: str = "en"
    target_language: str = "vi"
    voice_id: str = "female_standard"
    subtitle_style: str = "default"
    rewrite_enabled: bool = False
