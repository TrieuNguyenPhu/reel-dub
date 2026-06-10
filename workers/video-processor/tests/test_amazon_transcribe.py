"""Contract tests for AmazonTranscribeProvider with mocked AWS clients."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from fake_aws import FakeClientError
from video_processor.amazon_transcribe import AmazonTranscribeProvider
from video_processor.aws_config import RetryConfig, TranscribeAdapterConfig
from video_processor.exceptions import ProviderError


class FakeBody:
    def __init__(self, data: bytes) -> None:
        self._data = data

    def read(self) -> bytes:
        return self._data


class FakeS3:
    def __init__(self) -> None:
        self.uploads: list[tuple[str, str, str]] = []
        self.objects: dict[tuple[str, str], bytes] = {}

    def upload_file(
        self,
        Filename: str,
        Bucket: str,
        Key: str,
        ExtraArgs: dict[str, Any] | None = None,
    ) -> None:
        self.uploads.append((Filename, Bucket, Key))
        self.objects[(Bucket, Key)] = Path(Filename).read_bytes()

    def get_object(self, **kwargs: Any) -> dict[str, Any]:
        key = (kwargs["Bucket"], kwargs["Key"])
        return {"Body": FakeBody(self.objects[key])}

    def download_file(self, Bucket: str, Key: str, Filename: str) -> None:
        Path(Filename).write_bytes(self.objects[(Bucket, Key)])

    def put_object(self, **kwargs: Any) -> dict[str, Any]:
        return {}


class FakeTranscribe:
    def __init__(self, statuses: list[str], transcript_uri: str) -> None:
        self.statuses = list(statuses)
        self.transcript_uri = transcript_uri
        self.started: list[dict[str, Any]] = []
        self.polls = 0

    def start_transcription_job(self, **kwargs: Any) -> dict[str, Any]:
        self.started.append(kwargs)
        return {}

    def get_transcription_job(self, **kwargs: Any) -> dict[str, Any]:
        self.polls += 1
        status = self.statuses.pop(0) if self.statuses else "COMPLETED"
        job: dict[str, Any] = {"TranscriptionJobStatus": status}
        if status == "COMPLETED":
            job["Transcript"] = {"TranscriptFileUri": self.transcript_uri}
        if status == "FAILED":
            job["FailureReason"] = "boom"
        return {"TranscriptionJob": job}


def _config(**overrides: Any) -> TranscribeAdapterConfig:
    payload: dict[str, Any] = {
        "region": "ap-southeast-1",
        "bucket": "reel-dub-media",
        "poll_deadline_seconds": 5.0,
        "retry": RetryConfig(max_attempts=3, base_seconds=0.01, max_seconds=0.05),
    }
    payload.update(overrides)
    return TranscribeAdapterConfig.model_validate(payload)


def test_transcribe_uploads_under_user_job_prefix_and_parses_segments(
    tmp_path: Path,
) -> None:
    audio = tmp_path / "audio_16k_mono.wav"
    audio.write_bytes(b"RIFF....WAVEfmt ")

    transcript_payload = {
        "results": {
            "transcripts": [{"transcript": "Hello world."}],
            "items": [
                {
                    "type": "pronunciation",
                    "start_time": "0.0",
                    "end_time": "0.4",
                    "alternatives": [{"content": "Hello"}],
                },
                {
                    "type": "pronunciation",
                    "start_time": "0.5",
                    "end_time": "0.9",
                    "alternatives": [{"content": "world"}],
                },
                {"type": "punctuation", "alternatives": [{"content": "."}]},
            ],
        }
    }
    s3 = FakeS3()
    s3.objects[("reel-dub-media", "transcripts/job.json")] = (
        __import__("json").dumps(transcript_payload).encode("utf-8")
    )
    transcribe = FakeTranscribe(
        statuses=["IN_PROGRESS", "COMPLETED"],
        transcript_uri="s3://reel-dub-media/transcripts/job.json",
    )
    sleeps: list[float] = []
    clock = {"t": 0.0}

    provider = AmazonTranscribeProvider(
        transcribe_client=transcribe,
        s3_client=s3,
        config=_config(),
        user_id="user-1",
        job_id="job-9",
        sleep=sleeps.append,
        monotonic=lambda: clock.__setitem__("t", clock["t"] + 0.1) or clock["t"],
    )

    segments = provider.transcribe(audio, language="en")

    assert len(transcribe.started) == 1
    assert transcribe.started[0]["LanguageCode"] == "en-US"
    assert s3.uploads[0][2] == "users/user-1/jobs/job-9/transcribe-input/audio_16k_mono.wav"
    assert segments[0].text == "Hello world."
    assert segments[0].start_ms == 0
    assert segments[0].end_ms == 900
    assert segments[0].index == 0
    assert sleeps  # polled with backoff


def test_transcribe_poll_deadline(tmp_path: Path) -> None:
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"data")
    s3 = FakeS3()
    transcribe = FakeTranscribe(statuses=["IN_PROGRESS"] * 20, transcript_uri="s3://b/k")
    clock = {"t": 0.0}

    provider = AmazonTranscribeProvider(
        transcribe_client=transcribe,
        s3_client=s3,
        config=_config(poll_deadline_seconds=0.05),
        user_id="u",
        job_id="j",
        sleep=lambda _d: None,
        monotonic=lambda: clock.__setitem__("t", clock["t"] + 0.03) or clock["t"],
    )

    with pytest.raises(ProviderError, match="deadline"):
        provider.transcribe(audio, language="en")


def test_transcribe_retries_throttling_then_succeeds(tmp_path: Path) -> None:
    audio = tmp_path / "a.wav"
    audio.write_bytes(b"data")
    transcript = {
        "results": {
            "transcripts": [{"transcript": "ok"}],
            "items": [],
        }
    }
    s3 = FakeS3()
    s3.objects[("b", "t.json")] = __import__("json").dumps(transcript).encode("utf-8")

    class FlakyTranscribe(FakeTranscribe):
        def __init__(self) -> None:
            super().__init__(["COMPLETED"], "s3://b/t.json")
            self.start_calls = 0

        def start_transcription_job(self, **kwargs: Any) -> dict[str, Any]:
            self.start_calls += 1
            if self.start_calls < 2:
                raise FakeClientError("ThrottlingException")
            return super().start_transcription_job(**kwargs)

    provider = AmazonTranscribeProvider(
        transcribe_client=FlakyTranscribe(),
        s3_client=s3,
        config=_config(),
        user_id="u",
        job_id="j",
        sleep=lambda _d: None,
        monotonic=lambda: 0.0,
    )
    segments = provider.transcribe(audio, language="en")
    assert segments[0].text == "ok"
