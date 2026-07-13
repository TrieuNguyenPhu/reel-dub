"""Checkpoint load/store with input-hash verification."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from video_processor.exceptions import CheckpointError
from video_processor.models import CheckpointRecord


def checkpoint_path(work_dir: Path, stage: str) -> Path:
    return work_dir / "checkpoints" / f"{stage}.json"


def resolve_output(work_dir: Path, output: str) -> Path:
    path = Path(output)
    return path if path.is_absolute() else work_dir / path


def save_checkpoint(
    work_dir: Path,
    *,
    stage: str,
    input_hashes: dict[str, str],
    outputs: dict[str, str],
    metadata: dict[str, Any] | None = None,
) -> CheckpointRecord:
    """Persist checkpoint metadata after a successful stage."""
    record = CheckpointRecord(
        stage=stage,
        input_hashes=input_hashes,
        outputs=outputs,
        created_at=datetime.now(UTC).isoformat(),
        metadata=metadata or {},
    )
    path = checkpoint_path(work_dir, stage)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(record.model_dump_json(indent=2), encoding="utf-8")
    return record


def load_checkpoint(work_dir: Path, stage: str) -> CheckpointRecord | None:
    """Load a checkpoint if present; return None when absent."""
    path = checkpoint_path(work_dir, stage)
    if not path.exists():
        return None
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
        return CheckpointRecord.model_validate(payload)
    except (OSError, json.JSONDecodeError, ValueError) as exc:
        raise CheckpointError(f"corrupt checkpoint for stage '{stage}': {exc}") from exc


def is_checkpoint_valid(
    work_dir: Path,
    stage: str,
    expected_input_hashes: dict[str, str],
) -> bool:
    """
    Return True only when checkpoint exists, input hashes match, and outputs exist.

    File existence alone is never sufficient to skip a stage.
    """
    record = load_checkpoint(work_dir, stage)
    if record is None:
        return False
    if record.input_hashes != expected_input_hashes:
        return False
    for output in record.outputs.values():
        if not resolve_output(work_dir, output).exists():
            return False
    return True
