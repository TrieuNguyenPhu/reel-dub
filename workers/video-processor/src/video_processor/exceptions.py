"""Typed domain exceptions for the video processor."""

from __future__ import annotations


class VideoProcessorError(Exception):
    """Base error for the video processor domain."""


class MediaToolError(VideoProcessorError):
    """FFmpeg or FFprobe failed, timed out, or returned invalid output."""


class ValidationError(VideoProcessorError):
    """Input media failed validation constraints."""


class CheckpointError(VideoProcessorError):
    """Checkpoint metadata is missing, corrupt, or inconsistent."""


class ProviderError(VideoProcessorError):
    """ASR, translation, or TTS provider failure."""


class StorageError(VideoProcessorError):
    """Object storage operation failure."""


class RepositoryError(VideoProcessorError):
    """Job repository / state transition failure."""


class PipelineError(VideoProcessorError):
    """Pipeline orchestration failure."""


class JobInterrupted(VideoProcessorError):
    """Worker received SIGTERM / Spot interruption and saved recoverable state."""


class ConfigurationError(VideoProcessorError):
    """Invalid Batch environment or worker configuration."""
