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
from video_processor.security import assert_input_key_allowed, job_prefix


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
        max_bytes: int | None = None,
    ) -> str: ...

    def get_file(
        self,
        *,
        key: str,
        destination: Path,
        bucket: str | None = None,
        max_bytes: int | None = None,
        expected_user_id: str | None = None,
        expected_job_id: str | None = None,
    ) -> Path: ...

    def sync_prefix_to_local(
        self,
        *,
        user_id: str,
        job_id: str,
        prefix_name: str,
        local_dir: Path,
        max_total_bytes: int | None = None,
    ) -> int: ...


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
        prefix = job_prefix(user_id=user_id, job_id=job_id)
        artifact = name.lstrip("/")
        if not artifact or ".." in artifact.split("/"):
            raise StorageError("invalid artifact name")
        return f"{prefix}{artifact}"

    def put_file(
        self,
        *,
        user_id: str,
        job_id: str,
        name: str,
        local_path: Path,
        content_type: str | None = None,
        max_bytes: int | None = None,
    ) -> str:
        if not local_path.exists():
            raise StorageError(f"local artifact missing: {local_path.name}")
        size = local_path.stat().st_size
        if max_bytes is not None and size > max_bytes:
            raise StorageError("generated artifact exceeds configured size limit")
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

    def get_file(
        self,
        *,
        key: str,
        destination: Path,
        bucket: str | None = None,
        max_bytes: int | None = None,
        expected_user_id: str | None = None,
        expected_job_id: str | None = None,
    ) -> Path:
        if expected_user_id is not None and expected_job_id is not None:
            assert_input_key_allowed(
                key=key,
                user_id=expected_user_id,
                job_id=expected_job_id,
            )
        elif not key.startswith("users/"):
            raise StorageError("refusing to fetch object outside users/ prefix")

        target_bucket = bucket or self._config.bucket
        if max_bytes is not None:
            self._assert_object_size(bucket=target_bucket, key=key, max_bytes=max_bytes)

        destination.parent.mkdir(parents=True, exist_ok=True)

        def operation() -> None:
            self._s3.download_file(target_bucket, key, str(destination))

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

        if max_bytes is not None and destination.stat().st_size > max_bytes:
            destination.unlink(missing_ok=True)
            raise StorageError("downloaded object exceeds configured size limit")
        return destination

    def sync_prefix_to_local(
        self,
        *,
        user_id: str,
        job_id: str,
        prefix_name: str,
        local_dir: Path,
        max_total_bytes: int | None = None,
    ) -> int:
        """Download objects under a job-relative prefix into local_dir. Returns byte count."""
        prefix = self.build_key(user_id=user_id, job_id=job_id, name=prefix_name.rstrip("/") + "/")
        local_dir.mkdir(parents=True, exist_ok=True)
        downloaded = 0
        continuation: str | None = None

        while True:
            kwargs: dict[str, object] = {
                "Bucket": self._config.bucket,
                "Prefix": prefix,
            }
            if continuation:
                kwargs["ContinuationToken"] = continuation

            def operation(params: dict[str, object] = kwargs) -> dict[str, object]:
                return self._s3.list_objects_v2(**params)

            try:
                response = retry_call(
                    operation,
                    is_retryable=is_retryable_aws_error,
                    max_attempts=self._config.retry.max_attempts,
                    base_seconds=self._config.retry.base_seconds,
                    max_seconds=self._config.retry.max_seconds,
                    jitter_ratio=self._config.retry.jitter_ratio,
                    sleep=self._sleep,
                    operation_name="s3 list_objects",
                )
            except Exception as exc:  # noqa: BLE001
                raise StorageError(safe_error_message(exc, context="s3 list_objects")) from exc

            contents = response.get("Contents")
            entries = contents if isinstance(contents, list) else []
            for entry in entries:
                if not isinstance(entry, dict):
                    continue
                key = str(entry.get("Key", ""))
                if not key or key.endswith("/"):
                    continue
                size = int(entry.get("Size") or 0)
                downloaded += size
                if max_total_bytes is not None and downloaded > max_total_bytes:
                    raise StorageError("checkpoint restore exceeds configured size limit")
                relative = key[len(prefix) :]
                destination = local_dir / relative
                self.get_file(
                    key=key,
                    destination=destination,
                    expected_user_id=user_id,
                    expected_job_id=job_id,
                    max_bytes=max_total_bytes,
                )

            if not response.get("IsTruncated"):
                break
            token = response.get("NextContinuationToken")
            if not isinstance(token, str) or not token:
                break
            continuation = token

        return downloaded

    def _assert_object_size(self, *, bucket: str, key: str, max_bytes: int) -> None:
        def operation() -> dict[str, object]:
            return self._s3.head_object(Bucket=bucket, Key=key)

        try:
            response = retry_call(
                operation,
                is_retryable=is_retryable_aws_error,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="s3 head_object",
            )
        except Exception as exc:  # noqa: BLE001
            raise StorageError(safe_error_message(exc, context="s3 head_object")) from exc

        length = response.get("ContentLength")
        if isinstance(length, int) and length > max_bytes:
            raise StorageError("remote object exceeds configured size limit")
