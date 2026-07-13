from video_processor.main import probe_command
from video_processor.status import (
    FAILED_STATUSES,
    RESUMABLE_STATUSES,
    JobStatus,
    is_failed_status,
    is_terminal_status,
)


def test_job_status_values() -> None:
    assert JobStatus.PENDING == "PENDING"
    assert JobStatus.VALIDATING == "VALIDATING"
    assert JobStatus.PROCESSING == "PROCESSING"
    assert JobStatus.FAILED_TTS == "FAILED_TTS"


def test_terminal_status_detection() -> None:
    assert is_terminal_status(JobStatus.COMPLETED) is True
    assert is_terminal_status(JobStatus.FAILED) is True
    assert is_terminal_status(JobStatus.FAILED_INTERNAL) is True
    assert is_terminal_status(JobStatus.QUEUED) is False
    assert is_terminal_status(JobStatus.VALIDATING) is False


def test_failed_and_resumable_helpers() -> None:
    assert is_failed_status(JobStatus.FAILED_DOWNLOAD) is True
    assert is_failed_status(JobStatus.PROCESSING) is False
    assert JobStatus.FAILED_RENDER in FAILED_STATUSES
    assert JobStatus.QUEUED in RESUMABLE_STATUSES
    assert JobStatus.VALIDATING in RESUMABLE_STATUSES
    assert JobStatus.PROCESSING in RESUMABLE_STATUSES


def test_probe_command_includes_ffprobe() -> None:
    cmd = probe_command("/tmp/sample.mp4")
    assert cmd[0] == "ffprobe"
    assert "/tmp/sample.mp4" in cmd
    assert "shell" not in cmd
