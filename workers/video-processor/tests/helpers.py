"""Shared test helpers (kept out of conftest to allow normal imports)."""

from __future__ import annotations

import shutil

import pytest

from video_processor.config import MediaToolConfig


def ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


requires_ffmpeg = pytest.mark.skipif(
    not ffmpeg_available(),
    reason="ffmpeg and ffprobe must be on PATH",
)


def media_config() -> MediaToolConfig:
    return MediaToolConfig(
        ffmpeg_path=shutil.which("ffmpeg") or "ffmpeg",
        ffprobe_path=shutil.which("ffprobe") or "ffprobe",
        timeout_seconds=120.0,
    )
