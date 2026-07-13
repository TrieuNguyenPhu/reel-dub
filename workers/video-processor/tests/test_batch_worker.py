"""Unit and integration-style tests for the AWS Batch worker orchestrator."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest

from helpers import media_config, requires_ffmpeg
from video_processor.batch_env import BatchJobEnv
from video_processor.batch_worker import BatchWorkerDeps, run_batch_job
from video_processor.config import PipelineConfig
from video_processor.dynamodb_job_repository import JobRecord, JobStatusPatch
from video_processor.exceptions import JobInterrupted, ProviderError, RepositoryError, StorageError
from video_processor.media import create_synthetic_video
from video_processor.status import JobStatus


@dataclass
class FakeJobs:
    items: dict[str, JobRecord]
    transitions: list[tuple[JobStatus, JobStatus]] = field(default_factory=list)
    progress_updates: list[tuple[str, int]] = field(default_factory=list)
    interrupted: list[dict[str, Any]] = field(default_factory=list)

    def get_job(self, job_id: str) -> JobRecord | None:
        return self.items.get(job_id)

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
        job = self.items[job_id]
        if job.status != from_status:
            raise RepositoryError("conditional failed")
        self.transitions.append((from_status, to_status))
        updates: dict[str, Any] = {
            "status": to_status,
            "updated_at": datetime.now(UTC).isoformat(),
        }
        merged = patch or JobStatusPatch()
        if error_message is not None:
            updates["error_message"] = error_message
        if output_object_key is not None:
            updates["output_object_key"] = output_object_key
        if merged.error_message is not None:
            updates["error_message"] = merged.error_message
        if merged.output_object_key is not None:
            updates["output_object_key"] = merged.output_object_key
        if merged.stage is not None:
            updates["stage"] = merged.stage
        if merged.progress is not None:
            updates["progress"] = merged.progress
        if merged.attempt_interrupted_at is not None:
            updates["attempt_interrupted_at"] = merged.attempt_interrupted_at
        if merged.clear_interrupted:
            updates["attempt_interrupted_at"] = None
        if merged.output_duration_seconds is not None:
            updates["output_duration_seconds"] = merged.output_duration_seconds
        if merged.output_size_bytes is not None:
            updates["output_size_bytes"] = merged.output_size_bytes
        job = job.model_copy(update=updates)
        self.items[job_id] = job
        return job

    def update_progress(
        self,
        job_id: str,
        *,
        stage: str,
        progress: int,
        expected_statuses: frozenset[JobStatus] | None = None,
    ) -> JobRecord:
        del expected_statuses
        self.progress_updates.append((stage, progress))
        job = self.items[job_id].model_copy(
            update={
                "stage": stage,
                "progress": progress,
                "updated_at": datetime.now(UTC).isoformat(),
            }
        )
        self.items[job_id] = job
        return job

    def mark_interrupted(
        self,
        job_id: str,
        *,
        stage: str | None,
        progress: int | None,
    ) -> JobRecord:
        self.interrupted.append({"stage": stage, "progress": progress})
        job = self.items[job_id].model_copy(
            update={
                "attempt_interrupted_at": datetime.now(UTC).isoformat(),
                "stage": stage,
                "progress": progress,
            }
        )
        self.items[job_id] = job
        return job


@dataclass
class FakeArtifacts:
    objects: dict[str, bytes] = field(default_factory=dict)
    puts: list[str] = field(default_factory=list)

    def build_key(self, *, user_id: str, job_id: str, name: str) -> str:
        return f"users/{user_id}/jobs/{job_id}/{name.lstrip('/')}"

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
        del content_type
        size = local_path.stat().st_size
        if max_bytes is not None and size > max_bytes:
            raise StorageError("generated artifact exceeds configured size limit")
        key = self.build_key(user_id=user_id, job_id=job_id, name=name)
        self.objects[key] = local_path.read_bytes()
        self.puts.append(key)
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
        del bucket, expected_user_id, expected_job_id
        if key not in self.objects:
            raise StorageError("missing object")
        data = self.objects[key]
        if max_bytes is not None and len(data) > max_bytes:
            raise StorageError("remote object exceeds configured size limit")
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_bytes(data)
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
        del max_total_bytes
        prefix = self.build_key(user_id=user_id, job_id=job_id, name=prefix_name.rstrip("/") + "/")
        total = 0
        for key, data in self.objects.items():
            if not key.startswith(prefix):
                continue
            rel = key[len(prefix) :]
            path = local_dir / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(data)
            total += len(data)
        return total


class BoomAsr:
    def transcribe(self, audio_path: Path, *, language: str) -> list[Any]:
        del audio_path, language
        raise ProviderError("asr boom")


class InterruptingAsr:
    def transcribe(self, audio_path: Path, *, language: str) -> list[Any]:
        del audio_path, language
        raise JobInterrupted("simulated SIGTERM")


def _env_for(tmp_path: Path, *, job_id: str = "job-1", user_id: str = "user-1") -> BatchJobEnv:
    return BatchJobEnv(
        job_id=job_id,
        user_id=user_id,
        input_bucket="media",
        input_key=f"users/{user_id}/jobs/{job_id}/input/clip.mp4",
        job_table="jobs",
        target_language="vi",
        voice_id="female_standard",
        subtitle_style="default",
        rewrite_enabled=False,
        work_root=tmp_path / "work-root",
        max_download_bytes=10 * 1024 * 1024,
        max_artifact_bytes=10 * 1024 * 1024,
    )


def _queued_job(*, job_id: str = "job-1", user_id: str = "user-1") -> JobRecord:
    return JobRecord(
        job_id=job_id,
        user_id=user_id,
        status=JobStatus.QUEUED,
        updated_at="2024-01-01T00:00:00+00:00",
        created_at="2024-01-01T00:00:00+00:00",
        source_language="en",
        target_language="vi",
        voice="female_standard",
        subtitle_style="default",
    )


@requires_ffmpeg
@pytest.mark.integration
def test_batch_worker_happy_path(tmp_path: Path) -> None:
    media = media_config()
    video = create_synthetic_video(
        tmp_path / "src.mp4",
        duration_seconds=1.0,
        width=320,
        height=240,
        media=media,
    )
    env = _env_for(tmp_path)
    artifacts = FakeArtifacts()
    artifacts.objects[env.input_key] = video.read_bytes()
    jobs = FakeJobs(items={env.job_id: _queued_job()})

    code = run_batch_job(
        BatchWorkerDeps(
            env=env,
            jobs=jobs,
            artifacts=artifacts,
            pipeline_config=PipelineConfig(media=media, source_language="en", target_language="vi"),
        )
    )
    assert code == 0
    final = jobs.items[env.job_id]
    assert final.status == JobStatus.COMPLETED
    assert final.output_object_key == f"users/{env.user_id}/jobs/{env.job_id}/output/dubbed.mp4"
    assert final.output_object_key in artifacts.objects
    assert any(key.endswith("/work/checkpoints/validate.json") for key in artifacts.puts)
    assert jobs.transitions[0] == (JobStatus.QUEUED, JobStatus.VALIDATING)
    assert (JobStatus.VALIDATING, JobStatus.PROCESSING) in jobs.transitions
    assert (JobStatus.PROCESSING, JobStatus.COMPLETED) in jobs.transitions
    assert list(env.work_root.glob("job-*")) == []


@requires_ffmpeg
@pytest.mark.integration
def test_batch_worker_typed_asr_failure(tmp_path: Path) -> None:
    media = media_config()
    video = create_synthetic_video(
        tmp_path / "src.mp4",
        duration_seconds=1.0,
        width=320,
        height=240,
        media=media,
    )
    env = _env_for(tmp_path)
    artifacts = FakeArtifacts()
    artifacts.objects[env.input_key] = video.read_bytes()
    jobs = FakeJobs(items={env.job_id: _queued_job()})

    code = run_batch_job(
        BatchWorkerDeps(
            env=env,
            jobs=jobs,
            artifacts=artifacts,
            asr=BoomAsr(),
            pipeline_config=PipelineConfig(media=media),
        )
    )
    assert code == 1
    assert jobs.items[env.job_id].status == JobStatus.FAILED_TRANSCRIBE


def test_batch_worker_rejects_oversized_download(tmp_path: Path) -> None:
    env = _env_for(tmp_path)
    env = env.model_copy(update={"max_download_bytes": 8})
    artifacts = FakeArtifacts()
    artifacts.objects[env.input_key] = b"0123456789"
    jobs = FakeJobs(items={env.job_id: _queued_job()})

    code = run_batch_job(BatchWorkerDeps(env=env, jobs=jobs, artifacts=artifacts))
    assert code == 1
    assert jobs.items[env.job_id].status == JobStatus.FAILED_DOWNLOAD


@requires_ffmpeg
@pytest.mark.integration
def test_batch_worker_resumes_from_restored_checkpoints(tmp_path: Path) -> None:
    media = media_config()
    video = create_synthetic_video(
        tmp_path / "src.mp4",
        duration_seconds=1.0,
        width=320,
        height=240,
        media=media,
    )
    env = _env_for(tmp_path)
    artifacts = FakeArtifacts()
    artifacts.objects[env.input_key] = video.read_bytes()

    jobs = FakeJobs(items={env.job_id: _queued_job()})
    run_batch_job(
        BatchWorkerDeps(
            env=env,
            jobs=jobs,
            artifacts=artifacts,
            asr=BoomAsr(),
            pipeline_config=PipelineConfig(media=media),
        )
    )
    assert any("/work/checkpoints/validate.json" in key for key in artifacts.objects)

    jobs.items[env.job_id] = _queued_job()
    code = run_batch_job(
        BatchWorkerDeps(
            env=env,
            jobs=jobs,
            artifacts=artifacts,
            pipeline_config=PipelineConfig(media=media),
        )
    )
    assert code == 0
    assert jobs.items[env.job_id].status == JobStatus.COMPLETED


@requires_ffmpeg
@pytest.mark.integration
def test_batch_worker_sigterm_marks_interrupted(tmp_path: Path) -> None:
    media = media_config()
    video = create_synthetic_video(
        tmp_path / "src.mp4",
        duration_seconds=1.0,
        width=320,
        height=240,
        media=media,
    )
    env = _env_for(tmp_path)
    artifacts = FakeArtifacts()
    artifacts.objects[env.input_key] = video.read_bytes()
    jobs = FakeJobs(items={env.job_id: _queued_job()})

    code = run_batch_job(
        BatchWorkerDeps(
            env=env,
            jobs=jobs,
            artifacts=artifacts,
            asr=InterruptingAsr(),
            pipeline_config=PipelineConfig(media=media),
        )
    )
    assert code == 2
    assert jobs.interrupted
    assert jobs.items[env.job_id].attempt_interrupted_at is not None
