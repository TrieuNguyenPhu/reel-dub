"""Secret loading abstractions (no secrets in logs or error messages)."""

from __future__ import annotations

from typing import Any, Protocol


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


class AwsSecretsManagerLoader:
    """Load SecretString values from AWS Secrets Manager via an injected client."""

    def __init__(self, client: Any) -> None:
        self._client = client

    def get_secret(self, name: str) -> str:
        try:
            response = self._client.get_secret_value(SecretId=name)
        except Exception as exc:  # noqa: BLE001 — never leak provider details
            raise KeyError(f"secret not found: {name}") from exc

        secret = response.get("SecretString")
        if isinstance(secret, str) and secret:
            return secret
        raise KeyError(f"secret not found: {name}")
