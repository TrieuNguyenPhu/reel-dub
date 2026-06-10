"""Hashing helpers used by checkpoint verification."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any


def file_sha256(path: Path) -> str:
    """Return the SHA-256 hex digest of a file."""
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(65536)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def content_sha256(payload: str | bytes) -> str:
    """Return the SHA-256 hex digest of an in-memory payload."""
    data = payload if isinstance(payload, bytes) else payload.encode("utf-8")
    return hashlib.sha256(data).hexdigest()


def stable_json_sha256(value: Any) -> str:
    """Hash a JSON-serializable value with stable key ordering."""
    encoded = json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return content_sha256(encoded)
