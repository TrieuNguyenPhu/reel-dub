"""Bounded exponential backoff with full jitter."""

from __future__ import annotations

import random
import time
from collections.abc import Callable

from video_processor.exceptions import ProviderError


def compute_backoff_seconds(
    attempt: int,
    *,
    base_seconds: float,
    max_seconds: float,
    jitter_ratio: float = 1.0,
) -> float:
    """
    Return a delay for the given 0-based attempt.

    Uses full jitter: uniform(0, min(max, base * 2**attempt)).
    """
    if attempt < 0:
        raise ValueError("attempt must be >= 0")
    ceiling: float = min(max_seconds, base_seconds * float(2**attempt))
    if jitter_ratio <= 0:
        return float(ceiling)
    sampled = float(random.uniform(0.0, ceiling))
    return sampled * min(jitter_ratio, 1.0)


def retry_call[T](
    operation: Callable[[], T],
    *,
    is_retryable: Callable[[BaseException], bool],
    max_attempts: int = 5,
    base_seconds: float = 0.2,
    max_seconds: float = 8.0,
    jitter_ratio: float = 1.0,
    sleep: Callable[[float], None] = time.sleep,
    operation_name: str = "operation",
) -> T:
    """Retry `operation` with bounded exponential backoff and jitter."""
    if max_attempts < 1:
        raise ValueError("max_attempts must be >= 1")

    last_error: BaseException | None = None
    for attempt in range(max_attempts):
        try:
            return operation()
        except BaseException as exc:
            last_error = exc
            if not is_retryable(exc):
                raise
            if attempt >= max_attempts - 1:
                break
            delay = compute_backoff_seconds(
                attempt,
                base_seconds=base_seconds,
                max_seconds=max_seconds,
                jitter_ratio=jitter_ratio,
            )
            sleep(delay)

    assert last_error is not None
    raise ProviderError(f"{operation_name} failed after {max_attempts} attempts") from last_error
