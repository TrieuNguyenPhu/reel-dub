"""Contract tests for S3ArtifactStore."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from fake_aws import FakeClientError
from video_processor.aws_config import RetryConfig, S3ArtifactStoreConfig
from video_processor.exceptions import StorageError
from video_processor.s3_artifact_store import S3ArtifactStore


class FakeS3:
    def __init__(self) -> None:
        self.objects: dict[tuple[str, str], bytes] = {}
        self.upload_calls = 0

    def upload_file(
        self,
        Filename: str,
        Bucket: str,
        Key: str,
        ExtraArgs: dict[str, Any] | None = None,
    ) -> None:
        self.upload_calls += 1
        if self.upload_calls == 1:
            raise FakeClientError("SlowDown")
        self.objects[(Bucket, Key)] = Path(Filename).read_bytes()

    def download_file(self, Bucket: str, Key: str, Filename: str) -> None:
        Path(Filename).write_bytes(self.objects[(Bucket, Key)])

    def put_object(self, **kwargs: Any) -> dict[str, Any]:
        return {}

    def get_object(self, **kwargs: Any) -> dict[str, Any]:
        return {}


def test_s3_keys_are_scoped_under_user_job(tmp_path: Path) -> None:
    local = tmp_path / "out.mp4"
    local.write_bytes(b"mp4")
    store = S3ArtifactStore(
        s3_client=FakeS3(),
        config=S3ArtifactStoreConfig(
            bucket="media",
            region="ap-southeast-1",
            retry=RetryConfig(max_attempts=3, base_seconds=0.01, max_seconds=0.02),
        ),
        sleep=lambda _d: None,
    )
    key = store.put_file(
        user_id="userA",
        job_id="jobB",
        name="output/dubbed.mp4",
        local_path=local,
    )
    assert key == "users/userA/jobs/jobB/output/dubbed.mp4"


def test_s3_rejects_path_traversal_ids() -> None:
    store = S3ArtifactStore(
        s3_client=FakeS3(),
        config=S3ArtifactStoreConfig(bucket="media", region="us-east-1"),
    )
    with pytest.raises(StorageError):
        store.build_key(user_id="../evil", job_id="j", name="x")


def test_s3_get_refuses_non_user_prefix(tmp_path: Path) -> None:
    store = S3ArtifactStore(
        s3_client=FakeS3(),
        config=S3ArtifactStoreConfig(bucket="media", region="us-east-1"),
    )
    with pytest.raises(StorageError, match="users/"):
        store.get_file(key="other/key", destination=tmp_path / "x")
