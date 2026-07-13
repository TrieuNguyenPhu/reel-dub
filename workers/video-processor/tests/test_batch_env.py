"""Unit tests for Batch job environment parsing and key security."""

from __future__ import annotations

import pytest

from video_processor.batch_env import BatchJobEnv
from video_processor.exceptions import StorageError, ValidationError
from video_processor.security import assert_host_allowed, assert_input_key_allowed


def test_batch_env_parses_contract_variables() -> None:
    env = BatchJobEnv.from_environ(
        {
            "JOB_ID": "job-1",
            "USER_ID": "user-1",
            "INPUT_BUCKET": "media",
            "INPUT_KEY": "users/user-1/jobs/job-1/input/a.mp4",
            "JOB_TABLE": "jobs",
            "TARGET_LANGUAGE": "vi",
            "VOICE_ID": "female_standard",
            "SUBTITLE_STYLE": "default",
            "REWRITE_ENABLED": "true",
            "VI_TTS_ALLOWED_HOSTS": "tts.example.local,tts2.example.local",
            "MAX_DOWNLOAD_BYTES": "1024",
        }
    )
    assert env.job_id == "job-1"
    assert env.rewrite_enabled is True
    assert env.max_download_bytes == 1024
    assert env.tts_allowed_hosts == frozenset({"tts.example.local", "tts2.example.local"})


def test_batch_env_rejects_key_outside_prefix() -> None:
    with pytest.raises(StorageError, match="outside the expected"):
        BatchJobEnv.from_environ(
            {
                "JOB_ID": "job-1",
                "USER_ID": "user-1",
                "INPUT_BUCKET": "media",
                "INPUT_KEY": "users/other/jobs/job-1/input/a.mp4",
                "JOB_TABLE": "jobs",
                "TARGET_LANGUAGE": "vi",
                "VOICE_ID": "female_standard",
                "SUBTITLE_STYLE": "default",
            }
        )


def test_assert_input_key_rejects_traversal() -> None:
    with pytest.raises(StorageError):
        assert_input_key_allowed(
            key="users/user-1/jobs/job-1/../secret",
            user_id="user-1",
            job_id="job-1",
        )


def test_assert_host_allowed() -> None:
    assert assert_host_allowed("https://tts.example.local/v1", frozenset({"tts.example.local"}))
    with pytest.raises(ValidationError, match="allowlist"):
        assert_host_allowed("https://evil.example", frozenset({"tts.example.local"}))
