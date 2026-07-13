"""AWS Batch worker entrypoint wiring job state, S3 artifacts, and the pipeline."""

from __future__ import annotations

import logging
import secrets
import shutil
import signal
import tempfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from video_processor.batch_env import BatchJobEnv
from video_processor.config import PipelineConfig, PipelineLimits
from video_processor.dynamodb_job_repository import JobRecord, JobRepository, JobStatusPatch
from video_processor.exceptions import (
    ConfigurationError,
    JobInterrupted,
    MediaToolError,
    PipelineError,
    ProviderError,
    RepositoryError,
    StorageError,
    ValidationError,
    VideoProcessorError,
)
from video_processor.pipeline import (
    STAGE_ASR,
    STAGE_EXTRACT_AUDIO,
    STAGE_RENDER,
    STAGE_RESULT,
    STAGE_SUBTITLES,
    STAGE_TIMELINE,
    STAGE_TRANSLATE,
    STAGE_TTS,
    STAGE_VALIDATE,
    LocalizationPipeline,
)
from video_processor.providers import AsrProvider, TranslationProvider, TtsProvider
from video_processor.s3_artifact_store import ArtifactStore
from video_processor.status import RESUMABLE_STATUSES, JobStatus, is_terminal_status

logger = logging.getLogger(__name__)

WORK_PREFIX = "work"
OUTPUT_NAME = "output/dubbed.mp4"

STAGE_FAILURE_STATUS: dict[str, JobStatus] = {
    STAGE_VALIDATE: JobStatus.FAILED_VALIDATION,
    STAGE_EXTRACT_AUDIO: JobStatus.FAILED_RENDER,
    STAGE_ASR: JobStatus.FAILED_TRANSCRIBE,
    STAGE_TRANSLATE: JobStatus.FAILED_TRANSLATE,
    STAGE_TTS: JobStatus.FAILED_TTS,
    STAGE_SUBTITLES: JobStatus.FAILED_RENDER,
    STAGE_TIMELINE: JobStatus.FAILED_RENDER,
    STAGE_RENDER: JobStatus.FAILED_RENDER,
    STAGE_RESULT: JobStatus.FAILED_INTERNAL,
}


@dataclass
class BatchWorkerDeps:
    env: BatchJobEnv
    jobs: JobRepository
    artifacts: ArtifactStore
    asr: AsrProvider | None = None
    translator: TranslationProvider | None = None
    tts: TtsProvider | None = None
    pipeline_config: PipelineConfig | None = None
    mkdtemp: Callable[..., str] = field(default=tempfile.mkdtemp)


@dataclass
class _RuntimeState:
    current_stage: str | None = None
    progress: int = 0
    interrupted: bool = False
    work_dir: Path | None = None
    job: JobRecord | None = None


def run_batch_job(deps: BatchWorkerDeps) -> int:
    """
    Execute one Batch attempt end-to-end.

    Returns a process exit code (0 success, 1 typed failure, 2 interrupted).
    """
    state = _RuntimeState()
    previous_sigterm = signal.getsignal(signal.SIGTERM)

    def _handle_sigterm(_signum: int, _frame: object | None) -> None:
        logger.warning("received SIGTERM; will persist checkpoint and mark interrupted")
        state.interrupted = True

    signal.signal(signal.SIGTERM, _handle_sigterm)
    try:
        return _run_batch_job_body(deps, state)
    finally:
        signal.signal(signal.SIGTERM, previous_sigterm)
        _cleanup_work_dir(state.work_dir)


def _run_batch_job_body(deps: BatchWorkerDeps, state: _RuntimeState) -> int:
    env = deps.env
    job = _load_resumable_job(deps.jobs, env)
    state.job = job

    try:
        if job.status == JobStatus.QUEUED:
            state.job = deps.jobs.transition_status(
                env.job_id,
                from_status=JobStatus.QUEUED,
                to_status=JobStatus.VALIDATING,
                patch=JobStatusPatch(
                    stage="validating",
                    progress=5,
                    clear_interrupted=True,
                    error_message="",
                ),
            )
        else:
            deps.jobs.update_progress(
                env.job_id,
                stage=job.stage
                or ("validating" if job.status == JobStatus.VALIDATING else "processing"),
                progress=job.progress or (5 if job.status == JobStatus.VALIDATING else 15),
            )

        env.work_root.mkdir(parents=True, exist_ok=True)
        state.work_dir = Path(
            deps.mkdtemp(
                prefix=f"job-{env.job_id}-",
                suffix=f"-{secrets.token_hex(8)}",
                dir=str(env.work_root),
            )
        )

        input_path = state.work_dir / f"input-{secrets.token_hex(8)}.bin"
        _download_input(deps, input_path)
        _restore_checkpoints(deps, state.work_dir)

        config = deps.pipeline_config or _pipeline_config_for(env, state.job)

        def on_stage(stage: str, progress: int) -> None:
            state.current_stage = stage
            state.progress = progress
            if state.interrupted:
                raise JobInterrupted(f"interrupted at stage {stage}")
            assert state.job is not None
            if stage == STAGE_VALIDATE:
                deps.jobs.update_progress(env.job_id, stage=stage, progress=progress)
            elif state.job.status == JobStatus.VALIDATING:
                state.job = deps.jobs.transition_status(
                    env.job_id,
                    from_status=JobStatus.VALIDATING,
                    to_status=JobStatus.PROCESSING,
                    patch=JobStatusPatch(stage=stage, progress=progress),
                )
            else:
                deps.jobs.update_progress(env.job_id, stage=stage, progress=progress)
            _upload_work_tree(deps, state.work_dir)

        pipeline = LocalizationPipeline(
            config=config,
            asr=deps.asr,
            translator=deps.translator,
            tts=deps.tts,
            on_stage=on_stage,
            should_continue=lambda: not state.interrupted,
        )
        result = pipeline.run(
            video_path=input_path,
            job_id=env.job_id,
            work_dir=state.work_dir,
        )

        if state.interrupted:
            raise JobInterrupted("interrupted after pipeline completed")

        output_key = _upload_final_output(deps, Path(result.output_video))
        _upload_work_tree(deps, state.work_dir)

        assert state.job is not None
        from_status = (
            state.job.status if state.job.status == JobStatus.PROCESSING else JobStatus.PROCESSING
        )
        state.job = deps.jobs.transition_status(
            env.job_id,
            from_status=from_status,
            to_status=JobStatus.COMPLETED,
            patch=JobStatusPatch(
                stage=STAGE_RESULT,
                progress=100,
                output_object_key=output_key,
                output_duration_seconds=result.probe.duration_seconds,
                output_size_bytes=Path(result.output_video).stat().st_size,
                error_message="",
                clear_interrupted=True,
            ),
        )
        logger.info("job completed successfully")
        return 0
    except JobInterrupted:
        return _handle_interrupt(deps, state)
    except Exception as exc:  # noqa: BLE001
        assert state.job is not None
        return _handle_failure(deps, state, state.job, exc)


def _load_resumable_job(jobs: JobRepository, env: BatchJobEnv) -> JobRecord:
    record = jobs.get_job(env.job_id)
    if record is None:
        raise ConfigurationError(f"job {env.job_id} not found")
    if record.user_id != env.user_id:
        raise ConfigurationError("job ownership mismatch")
    if is_terminal_status(record.status):
        raise ConfigurationError(f"job already terminal: {record.status.value}")
    if record.status not in RESUMABLE_STATUSES:
        raise ConfigurationError(f"job is not resumable from status {record.status.value}")
    return record


def _pipeline_config_for(env: BatchJobEnv, job: JobRecord) -> PipelineConfig:
    return PipelineConfig(
        source_language=job.source_language or "en",
        target_language=env.target_language,
        voice_id=env.voice_id,
        subtitle_style=env.subtitle_style,
        rewrite_enabled=env.rewrite_enabled,
        limits=PipelineLimits(max_file_size_bytes=env.max_download_bytes),
    )


def _download_input(deps: BatchWorkerDeps, destination: Path) -> None:
    env = deps.env
    logger.info("downloading input object for job")
    deps.artifacts.get_file(
        key=env.input_key,
        destination=destination,
        bucket=env.input_bucket,
        max_bytes=env.max_download_bytes,
        expected_user_id=env.user_id,
        expected_job_id=env.job_id,
    )


def _restore_checkpoints(deps: BatchWorkerDeps, work_dir: Path) -> None:
    try:
        bytes_restored = deps.artifacts.sync_prefix_to_local(
            user_id=deps.env.user_id,
            job_id=deps.env.job_id,
            prefix_name=WORK_PREFIX,
            local_dir=work_dir,
            max_total_bytes=deps.env.max_artifact_bytes,
        )
        if bytes_restored:
            logger.info("restored checkpoint artifacts from object storage")
    except StorageError as exc:
        logger.warning("checkpoint restore skipped: %s", type(exc).__name__)


def _upload_work_tree(deps: BatchWorkerDeps, work_dir: Path | None) -> None:
    if work_dir is None or not work_dir.exists():
        return
    for path in work_dir.rglob("*"):
        if not path.is_file():
            continue
        if path.name.startswith("input-"):
            continue
        relative = path.relative_to(work_dir).as_posix()
        try:
            deps.artifacts.put_file(
                user_id=deps.env.user_id,
                job_id=deps.env.job_id,
                name=f"{WORK_PREFIX}/{relative}",
                local_path=path,
                max_bytes=deps.env.max_artifact_bytes,
            )
        except StorageError as exc:
            logger.warning("failed to upload work artifact %s: %s", relative, type(exc).__name__)


def _upload_final_output(deps: BatchWorkerDeps, output_video: Path) -> str:
    try:
        return deps.artifacts.put_file(
            user_id=deps.env.user_id,
            job_id=deps.env.job_id,
            name=OUTPUT_NAME,
            local_path=output_video,
            max_bytes=deps.env.max_artifact_bytes,
        )
    except StorageError as exc:
        raise StorageError("failed to upload final output") from exc


def _handle_interrupt(deps: BatchWorkerDeps, state: _RuntimeState) -> int:
    logger.warning("persisting interrupted attempt")
    _upload_work_tree(deps, state.work_dir)
    try:
        deps.jobs.mark_interrupted(
            deps.env.job_id,
            stage=state.current_stage,
            progress=state.progress,
        )
    except RepositoryError:
        logger.error("failed to mark interrupted")
    return 2


def _handle_failure(
    deps: BatchWorkerDeps,
    state: _RuntimeState,
    job: JobRecord,
    exc: Exception,
) -> int:
    status = _failure_status_for(state.current_stage, exc)
    message = _safe_failure_message(exc)
    logger.error("job failed with status %s (%s)", status.value, type(exc).__name__)
    _upload_work_tree(deps, state.work_dir)
    try:
        current = deps.jobs.get_job(deps.env.job_id) or job
        if is_terminal_status(current.status):
            return 1
        deps.jobs.transition_status(
            deps.env.job_id,
            from_status=current.status,
            to_status=status,
            patch=JobStatusPatch(
                error_message=message,
                stage=state.current_stage or "failed",
                progress=state.progress,
            ),
        )
    except RepositoryError:
        logger.error("failed to persist failure status")
    return 1


def _failure_status_for(stage: str | None, exc: Exception) -> JobStatus:
    if isinstance(exc, ValidationError):
        return JobStatus.FAILED_VALIDATION
    if isinstance(exc, StorageError):
        lowered = str(exc).lower()
        if "upload" in lowered or "put" in lowered:
            return JobStatus.FAILED_UPLOAD
        if stage in {None, STAGE_VALIDATE}:
            return JobStatus.FAILED_DOWNLOAD
        return JobStatus.FAILED_UPLOAD
    if isinstance(exc, MediaToolError):
        if stage == STAGE_VALIDATE:
            return JobStatus.FAILED_VALIDATION
        return JobStatus.FAILED_RENDER
    if isinstance(exc, ProviderError):
        if stage == STAGE_ASR:
            return JobStatus.FAILED_TRANSCRIBE
        if stage == STAGE_TRANSLATE:
            return JobStatus.FAILED_TRANSLATE
        if stage == STAGE_TTS:
            return JobStatus.FAILED_TTS
        return JobStatus.FAILED_INTERNAL
    if isinstance(exc, (PipelineError, ConfigurationError, RepositoryError, VideoProcessorError)):
        if stage:
            return STAGE_FAILURE_STATUS.get(stage, JobStatus.FAILED_INTERNAL)
        return JobStatus.FAILED_INTERNAL
    if stage:
        return STAGE_FAILURE_STATUS.get(stage, JobStatus.FAILED_INTERNAL)
    return JobStatus.FAILED_INTERNAL


def _safe_failure_message(exc: Exception) -> str:
    text = str(exc)
    lowered = text.lower()
    if "x-amz-" in lowered or "presigned" in lowered or "://" in lowered:
        return type(exc).__name__
    return text[:300]


def _cleanup_work_dir(work_dir: Path | None) -> None:
    if work_dir is None:
        return
    shutil.rmtree(work_dir, ignore_errors=True)


def main(argv: list[str] | None = None) -> int:
    """Batch container entrypoint. Environment variables define the job contract."""
    del argv
    logging.basicConfig(
        level=logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )
    try:
        env = BatchJobEnv.from_environ()
    except (ValueError, StorageError, ValidationError) as exc:
        logging.error("invalid batch environment: %s", type(exc).__name__)
        return 1

    import boto3  # type: ignore[import-untyped]

    from video_processor.amazon_transcribe import AmazonTranscribeProvider
    from video_processor.amazon_translate import AmazonTranslateProvider
    from video_processor.aws_config import (
        DynamoDbJobRepositoryConfig,
        S3ArtifactStoreConfig,
        TranscribeAdapterConfig,
        TranslateAdapterConfig,
        VietnameseTtsConfig,
    )
    from video_processor.dynamodb_job_repository import DynamoDbJobRepository
    from video_processor.s3_artifact_store import S3ArtifactStore
    from video_processor.secrets import AwsSecretsManagerLoader
    from video_processor.vietnamese_tts import VietnameseTtsProvider

    region = boto3.session.Session().region_name or "us-east-1"
    dynamo = boto3.client("dynamodb", region_name=region)
    s3 = boto3.client("s3", region_name=region)
    secrets_client = boto3.client("secretsmanager", region_name=region)

    transcribe_config = TranscribeAdapterConfig.from_env()
    translate_config = TranslateAdapterConfig.from_env()
    tts_base = VietnameseTtsConfig.from_env()
    tts_config = tts_base.model_copy(
        update={
            "voice": env.voice_id,
            "allowed_hosts": env.tts_allowed_hosts or tts_base.allowed_hosts,
        }
    )

    deps = BatchWorkerDeps(
        env=env,
        jobs=DynamoDbJobRepository(
            dynamodb_client=dynamo,
            config=DynamoDbJobRepositoryConfig(table_name=env.job_table, region=region),
        ),
        artifacts=S3ArtifactStore(
            s3_client=s3,
            config=S3ArtifactStoreConfig(bucket=env.input_bucket, region=region),
        ),
        asr=AmazonTranscribeProvider(
            transcribe_client=boto3.client("transcribe", region_name=transcribe_config.region),
            s3_client=s3,
            config=transcribe_config,
            user_id=env.user_id,
            job_id=env.job_id,
        ),
        translator=AmazonTranslateProvider(
            translate_client=boto3.client("translate", region_name=translate_config.region),
            config=translate_config,
        ),
        tts=VietnameseTtsProvider(
            config=tts_config,
            secret_loader=AwsSecretsManagerLoader(secrets_client),
        ),
    )
    return run_batch_job(deps)


if __name__ == "__main__":
    raise SystemExit(main())
