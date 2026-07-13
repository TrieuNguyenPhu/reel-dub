"""Input media validation against configured limits."""

from __future__ import annotations

from pathlib import Path

from video_processor.config import PipelineConfig, PipelineLimits
from video_processor.exceptions import ValidationError
from video_processor.media import probe_media
from video_processor.models import MediaProbeInfo


def check_probe_constraints(probe: MediaProbeInfo, limits: PipelineLimits) -> None:
    """Raise ValidationError when probe data violates configured limits."""
    errors: list[str] = []

    if probe.container not in limits.supported_containers:
        errors.append(
            f"unsupported container '{probe.container}' "
            f"(allowed: {sorted(limits.supported_containers)})"
        )
    if not probe.has_video:
        errors.append("missing video stream")
    if not probe.has_audio:
        errors.append("missing audio stream")
    if probe.duration_seconds > limits.max_duration_seconds:
        errors.append(
            f"duration {probe.duration_seconds:.2f}s exceeds max {limits.max_duration_seconds:.2f}s"
        )
    if probe.width > limits.max_width or probe.height > limits.max_height:
        errors.append(
            f"resolution {probe.width}x{probe.height} exceeds max "
            f"{limits.max_width}x{limits.max_height}"
        )
    if probe.file_size_bytes > limits.max_file_size_bytes:
        errors.append(
            f"file size {probe.file_size_bytes} bytes exceeds max "
            f"{limits.max_file_size_bytes} bytes"
        )

    if errors:
        raise ValidationError("; ".join(errors))


def validate_media(path: Path, config: PipelineConfig) -> MediaProbeInfo:
    """
    Probe and validate a local video file.

    Checks supported container, presence of video+audio streams, max duration,
    max resolution, and max file size.
    """
    if not path.exists():
        raise ValidationError(f"input video not found: {path}")
    if not path.is_file():
        raise ValidationError(f"input path is not a file: {path}")

    probe = probe_media(path, config.media)
    check_probe_constraints(probe, config.limits)
    return probe
