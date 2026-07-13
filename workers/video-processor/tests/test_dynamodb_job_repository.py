"""Contract tests for DynamoDbJobRepository."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

import pytest

from fake_aws import FakeClientError
from video_processor.aws_config import DynamoDbJobRepositoryConfig, RetryConfig
from video_processor.dynamodb_job_repository import DynamoDbJobRepository
from video_processor.exceptions import RepositoryError
from video_processor.status import JobStatus


class FakeDynamo:
    def __init__(self) -> None:
        self.items: dict[str, dict[str, Any]] = {
            "job-1": {
                "jobId": {"S": "job-1"},
                "userId": {"S": "user-1"},
                "status": {"S": "QUEUED"},
                "createdAt": {"S": "2020-01-01T00:00:00+00:00"},
                "updatedAt": {"S": "2020-01-01T00:00:00+00:00"},
            }
        }
        self.update_calls: list[dict[str, Any]] = []

    def get_item(self, **kwargs: Any) -> dict[str, Any]:
        job_id = kwargs["Key"]["jobId"]["S"]
        item = self.items.get(job_id)
        return {"Item": item} if item else {}

    def put_item(self, **kwargs: Any) -> dict[str, Any]:
        return {}

    def update_item(self, **kwargs: Any) -> dict[str, Any]:
        self.update_calls.append(kwargs)
        job_id = kwargs["Key"]["jobId"]["S"]
        item = self.items.get(job_id)
        if item is None:
            raise FakeClientError("ConditionalCheckFailedException")
        expected = kwargs["ExpressionAttributeValues"][":from_status"]["S"]
        if item["status"]["S"] != expected:
            raise FakeClientError("ConditionalCheckFailedException")
        item = dict(item)
        item["status"] = kwargs["ExpressionAttributeValues"][":to_status"]
        item["updatedAt"] = kwargs["ExpressionAttributeValues"][":updated_at"]
        if ":error_message" in kwargs["ExpressionAttributeValues"]:
            item["errorMessage"] = kwargs["ExpressionAttributeValues"][":error_message"]
        if ":output_object_key" in kwargs["ExpressionAttributeValues"]:
            item["outputObjectKey"] = kwargs["ExpressionAttributeValues"][":output_object_key"]
        if ":stage" in kwargs["ExpressionAttributeValues"]:
            item["stage"] = kwargs["ExpressionAttributeValues"][":stage"]
        if ":progress" in kwargs["ExpressionAttributeValues"]:
            item["progress"] = kwargs["ExpressionAttributeValues"][":progress"]
        if ":interrupted_at" in kwargs["ExpressionAttributeValues"]:
            item["attemptInterruptedAt"] = kwargs["ExpressionAttributeValues"][":interrupted_at"]
        self.items[job_id] = item
        return {"Attributes": item}


def test_conditional_transition_succeeds() -> None:
    client = FakeDynamo()
    repo = DynamoDbJobRepository(
        dynamodb_client=client,
        config=DynamoDbJobRepositoryConfig(
            table_name="jobs",
            region="ap-southeast-1",
            retry=RetryConfig(max_attempts=2, base_seconds=0.01, max_seconds=0.02),
        ),
        sleep=lambda _d: None,
        clock=lambda: datetime(2024, 1, 2, tzinfo=UTC),
    )
    record = repo.transition_status(
        "job-1",
        from_status=JobStatus.QUEUED,
        to_status=JobStatus.PROCESSING,
    )
    assert record.status == JobStatus.PROCESSING
    call = client.update_calls[0]
    assert "attribute_exists(jobId) AND #status = :from_status" in call["ConditionExpression"]
    assert call["ExpressionAttributeValues"][":from_status"]["S"] == "QUEUED"
    assert call["ExpressionAttributeValues"][":to_status"]["S"] == "PROCESSING"


def test_conditional_transition_rejects_wrong_status() -> None:
    client = FakeDynamo()
    repo = DynamoDbJobRepository(
        dynamodb_client=client,
        config=DynamoDbJobRepositoryConfig(
            table_name="jobs",
            region="ap-southeast-1",
            retry=RetryConfig(max_attempts=2, base_seconds=0.01, max_seconds=0.02),
        ),
        sleep=lambda _d: None,
    )
    with pytest.raises(RepositoryError, match="conditional status transition failed"):
        repo.transition_status(
            "job-1",
            from_status=JobStatus.PENDING,
            to_status=JobStatus.PROCESSING,
        )


def test_get_job_returns_domain_model() -> None:
    repo = DynamoDbJobRepository(
        dynamodb_client=FakeDynamo(),
        config=DynamoDbJobRepositoryConfig(table_name="jobs", region="us-east-1"),
    )
    job = repo.get_job("job-1")
    assert job is not None
    assert job.job_id == "job-1"
    assert job.status == JobStatus.QUEUED
    assert repo.get_job("missing") is None
