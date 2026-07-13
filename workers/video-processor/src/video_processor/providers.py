"""Provider interfaces and deterministic fake implementations for the local POC."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Protocol

from video_processor.config import MediaToolConfig
from video_processor.exceptions import MediaToolError
from video_processor.hashing import content_sha256
from video_processor.media import generate_tone_wav, probe_media
from video_processor.models import TimestampedSegment


class AsrProvider(Protocol):
    def transcribe(self, audio_path: Path, *, language: str) -> list[TimestampedSegment]:
        """Transcribe audio into timestamped segments."""


class TranslationProvider(Protocol):
    def translate_segments(
        self,
        segments: list[TimestampedSegment],
        *,
        source_language: str,
        target_language: str,
    ) -> list[TimestampedSegment]:
        """Translate timestamped segments into the target language."""


class TtsProvider(Protocol):
    def synthesize_segment(
        self,
        text: str,
        *,
        language: str,
        output_path: Path,
        duration_ms: int,
    ) -> Path:
        """Synthesize speech for one segment into `output_path`."""


class FakeAsrProvider:
    """Deterministic ASR stand-in that does not require network access."""

    def transcribe(self, audio_path: Path, *, language: str) -> list[TimestampedSegment]:
        # Duration drives segment count so different clips yield stable but distinct output.
        # Fall back to file size when probing is unavailable in pure unit tests.
        duration_ms = _estimate_duration_ms(audio_path)
        fingerprint = content_sha256(f"{audio_path.name}:{audio_path.stat().st_size}:{language}")
        words = ["hello", "world", "from", "reeldub", fingerprint[:6]]
        segments: list[TimestampedSegment] = []
        chunk = max(duration_ms // 2, 500)
        cursor = 0
        for index in range(2):
            start = cursor
            end = min(cursor + chunk, duration_ms if duration_ms > 0 else cursor + chunk)
            text = f"{words[index]} {words[index + 1]} ({language})"
            segments.append(
                TimestampedSegment(
                    index=index,
                    start_ms=start,
                    end_ms=max(end, start + 100),
                    text=text,
                )
            )
            cursor = end
        return segments


class FakeTranslationProvider:
    """Deterministic translation stand-in."""

    def translate_segments(
        self,
        segments: list[TimestampedSegment],
        *,
        source_language: str,
        target_language: str,
    ) -> list[TimestampedSegment]:
        translated: list[TimestampedSegment] = []
        for segment in segments:
            text = f"[{target_language}] {segment.text} (from:{source_language})"
            translated.append(
                TimestampedSegment(
                    index=segment.index,
                    start_ms=segment.start_ms,
                    end_ms=segment.end_ms,
                    text=text,
                )
            )
        return translated


class FakeTtsProvider:
    """Deterministic TTS stand-in that writes a sine-wave WAV via FFmpeg."""

    def __init__(self, media: MediaToolConfig | None = None) -> None:
        self._media = media or MediaToolConfig()

    def synthesize_segment(
        self,
        text: str,
        *,
        language: str,
        output_path: Path,
        duration_ms: int,
    ) -> Path:
        # Frequency derived from text+language for deterministic but audible variation.
        digest = content_sha256(f"{language}:{text}")
        frequency = 220 + (int(digest[:4], 16) % 440)
        duration_seconds = max(duration_ms / 1000.0, 0.05)
        return generate_tone_wav(
            output_path,
            duration_seconds=duration_seconds,
            frequency_hz=float(frequency),
            media=self._media,
        )


def write_segments_json(path: Path, segments: list[TimestampedSegment]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = [segment.model_dump() for segment in segments]
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def read_segments_json(path: Path) -> list[TimestampedSegment]:
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [TimestampedSegment.model_validate(item) for item in raw]


def _estimate_duration_ms(audio_path: Path) -> int:
    try:
        info = probe_media(audio_path, MediaToolConfig())
        return max(int(info.duration_seconds * 1000), 1000)
    except MediaToolError:
        # Pure unit-test fallback when FFmpeg is unavailable.
        size = audio_path.stat().st_size if audio_path.exists() else 0
        return max(size // 32, 1000)
