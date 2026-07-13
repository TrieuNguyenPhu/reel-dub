"""Local proof-of-concept video localization pipeline."""

from __future__ import annotations

import json
import logging
from collections.abc import Callable
from pathlib import Path
from typing import Any

from video_processor.checkpoint import is_checkpoint_valid, save_checkpoint
from video_processor.config import PipelineConfig
from video_processor.exceptions import JobInterrupted, PipelineError
from video_processor.hashing import file_sha256, stable_json_sha256
from video_processor.media import (
    build_dubbed_timeline,
    extract_mono_16k_audio,
    render_dubbed_video,
)
from video_processor.models import MediaProbeInfo, PipelineResult
from video_processor.providers import (
    AsrProvider,
    FakeAsrProvider,
    FakeTranslationProvider,
    FakeTtsProvider,
    TranslationProvider,
    TtsProvider,
    read_segments_json,
    write_segments_json,
)
from video_processor.status import JobStatus
from video_processor.subtitles import generate_ass_subtitles
from video_processor.validation import validate_media

logger = logging.getLogger(__name__)

StageProgressCallback = Callable[[str, int], None]
ShouldContinueCallback = Callable[[], bool]

STAGE_VALIDATE = "validate"
STAGE_EXTRACT_AUDIO = "extract_audio"
STAGE_ASR = "asr"
STAGE_TRANSLATE = "translate"
STAGE_TTS = "tts"
STAGE_SUBTITLES = "subtitles"
STAGE_TIMELINE = "timeline"
STAGE_RENDER = "render"
STAGE_RESULT = "result"

ALL_STAGES = [
    STAGE_VALIDATE,
    STAGE_EXTRACT_AUDIO,
    STAGE_ASR,
    STAGE_TRANSLATE,
    STAGE_TTS,
    STAGE_SUBTITLES,
    STAGE_TIMELINE,
    STAGE_RENDER,
    STAGE_RESULT,
]

STAGE_PROGRESS: dict[str, int] = {
    STAGE_VALIDATE: 10,
    STAGE_EXTRACT_AUDIO: 20,
    STAGE_ASR: 35,
    STAGE_TRANSLATE: 50,
    STAGE_TTS: 65,
    STAGE_SUBTITLES: 75,
    STAGE_TIMELINE: 85,
    STAGE_RENDER: 95,
    STAGE_RESULT: 100,
}


class LocalizationPipeline:
    """Orchestrates localization stages with hash-verified checkpoints."""

    def __init__(
        self,
        *,
        config: PipelineConfig | None = None,
        asr: AsrProvider | None = None,
        translator: TranslationProvider | None = None,
        tts: TtsProvider | None = None,
        on_stage: StageProgressCallback | None = None,
        should_continue: ShouldContinueCallback | None = None,
    ) -> None:
        self.config = config or PipelineConfig()
        self.asr = asr or FakeAsrProvider()
        self.translator = translator or FakeTranslationProvider()
        self.tts = tts or FakeTtsProvider(self.config.media)
        self._on_stage = on_stage
        self._should_continue = should_continue

    def run(self, *, video_path: Path, job_id: str, work_dir: Path) -> PipelineResult:
        video_path = video_path.resolve()
        work_dir = work_dir.resolve()
        work_dir.mkdir(parents=True, exist_ok=True)
        (work_dir / "tts").mkdir(parents=True, exist_ok=True)

        stages_completed: list[str] = []

        probe = self._stage_validate(video_path, work_dir)
        stages_completed.append(STAGE_VALIDATE)

        audio_path = self._stage_extract_audio(video_path, work_dir)
        stages_completed.append(STAGE_EXTRACT_AUDIO)

        transcript_path = self._stage_asr(audio_path, work_dir)
        stages_completed.append(STAGE_ASR)

        translated_path = self._stage_translate(transcript_path, work_dir)
        stages_completed.append(STAGE_TRANSLATE)

        tts_manifest = self._stage_tts(translated_path, work_dir)
        stages_completed.append(STAGE_TTS)

        subtitles_path = self._stage_subtitles(translated_path, work_dir)
        stages_completed.append(STAGE_SUBTITLES)

        dubbed_audio = self._stage_timeline(translated_path, tts_manifest, probe, work_dir)
        stages_completed.append(STAGE_TIMELINE)

        output_video = self._stage_render(video_path, dubbed_audio, subtitles_path, work_dir)
        stages_completed.append(STAGE_RENDER)

        segments = read_segments_json(translated_path)
        result = PipelineResult(
            job_id=job_id,
            status=JobStatus.COMPLETED,
            source_language=self.config.source_language,
            target_language=self.config.target_language,
            stages_completed=stages_completed + [STAGE_RESULT],
            input_video=str(video_path),
            work_dir=str(work_dir),
            extracted_audio=str(audio_path),
            transcript_path=str(transcript_path),
            translated_path=str(translated_path),
            tts_manifest_path=str(tts_manifest),
            subtitles_path=str(subtitles_path),
            dubbed_audio_path=str(dubbed_audio),
            output_video=str(output_video),
            result_path=str(work_dir / "result.json"),
            segments=segments,
            probe=probe,
        )
        self._stage_result(result, work_dir)
        return result

    def _emit(self, stage: str) -> None:
        self._ensure_continue()
        if self._on_stage is not None:
            self._on_stage(stage, STAGE_PROGRESS.get(stage, 0))

    def _ensure_continue(self) -> None:
        if self._should_continue is not None and not self._should_continue():
            raise JobInterrupted("worker interrupted before stage execution")

    def _stage_validate(self, video_path: Path, work_dir: Path) -> MediaProbeInfo:
        self._emit(STAGE_VALIDATE)
        input_hashes = {"video": file_sha256(video_path)}
        probe_path = work_dir / "probe.json"
        if is_checkpoint_valid(work_dir, STAGE_VALIDATE, input_hashes) and probe_path.exists():
            logger.info("skipping %s (valid checkpoint)", STAGE_VALIDATE)
            return MediaProbeInfo.model_validate_json(probe_path.read_text(encoding="utf-8"))

        probe = validate_media(video_path, self.config)
        probe_path.write_text(probe.model_dump_json(indent=2), encoding="utf-8")
        save_checkpoint(
            work_dir,
            stage=STAGE_VALIDATE,
            input_hashes=input_hashes,
            outputs={"probe": "probe.json"},
            metadata={"container": probe.container},
        )
        return probe

    def _stage_extract_audio(self, video_path: Path, work_dir: Path) -> Path:
        self._emit(STAGE_EXTRACT_AUDIO)
        input_hashes = {"video": file_sha256(video_path)}
        audio_rel = "audio_16k_mono.wav"
        audio_path = work_dir / audio_rel
        if is_checkpoint_valid(work_dir, STAGE_EXTRACT_AUDIO, input_hashes):
            logger.info("skipping %s (valid checkpoint)", STAGE_EXTRACT_AUDIO)
            return audio_path

        extract_mono_16k_audio(video_path, audio_path, self.config.media)
        save_checkpoint(
            work_dir,
            stage=STAGE_EXTRACT_AUDIO,
            input_hashes=input_hashes,
            outputs={"audio": audio_rel},
        )
        return audio_path

    def _stage_asr(self, audio_path: Path, work_dir: Path) -> Path:
        self._emit(STAGE_ASR)
        input_hashes = {
            "audio": file_sha256(audio_path),
            "language": stable_json_sha256(self.config.source_language),
        }
        transcript_rel = "transcript.json"
        transcript_path = work_dir / transcript_rel
        if is_checkpoint_valid(work_dir, STAGE_ASR, input_hashes):
            logger.info("skipping %s (valid checkpoint)", STAGE_ASR)
            return transcript_path

        segments = self.asr.transcribe(audio_path, language=self.config.source_language)
        write_segments_json(transcript_path, segments)
        save_checkpoint(
            work_dir,
            stage=STAGE_ASR,
            input_hashes=input_hashes,
            outputs={"transcript": transcript_rel},
            metadata={"segment_count": len(segments)},
        )
        return transcript_path

    def _stage_translate(self, transcript_path: Path, work_dir: Path) -> Path:
        self._emit(STAGE_TRANSLATE)
        input_hashes = {
            "transcript": file_sha256(transcript_path),
            "source_language": stable_json_sha256(self.config.source_language),
            "target_language": stable_json_sha256(self.config.target_language),
            "rewrite_enabled": stable_json_sha256(self.config.rewrite_enabled),
        }
        translated_rel = "translated.json"
        translated_path = work_dir / translated_rel
        if is_checkpoint_valid(work_dir, STAGE_TRANSLATE, input_hashes):
            logger.info("skipping %s (valid checkpoint)", STAGE_TRANSLATE)
            return translated_path

        source_segments = read_segments_json(transcript_path)
        translated = self.translator.translate_segments(
            source_segments,
            source_language=self.config.source_language,
            target_language=self.config.target_language,
        )
        write_segments_json(translated_path, translated)
        save_checkpoint(
            work_dir,
            stage=STAGE_TRANSLATE,
            input_hashes=input_hashes,
            outputs={"translated": translated_rel},
            metadata={"segment_count": len(translated)},
        )
        return translated_path

    def _stage_tts(self, translated_path: Path, work_dir: Path) -> Path:
        self._emit(STAGE_TTS)
        input_hashes = {
            "translated": file_sha256(translated_path),
            "target_language": stable_json_sha256(self.config.target_language),
            "voice_id": stable_json_sha256(self.config.voice_id),
        }
        manifest_rel = "tts/manifest.json"
        manifest_path = work_dir / manifest_rel
        if is_checkpoint_valid(work_dir, STAGE_TTS, input_hashes):
            logger.info("skipping %s (valid checkpoint)", STAGE_TTS)
            return manifest_path

        segments = read_segments_json(translated_path)
        entries: list[dict[str, Any]] = []
        for segment in segments:
            self._ensure_continue()
            rel = f"tts/segment_{segment.index:04d}.wav"
            out = work_dir / rel
            duration_ms = max(segment.end_ms - segment.start_ms, 50)
            self.tts.synthesize_segment(
                segment.text,
                language=self.config.target_language,
                output_path=out,
                duration_ms=duration_ms,
            )
            entries.append(
                {
                    "index": segment.index,
                    "start_ms": segment.start_ms,
                    "end_ms": segment.end_ms,
                    "path": rel,
                }
            )
        manifest_path.write_text(json.dumps(entries, indent=2), encoding="utf-8")
        outputs = {"manifest": manifest_rel}
        for entry in entries:
            outputs[f"segment_{entry['index']}"] = str(entry["path"])
        save_checkpoint(
            work_dir,
            stage=STAGE_TTS,
            input_hashes=input_hashes,
            outputs=outputs,
            metadata={"segment_count": len(entries)},
        )
        return manifest_path

    def _stage_subtitles(self, translated_path: Path, work_dir: Path) -> Path:
        self._emit(STAGE_SUBTITLES)
        input_hashes = {
            "translated": file_sha256(translated_path),
            "subtitle_style": stable_json_sha256(self.config.subtitle_style),
        }
        subtitles_rel = "subtitles.ass"
        subtitles_path = work_dir / subtitles_rel
        if is_checkpoint_valid(work_dir, STAGE_SUBTITLES, input_hashes):
            logger.info("skipping %s (valid checkpoint)", STAGE_SUBTITLES)
            return subtitles_path

        segments = read_segments_json(translated_path)
        generate_ass_subtitles(segments, subtitles_path, title="ReelDub")
        save_checkpoint(
            work_dir,
            stage=STAGE_SUBTITLES,
            input_hashes=input_hashes,
            outputs={"subtitles": subtitles_rel},
        )
        return subtitles_path

    def _stage_timeline(
        self,
        translated_path: Path,
        tts_manifest: Path,
        probe: MediaProbeInfo,
        work_dir: Path,
    ) -> Path:
        self._emit(STAGE_TIMELINE)
        input_hashes = {
            "translated": file_sha256(translated_path),
            "tts_manifest": file_sha256(tts_manifest),
            "duration": stable_json_sha256(probe.duration_seconds),
        }
        dubbed_rel = "dubbed_timeline.wav"
        dubbed_path = work_dir / dubbed_rel
        if is_checkpoint_valid(work_dir, STAGE_TIMELINE, input_hashes):
            logger.info("skipping %s (valid checkpoint)", STAGE_TIMELINE)
            return dubbed_path

        entries = json.loads(tts_manifest.read_text(encoding="utf-8"))
        clips: list[tuple[int, Path]] = []
        for entry in entries:
            clips.append((int(entry["start_ms"]), work_dir / str(entry["path"])))
        build_dubbed_timeline(
            segment_audio_paths=clips,
            duration_seconds=probe.duration_seconds,
            output_wav=dubbed_path,
            media=self.config.media,
        )
        save_checkpoint(
            work_dir,
            stage=STAGE_TIMELINE,
            input_hashes=input_hashes,
            outputs={"dubbed_audio": dubbed_rel},
        )
        return dubbed_path

    def _stage_render(
        self,
        video_path: Path,
        dubbed_audio: Path,
        subtitles_path: Path,
        work_dir: Path,
    ) -> Path:
        self._emit(STAGE_RENDER)
        input_hashes = {
            "video": file_sha256(video_path),
            "dubbed_audio": file_sha256(dubbed_audio),
            "subtitles": file_sha256(subtitles_path),
        }
        output_rel = "output_dubbed.mp4"
        output_path = work_dir / output_rel
        if is_checkpoint_valid(work_dir, STAGE_RENDER, input_hashes):
            logger.info("skipping %s (valid checkpoint)", STAGE_RENDER)
            return output_path

        render_dubbed_video(
            input_video=video_path,
            dubbed_audio=dubbed_audio,
            subtitles_ass=subtitles_path,
            output_mp4=output_path,
            media=self.config.media,
        )
        save_checkpoint(
            work_dir,
            stage=STAGE_RENDER,
            input_hashes=input_hashes,
            outputs={"output_video": output_rel},
        )
        return output_path

    def _stage_result(self, result: PipelineResult, work_dir: Path) -> Path:
        self._emit(STAGE_RESULT)
        input_hashes = {
            "output_video": file_sha256(Path(result.output_video)),
            "translated": file_sha256(Path(result.translated_path)),
        }
        result_rel = "result.json"
        result_path = work_dir / result_rel
        if is_checkpoint_valid(work_dir, STAGE_RESULT, input_hashes):
            logger.info("skipping %s (valid checkpoint)", STAGE_RESULT)
            return result_path

        result_path.write_text(result.model_dump_json(indent=2), encoding="utf-8")
        save_checkpoint(
            work_dir,
            stage=STAGE_RESULT,
            input_hashes=input_hashes,
            outputs={"result": result_rel},
        )
        return result_path


def run_pipeline(
    *,
    video_path: Path,
    job_id: str,
    work_dir: Path,
    config: PipelineConfig | None = None,
    asr: AsrProvider | None = None,
    translator: TranslationProvider | None = None,
    tts: TtsProvider | None = None,
    on_stage: StageProgressCallback | None = None,
    should_continue: ShouldContinueCallback | None = None,
) -> PipelineResult:
    """Convenience wrapper used by the CLI and tests."""
    if not job_id.strip():
        raise PipelineError("job_id must not be empty")
    pipeline = LocalizationPipeline(
        config=config,
        asr=asr,
        translator=translator,
        tts=tts,
        on_stage=on_stage,
        should_continue=should_continue,
    )
    return pipeline.run(video_path=video_path, job_id=job_id, work_dir=work_dir)
