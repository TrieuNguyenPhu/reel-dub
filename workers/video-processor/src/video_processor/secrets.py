"""Secret loading abstractions (no secrets in logs or error messages)."""

from __future__ import annotations

from typing import Protocol


class SecretLoader(Protocol):
    """Loads secrets by name without embedding values into exceptions."""

    def get_secret(self, name: str) -> str:
        """Return the secret value for `name`."""


class StaticSecretLoader:
    """In-memory secret loader used by tests and local wiring."""

    def __init__(self, secrets: dict[str, str]) -> None:
        self._secrets = dict(secrets)

    def get_secret(self, name: str) -> str:
        try:
            return self._secrets[name]
        except KeyError as exc:
            # Never include secret values — only the name.
            raise KeyError(f"secret not found: {name}") from exc
