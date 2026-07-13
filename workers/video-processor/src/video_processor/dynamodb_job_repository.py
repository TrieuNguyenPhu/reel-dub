"""DynamoDB job repository with conditional status transitions."""

from __future__ import annotations

import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any, Protocol

from pydantic import BaseModel, Field

from video_processor.aws_clients import DynamoDbClient
from video_processor.aws_config import DynamoDbJobRepositoryConfig
from video_processor.aws_errors import aws_error_code, is_retryable_aws_error, safe_error_message
from video_processor.exceptions import ProviderError, RepositoryError
from video_processor.retry import retry_call
from video_processor.status import JobStatus


class JobRecord(BaseModel):
    """Domain job record independent of DynamoDB attribute maps."""

    job_id: str
    user_id: str
    status: JobStatus
    updated_at: str
    created_at: str = ""
    error_message: str | None = None
    output_object_key: str | None = None
    source_language: str | None = None
    target_language: str | None = None
    voice: str | None = None
    subtitle_style: str | None = None
    stage: str | None = None
    progress: int | None = None
    attempt: int | None = None
    attempt_interrupted_at: str | None = None
    output_duration_seconds: float | None = None
    output_size_bytes: int | None = None
    metadata: dict[str, str] = Field(default_factory=dict)


class JobStatusPatch(BaseModel):
    """Optional fields applied during a conditional status transition."""

    error_message: str | None = None
    output_object_key: str | None = None
    stage: str | None = None
    progress: int | None = None
    attempt_interrupted_at: str | None = None
    clear_interrupted: bool = False
    output_duration_seconds: float | None = None
    output_size_bytes: int | None = None


class JobRepository(Protocol):
    def get_job(self, job_id: str) -> JobRecord | None: ...

    def transition_status(
        self,
        job_id: str,
        *,
        from_status: JobStatus,
        to_status: JobStatus,
        patch: JobStatusPatch | None = None,
        error_message: str | None = None,
        output_object_key: str | None = None,
    ) -> JobRecord: ...

    def update_progress(
        self,
        job_id: str,
        *,
        stage: str,
        progress: int,
        expected_statuses: frozenset[JobStatus] | None = None,
    ) -> JobRecord: ...

    def mark_interrupted(
        self,
        job_id: str,
        *,
        stage: str | None,
        progress: int | None,
    ) -> JobRecord: ...


class DynamoDbJobRepository:
    """Persists job state in DynamoDB using conditional updates."""

    def __init__(
        self,
        *,
        dynamodb_client: DynamoDbClient,
        config: DynamoDbJobRepositoryConfig,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self._client = dynamodb_client
        self._config = config
        self._sleep = sleep
        self._clock = clock or (lambda: datetime.now(UTC))

    def get_job(self, job_id: str) -> JobRecord | None:
        def operation() -> dict[str, Any]:
            return self._client.get_item(
                TableName=self._config.table_name,
                Key={"jobId": {"S": job_id}},
                ConsistentRead=True,
            )

        try:
            response = retry_call(
                operation,
                is_retryable=is_retryable_aws_error,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="dynamodb get_job",
            )
        except ProviderError as exc:
            raise RepositoryError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            raise RepositoryError(safe_error_message(exc, context="dynamodb get_job")) from exc

        item = response.get("Item")
        if not item:
            return None
        return _job_from_item(item)

    def transition_status(
        self,
        job_id: str,
        *,
        from_status: JobStatus,
        to_status: JobStatus,
        patch: JobStatusPatch | None = None,
        error_message: str | None = None,
        output_object_key: str | None = None,
    ) -> JobRecord:
        if from_status == to_status:
            raise RepositoryError("from_status and to_status must differ")

        merged = patch or JobStatusPatch()
        if error_message is not None:
            merged = merged.model_copy(update={"error_message": error_message})
        if output_object_key is not None:
            merged = merged.model_copy(update={"output_object_key": output_object_key})

        now = self._clock().isoformat()
        update_parts = [
            "#status = :to_status",
            "updatedAt = :updated_at",
        ]
        names = {"#status": "status"}
        values: dict[str, dict[str, str]] = {
            ":to_status": {"S": to_status.value},
            ":updated_at": {"S": now},
            ":from_status": {"S": from_status.value},
        }
        remove_parts: list[str] = []

        if merged.error_message is not None:
            update_parts.append("errorMessage = :error_message")
            values[":error_message"] = {"S": merged.error_message}
        if merged.output_object_key is not None:
            update_parts.append("outputObjectKey = :output_object_key")
            values[":output_object_key"] = {"S": merged.output_object_key}
        if merged.stage is not None:
            update_parts.append("stage = :stage")
            values[":stage"] = {"S": merged.stage}
        if merged.progress is not None:
            update_parts.append("progress = :progress")
            values[":progress"] = {"N": str(merged.progress)}
        if merged.attempt_interrupted_at is not None:
            update_parts.append("attemptInterruptedAt = :interrupted_at")
            values[":interrupted_at"] = {"S": merged.attempt_interrupted_at}
        if merged.clear_interrupted:
            remove_parts.append("attemptInterruptedAt")
        if merged.output_duration_seconds is not None:
            update_parts.append("outputDurationSeconds = :output_duration")
            values[":output_duration"] = {"N": str(merged.output_duration_seconds)}
        if merged.output_size_bytes is not None:
            update_parts.append("outputSizeBytes = :output_size")
            values[":output_size"] = {"N": str(merged.output_size_bytes)}

        update_expression = "SET " + ", ".join(update_parts)
        if remove_parts:
            update_expression += " REMOVE " + ", ".join(remove_parts)

        def operation() -> dict[str, Any]:
            return self._client.update_item(
                TableName=self._config.table_name,
                Key={"jobId": {"S": job_id}},
                UpdateExpression=update_expression,
                ConditionExpression="attribute_exists(jobId) AND #status = :from_status",
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )

        try:
            response = retry_call(
                operation,
                is_retryable=_is_retryable_transition,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="dynamodb transition_status",
            )
        except Exception as exc:  # noqa: BLE001
            if aws_error_code(exc) == "ConditionalCheckFailedException":
                raise RepositoryError(
                    f"conditional status transition failed for job {job_id}: "
                    f"expected {from_status.value}"
                ) from exc
            if isinstance(exc, ProviderError):
                raise RepositoryError(str(exc)) from exc
            raise RepositoryError(
                safe_error_message(exc, context="dynamodb transition_status")
            ) from exc

        attributes = response.get("Attributes")
        if not isinstance(attributes, dict):
            raise RepositoryError("dynamodb transition returned no attributes")
        return _job_from_item(attributes)

    def update_progress(
        self,
        job_id: str,
        *,
        stage: str,
        progress: int,
        expected_statuses: frozenset[JobStatus] | None = None,
    ) -> JobRecord:
        statuses = expected_statuses or frozenset({JobStatus.VALIDATING, JobStatus.PROCESSING})
        now = self._clock().isoformat()
        names = {"#status": "status"}
        values: dict[str, dict[str, str]] = {
            ":updated_at": {"S": now},
            ":stage": {"S": stage},
            ":progress": {"N": str(progress)},
        }
        status_keys: list[str] = []
        for index, status in enumerate(sorted(statuses, key=lambda s: s.value)):
            key = f":status_{index}"
            status_keys.append(key)
            values[key] = {"S": status.value}

        def operation() -> dict[str, Any]:
            return self._client.update_item(
                TableName=self._config.table_name,
                Key={"jobId": {"S": job_id}},
                UpdateExpression=(
                    "SET updatedAt = :updated_at, stage = :stage, progress = :progress"
                ),
                ConditionExpression=(
                    f"attribute_exists(jobId) AND #status IN ({', '.join(status_keys)})"
                ),
                ExpressionAttributeNames=names,
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )

        try:
            response = retry_call(
                operation,
                is_retryable=_is_retryable_transition,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="dynamodb update_progress",
            )
        except Exception as exc:  # noqa: BLE001
            if aws_error_code(exc) == "ConditionalCheckFailedException":
                raise RepositoryError(
                    f"conditional progress update failed for job {job_id}"
                ) from exc
            if isinstance(exc, ProviderError):
                raise RepositoryError(str(exc)) from exc
            raise RepositoryError(
                safe_error_message(exc, context="dynamodb update_progress")
            ) from exc

        attributes = response.get("Attributes")
        if not isinstance(attributes, dict):
            raise RepositoryError("dynamodb update_progress returned no attributes")
        return _job_from_item(attributes)

    def mark_interrupted(
        self,
        job_id: str,
        *,
        stage: str | None,
        progress: int | None,
    ) -> JobRecord:
        now = self._clock().isoformat()
        update_parts = [
            "updatedAt = :updated_at",
            "attemptInterruptedAt = :interrupted_at",
        ]
        values: dict[str, dict[str, str]] = {
            ":updated_at": {"S": now},
            ":interrupted_at": {"S": now},
        }
        if stage is not None:
            update_parts.append("stage = :stage")
            values[":stage"] = {"S": stage}
        if progress is not None:
            update_parts.append("progress = :progress")
            values[":progress"] = {"N": str(progress)}

        def operation() -> dict[str, Any]:
            return self._client.update_item(
                TableName=self._config.table_name,
                Key={"jobId": {"S": job_id}},
                UpdateExpression="SET " + ", ".join(update_parts),
                ConditionExpression="attribute_exists(jobId)",
                ExpressionAttributeValues=values,
                ReturnValues="ALL_NEW",
            )

        try:
            response = retry_call(
                operation,
                is_retryable=is_retryable_aws_error,
                max_attempts=self._config.retry.max_attempts,
                base_seconds=self._config.retry.base_seconds,
                max_seconds=self._config.retry.max_seconds,
                jitter_ratio=self._config.retry.jitter_ratio,
                sleep=self._sleep,
                operation_name="dynamodb mark_interrupted",
            )
        except ProviderError as exc:
            raise RepositoryError(str(exc)) from exc
        except Exception as exc:  # noqa: BLE001
            raise RepositoryError(
                safe_error_message(exc, context="dynamodb mark_interrupted")
            ) from exc

        attributes = response.get("Attributes")
        if not isinstance(attributes, dict):
            raise RepositoryError("dynamodb mark_interrupted returned no attributes")
        return _job_from_item(attributes)


def _job_from_item(item: dict[str, Any]) -> JobRecord:
    def s(key: str, default: str = "") -> str:
        node = item.get(key)
        if isinstance(node, dict) and "S" in node:
            return str(node["S"])
        return default

    def n_int(key: str) -> int | None:
        node = item.get(key)
        if isinstance(node, dict) and "N" in node:
            return int(str(node["N"]))
        return None

    def n_float(key: str) -> float | None:
        node = item.get(key)
        if isinstance(node, dict) and "N" in node:
            return float(str(node["N"]))
        return None

    status_raw = s("status")
    try:
        status = JobStatus(status_raw)
    except ValueError as exc:
        raise RepositoryError(f"invalid job status in repository: {status_raw}") from exc

    return JobRecord(
        job_id=s("jobId"),
        user_id=s("userId"),
        status=status,
        updated_at=s("updatedAt"),
        created_at=s("createdAt"),
        error_message=s("errorMessage") or None,
        output_object_key=s("outputObjectKey") or None,
        source_language=s("sourceLanguage") or None,
        target_language=s("targetLanguage") or None,
        voice=s("voice") or None,
        subtitle_style=s("subtitleStyle") or None,
        stage=s("stage") or None,
        progress=n_int("progress"),
        attempt=n_int("attempt"),
        attempt_interrupted_at=s("attemptInterruptedAt") or None,
        output_duration_seconds=n_float("outputDurationSeconds"),
        output_size_bytes=n_int("outputSizeBytes"),
    )


def _is_retryable_transition(exc: BaseException) -> bool:
    if aws_error_code(exc) == "ConditionalCheckFailedException":
        return False
    return is_retryable_aws_error(exc)
