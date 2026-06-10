"""AWS client Protocols kept independent of boto3 concrete types."""

from __future__ import annotations

from typing import Any, Protocol


class TranscribeClient(Protocol):
    def start_transcription_job(self, **kwargs: Any) -> dict[str, Any]: ...

    def get_transcription_job(self, **kwargs: Any) -> dict[str, Any]: ...


class TranslateClient(Protocol):
    def translate_text(self, **kwargs: Any) -> dict[str, Any]: ...


class S3Client(Protocol):
    def put_object(self, **kwargs: Any) -> dict[str, Any]: ...

    def get_object(self, **kwargs: Any) -> dict[str, Any]: ...

    def download_file(self, Bucket: str, Key: str, Filename: str) -> None: ...

    def upload_file(
        self, Filename: str, Bucket: str, Key: str, ExtraArgs: dict[str, Any] | None = None
    ) -> None: ...


class DynamoDbClient(Protocol):
    def get_item(self, **kwargs: Any) -> dict[str, Any]: ...

    def put_item(self, **kwargs: Any) -> dict[str, Any]: ...

    def update_item(self, **kwargs: Any) -> dict[str, Any]: ...
