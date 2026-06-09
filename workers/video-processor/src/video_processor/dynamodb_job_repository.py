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
    metadata: dict[str, str] = Field(default_factory=dict)


class JobRepository(Protocol):
    def get_job(self, job_id: str) -> JobRecord | None: ...

    def transition_status(
        self,
        job_id: str,
        *,
        from_status: JobStatus,
        to_status: JobStatus,
        error_message: str | None = None,
        output_object_key: str | None = None,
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
        error_message: str | None = None,
        output_object_key: str | None = None,
    ) -> JobRecord:
        if from_status == to_status:
            raise RepositoryError("from_status and to_status must differ")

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
        if error_message is not None:
            update_parts.append("errorMessage = :error_message")
            values[":error_message"] = {"S": error_message}
        if output_object_key is not None:
            update_parts.append("outputObjectKey = :output_object_key")
            values[":output_object_key"] = {"S": output_object_key}

        def operation() -> dict[str, Any]:
            return self._client.update_item(
                TableName=self._config.table_name,
                Key={"jobId": {"S": job_id}},
                UpdateExpression="SET " + ", ".join(update_parts),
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


def _job_from_item(item: dict[str, Any]) -> JobRecord:
    def s(key: str, default: str = "") -> str:
        node = item.get(key)
        if isinstance(node, dict) and "S" in node:
            return str(node["S"])
        return default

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
    )


def _is_retryable_transition(exc: BaseException) -> bool:
    if aws_error_code(exc) == "ConditionalCheckFailedException":
        return False
    return is_retryable_aws_error(exc)
