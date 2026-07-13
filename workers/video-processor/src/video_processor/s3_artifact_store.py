"""S3-backed artifact store with job-scoped object keys."""

from __future__ import annotations

import time
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from video_processor.aws_clients import S3Client
from video_processor.aws_config import S3ArtifactStoreConfig
from video_processor.aws_errors import (
    content_type_for_suffix,
    is_retryable_aws_error,
    safe_error_message,
)
from video_processor.exceptions import StorageError
from video_processor.retry import retry_call


class ArtifactStore(Protocol):
    def build_key(self, *, user_id: str, job_id: str, name: str) -> str: ...

    def put_file(
        self,
        *,
        user_id: str,
        job_id: str,
        name: str,
        local_path: Path,
        content_type: str | None = None,
    ) -> str: ...

    def get_file(self, *, key: str, destination: Path) -> Path: ...


class S3ArtifactStore:
    """Stores job artifacts under users/{userId}/jobs/{jobId}/..."""

    def __init__(
        self,
        *,
        s3_client: S3Client,
        config: S3ArtifactStoreConfig,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._s3 = s3_client
        self._config = config
        self._sleep = sleep

    def build_key(self, *, user_id: str, job_id: str, name: str) -> str:
        user = _require_token(user_id, field="user_id")
        job = _require_token(job_id, field="job_id")
        artifact = name.lstrip("/")
        if not artifact or ".." in artifact.split("/"):
            raise StorageError("invalid artifact name")
        return f"users/{user}/jobs/{job}/{artifact}"

    def put_file(
        self,
        *,
        user_id: str,
        job_id: str,
        name: str,
        local_path: Path,
        content_type: str | None = None,
    ) -> str:
        if not local_path.exists():
            raise StorageError(f"local artifact missing: {local_path.name}")
        key = self.build_key(user_id=user_id, job_id=job_id, name=name)
        extra = {
            "ContentType": content_type or content_type_for_suffix(local_path.suffix),
        }

        def operation() -> None:
            self._s3.upload_file(
                str(local_path),
                self._config.bucket,
                key,
                ExtraArgs=extra,
            )

        try:
            retry_call(
                operation,
                is_retryable=is_retryable_aws_error,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="s3 put_file",
            )
        except Exception as exc:  # noqa: BLE001
            raise StorageError(safe_error_message(exc, context="s3 put_file")) from exc
        return key

    def get_file(self, *, key: str, destination: Path) -> Path:
        if not key.startswith("users/"):
            raise StorageError("refusing to fetch object outside users/ prefix")
        destination.parent.mkdir(parents=True, exist_ok=True)

        def operation() -> None:
            self._s3.download_file(self._config.bucket, key, str(destination))

        try:
            retry_call(
                operation,
                is_retryable=is_retryable_aws_error,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="s3 get_file",
            )
        except Exception as exc:  # noqa: BLE001
            raise StorageError(safe_error_message(exc, context="s3 get_file")) from exc
        return destination


def _require_token(value: str, *, field: str) -> str:
    cleaned = value.strip()
    if not cleaned or "/" in cleaned or ".." in cleaned:
        raise StorageError(f"invalid {field}")
    return cleaned
