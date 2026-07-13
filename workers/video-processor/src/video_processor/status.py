"""Job status helpers mirrored from packages/contracts for the Python worker."""

from enum import StrEnum


class JobStatus(StrEnum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    VALIDATING = "VALIDATING"
    PROCESSING = "PROCESSING"
    COMPLETED = "COMPLETED"
    FAILED = "FAILED"
    FAILED_VALIDATION = "FAILED_VALIDATION"
    FAILED_DOWNLOAD = "FAILED_DOWNLOAD"
    FAILED_TRANSCRIBE = "FAILED_TRANSCRIBE"
    FAILED_TRANSLATE = "FAILED_TRANSLATE"
    FAILED_TTS = "FAILED_TTS"
    FAILED_RENDER = "FAILED_RENDER"
    FAILED_UPLOAD = "FAILED_UPLOAD"
    FAILED_INTERNAL = "FAILED_INTERNAL"
    CANCELLED = "CANCELLED"


FAILED_STATUSES: frozenset[JobStatus] = frozenset(
    {
        JobStatus.FAILED,
        JobStatus.FAILED_VALIDATION,
        JobStatus.FAILED_DOWNLOAD,
        JobStatus.FAILED_TRANSCRIBE,
        JobStatus.FAILED_TRANSLATE,
        JobStatus.FAILED_TTS,
        JobStatus.FAILED_RENDER,
        JobStatus.FAILED_UPLOAD,
        JobStatus.FAILED_INTERNAL,
    }
)

TERMINAL_STATUSES: frozenset[JobStatus] = frozenset(
    {
        JobStatus.COMPLETED,
        JobStatus.CANCELLED,
        *FAILED_STATUSES,
    }
)

RESUMABLE_STATUSES: frozenset[JobStatus] = frozenset(
    {
        JobStatus.QUEUED,
        JobStatus.VALIDATING,
        JobStatus.PROCESSING,
    }
)


def is_terminal_status(status: JobStatus) -> bool:
    """Return True when the job will not progress further."""
    return status in TERMINAL_STATUSES


def is_failed_status(status: JobStatus) -> bool:
    """Return True when the job ended in a typed or generic failure."""
    return status in FAILED_STATUSES
