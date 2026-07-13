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

    def head_object(self, **kwargs: Any) -> dict[str, Any]:
        key = (kwargs["Bucket"], kwargs["Key"])
        data = self.objects[key]
        return {"ContentLength": len(data)}

    def list_objects_v2(self, **kwargs: Any) -> dict[str, Any]:
        prefix = str(kwargs.get("Prefix", ""))
        bucket = kwargs["Bucket"]
        contents = [
            {"Key": key, "Size": len(data)}
            for (b, key), data in self.objects.items()
            if b == bucket and key.startswith(prefix)
        ]
        return {"Contents": contents, "IsTruncated": False}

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


def test_s3_get_enforces_size_limit(tmp_path: Path) -> None:
    store = S3ArtifactStore(
        s3_client=FakeS3(),
        config=S3ArtifactStoreConfig(
            bucket="media",
            region="us-east-1",
            retry=RetryConfig(max_attempts=2, base_seconds=0.01, max_seconds=0.02),
        ),
        sleep=lambda _d: None,
    )
    key = "users/u/jobs/j/input/a.mp4"
    store._s3.objects[("media", key)] = b"0123456789"  # noqa: SLF001
    with pytest.raises(StorageError, match="size limit"):
        store.get_file(key=key, destination=tmp_path / "out.bin", max_bytes=4)


def test_s3_put_rejects_oversized_local_artifact(tmp_path: Path) -> None:
    local = tmp_path / "big.bin"
    local.write_bytes(b"0123456789")
    store = S3ArtifactStore(
        s3_client=FakeS3(),
        config=S3ArtifactStoreConfig(bucket="media", region="us-east-1"),
    )
    with pytest.raises(StorageError, match="size limit"):
        store.put_file(
            user_id="u",
            job_id="j",
            name="work/big.bin",
            local_path=local,
            max_bytes=4,
        )
