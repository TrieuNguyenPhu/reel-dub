from video_processor.main import probe_command
from video_processor.status import JobStatus, is_terminal_status


def test_job_status_values() -> None:
    assert JobStatus.PENDING == "PENDING"
    assert JobStatus.PROCESSING == "PROCESSING"


def test_terminal_status_detection() -> None:
    assert is_terminal_status(JobStatus.COMPLETED) is True
    assert is_terminal_status(JobStatus.FAILED) is True
    assert is_terminal_status(JobStatus.QUEUED) is False


def test_probe_command_includes_ffprobe() -> None:
    cmd = probe_command("/tmp/sample.mp4")
    assert cmd[0] == "ffprobe"
    assert "/tmp/sample.mp4" in cmd
    assert "shell" not in cmd
