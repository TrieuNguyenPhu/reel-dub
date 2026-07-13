"""Subprocess helpers for FFmpeg and FFprobe."""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from video_processor.config import MediaToolConfig
from video_processor.exceptions import MediaToolError
from video_processor.models import MediaProbeInfo

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class CommandResult:
    argv: list[str]
    returncode: int
    stdout: bytes
    stderr: bytes


def run_command(
    argv: list[str],
    *,
    timeout_seconds: float,
    max_stderr_bytes: int,
    cwd: Path | None = None,
) -> CommandResult:
    """Run a subprocess with an argument array, timeout, and truncated stderr."""
    if not argv:
        raise MediaToolError("command argv must not be empty")

    logger.debug("running command: %s (cwd=%s)", argv, cwd)
    try:
        completed = subprocess.run(
            argv,
            capture_output=True,
            timeout=timeout_seconds,
            check=False,
            shell=False,
            cwd=str(cwd) if cwd is not None else None,
        )
    except FileNotFoundError as exc:
        raise MediaToolError(f"executable not found: {argv[0]}") from exc
    except subprocess.TimeoutExpired as exc:
        stderr = (exc.stderr or b"")[:max_stderr_bytes]
        raise MediaToolError(
            f"command timed out after {timeout_seconds}s: {argv[0]}; stderr={stderr!r}"
        ) from exc

    stderr = (completed.stderr or b"")[:max_stderr_bytes]
    result = CommandResult(
        argv=list(argv),
        returncode=completed.returncode,
        stdout=completed.stdout or b"",
        stderr=stderr,
    )
    if completed.returncode != 0:
        raise MediaToolError(
            f"command failed ({completed.returncode}): {argv[0]}; stderr={stderr!r}"
        )
    return result


def probe_media(path: Path, media: MediaToolConfig) -> MediaProbeInfo:
    """Probe a media file with FFprobe and normalize the result."""
    if not path.exists():
        raise MediaToolError(f"media file does not exist: {path}")

    argv = [
        media.ffprobe_path,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        str(path),
    ]
    result = run_command(
        argv,
        timeout_seconds=media.timeout_seconds,
        max_stderr_bytes=media.max_stderr_bytes,
    )
    try:
        payload: dict[str, Any] = json.loads(result.stdout.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise MediaToolError(f"invalid ffprobe JSON for {path}") from exc

    format_info = payload.get("format") or {}
    streams = payload.get("streams") or []
    video_streams = [s for s in streams if s.get("codec_type") == "video"]
    audio_streams = [s for s in streams if s.get("codec_type") == "audio"]

    format_name = str(format_info.get("format_name") or "")
    container = _primary_container(format_name, path)
    duration = float(format_info.get("duration") or 0.0)
    width = int(video_streams[0].get("width") or 0) if video_streams else 0
    height = int(video_streams[0].get("height") or 0) if video_streams else 0
    file_size = path.stat().st_size
    size_from_probe = format_info.get("size")
    if size_from_probe is not None:
        try:
            file_size = int(size_from_probe)
        except (TypeError, ValueError):
            pass

    return MediaProbeInfo(
        container=container,
        duration_seconds=duration,
        width=width,
        height=height,
        has_video=bool(video_streams),
        has_audio=bool(audio_streams),
        file_size_bytes=file_size,
        format_name=format_name,
    )


def _primary_container(format_name: str, path: Path) -> str:
    names = {part.strip().lower() for part in format_name.split(",") if part.strip()}
    suffix = path.suffix.lstrip(".").lower()
    if suffix in names:
        return suffix
    if "mp4" in names or "isom" in names or "mpeg4" in names:
        return "mp4"
    if "matroska" in names or "webm" in names:
        return "webm" if "webm" in names else "mkv"
    if "mov" in names or "quicktime" in names:
        return "mov"
    if names:
        return sorted(names)[0]
    return suffix or "unknown"


def extract_mono_16k_audio(
    input_video: Path,
    output_wav: Path,
    media: MediaToolConfig,
) -> Path:
    """Extract mono 16 kHz PCM WAV audio from a video."""
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    argv = [
        media.ffmpeg_path,
        "-y",
        "-i",
        str(input_video),
        "-vn",
        "-ac",
        "1",
        "-ar",
        "16000",
        "-c:a",
        "pcm_s16le",
        str(output_wav),
    ]
    run_command(
        argv,
        timeout_seconds=media.timeout_seconds,
        max_stderr_bytes=media.max_stderr_bytes,
    )
    return output_wav


def generate_silence_wav(
    output_path: Path,
    *,
    duration_seconds: float,
    media: MediaToolConfig,
    sample_rate: int = 16000,
) -> Path:
    """Generate a mono PCM silence WAV of the requested duration."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(duration_seconds, 0.01)
    argv = [
        media.ffmpeg_path,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r={sample_rate}:cl=mono",
        "-t",
        f"{duration:.3f}",
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    run_command(
        argv,
        timeout_seconds=media.timeout_seconds,
        max_stderr_bytes=media.max_stderr_bytes,
    )
    return output_path


def generate_tone_wav(
    output_path: Path,
    *,
    duration_seconds: float,
    frequency_hz: float,
    media: MediaToolConfig,
    sample_rate: int = 16000,
) -> Path:
    """Generate a mono sine-tone WAV (used by the fake TTS provider)."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(duration_seconds, 0.01)
    argv = [
        media.ffmpeg_path,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency={frequency_hz}:sample_rate={sample_rate}",
        "-t",
        f"{duration:.3f}",
        "-c:a",
        "pcm_s16le",
        str(output_path),
    ]
    run_command(
        argv,
        timeout_seconds=media.timeout_seconds,
        max_stderr_bytes=media.max_stderr_bytes,
    )
    return output_path


def build_dubbed_timeline(
    *,
    segment_audio_paths: list[tuple[int, Path]],
    duration_seconds: float,
    output_wav: Path,
    media: MediaToolConfig,
    sample_rate: int = 16000,
) -> Path:
    """
    Mix delayed TTS clips onto a silent mono timeline of `duration_seconds`.

    `segment_audio_paths` is a list of (delay_ms, wav_path).
    """
    output_wav.parent.mkdir(parents=True, exist_ok=True)
    duration = max(duration_seconds, 0.01)

    if not segment_audio_paths:
        return generate_silence_wav(output_wav, duration_seconds=duration, media=media)

    argv: list[str] = [
        media.ffmpeg_path,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"anullsrc=r={sample_rate}:cl=mono",
    ]
    filter_parts: list[str] = [f"[0:a]atrim=0:{duration:.3f},asetpts=PTS-STARTPTS[base]"]
    mix_labels = ["[base]"]

    for index, (delay_ms, path) in enumerate(segment_audio_paths):
        argv.extend(["-i", str(path)])
        input_index = index + 1
        label = f"s{index}"
        filter_parts.append(
            f"[{input_index}:a]adelay={max(delay_ms, 0)}|{max(delay_ms, 0)},"
            f"asetpts=PTS-STARTPTS[{label}]"
        )
        mix_labels.append(f"[{label}]")

    n_inputs = len(mix_labels)
    filter_parts.append(
        f"{''.join(mix_labels)}amix=inputs={n_inputs}:duration=longest:normalize=0[out]"
    )
    argv.extend(
        [
            "-filter_complex",
            ";".join(filter_parts),
            "-map",
            "[out]",
            "-t",
            f"{duration:.3f}",
            "-c:a",
            "pcm_s16le",
            str(output_wav),
        ]
    )
    run_command(
        argv,
        timeout_seconds=media.timeout_seconds,
        max_stderr_bytes=media.max_stderr_bytes,
    )
    return output_wav


def render_dubbed_video(
    *,
    input_video: Path,
    dubbed_audio: Path,
    subtitles_ass: Path,
    output_mp4: Path,
    media: MediaToolConfig,
) -> Path:
    """Render H.264/AAC MP4 with burned-in ASS subtitles and dubbed audio."""
    output_mp4.parent.mkdir(parents=True, exist_ok=True)
    # Run with cwd=subtitle parent so the ass filter can use a relative filename.
    # Absolute Windows paths break FFmpeg's `ass=` option parser (colon delimiters).
    work_dir = subtitles_ass.parent.resolve()
    if subtitles_ass.resolve().parent != work_dir:
        raise MediaToolError("subtitles file must live under the render working directory")
    argv = [
        media.ffmpeg_path,
        "-y",
        "-i",
        str(input_video.resolve()),
        "-i",
        str(dubbed_audio.resolve()),
        "-vf",
        f"ass={subtitles_ass.name}",
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-c:v",
        "libx264",
        "-preset",
        "veryfast",
        "-crf",
        "23",
        "-c:a",
        "aac",
        "-b:a",
        "128k",
        "-shortest",
        str(output_mp4.resolve()),
    ]
    run_command(
        argv,
        timeout_seconds=media.timeout_seconds,
        max_stderr_bytes=media.max_stderr_bytes,
        cwd=work_dir,
    )
    return output_mp4


def create_synthetic_video(
    output_path: Path,
    *,
    duration_seconds: float,
    width: int,
    height: int,
    media: MediaToolConfig,
) -> Path:
    """Create a deterministic test video with a test pattern and sine audio."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    duration = max(duration_seconds, 0.1)
    argv = [
        media.ffmpeg_path,
        "-y",
        "-f",
        "lavfi",
        "-i",
        f"testsrc=duration={duration:.3f}:size={width}x{height}:rate=24",
        "-f",
        "lavfi",
        "-i",
        f"sine=frequency=440:sample_rate=16000:duration={duration:.3f}",
        "-c:v",
        "libx264",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-shortest",
        str(output_path),
    ]
    run_command(
        argv,
        timeout_seconds=media.timeout_seconds,
        max_stderr_bytes=media.max_stderr_bytes,
    )
    return output_path
