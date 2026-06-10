import pytest

from video_processor.config import PipelineLimits
from video_processor.exceptions import ValidationError
from video_processor.models import MediaProbeInfo
from video_processor.validation import check_probe_constraints


def _valid_probe(**overrides: object) -> MediaProbeInfo:
    payload: dict[str, object] = {
        "container": "mp4",
        "duration_seconds": 12.5,
        "width": 1280,
        "height": 720,
        "has_video": True,
        "has_audio": True,
        "file_size_bytes": 1_000_000,
        "format_name": "mov,mp4,m4a,3gp,3g2,mj2",
    }
    payload.update(overrides)
    return MediaProbeInfo.model_validate(payload)


def test_valid_probe_passes() -> None:
    check_probe_constraints(_valid_probe(), PipelineLimits())


def test_rejects_unsupported_container() -> None:
    with pytest.raises(ValidationError, match="unsupported container"):
        check_probe_constraints(_valid_probe(container="avi"), PipelineLimits())


def test_rejects_missing_streams() -> None:
    with pytest.raises(ValidationError, match="missing video stream"):
        check_probe_constraints(_valid_probe(has_video=False), PipelineLimits())
    with pytest.raises(ValidationError, match="missing audio stream"):
        check_probe_constraints(_valid_probe(has_audio=False), PipelineLimits())


def test_rejects_excessive_duration() -> None:
    limits = PipelineLimits(max_duration_seconds=10.0)
    with pytest.raises(ValidationError, match="duration"):
        check_probe_constraints(_valid_probe(duration_seconds=11.0), limits)


def test_rejects_excessive_resolution() -> None:
    limits = PipelineLimits(max_width=1280, max_height=720)
    with pytest.raises(ValidationError, match="resolution"):
        check_probe_constraints(_valid_probe(width=1920, height=1080), limits)


def test_rejects_excessive_file_size() -> None:
    limits = PipelineLimits(max_file_size_bytes=1000)
    with pytest.raises(ValidationError, match="file size"):
        check_probe_constraints(_valid_probe(file_size_bytes=1001), limits)
