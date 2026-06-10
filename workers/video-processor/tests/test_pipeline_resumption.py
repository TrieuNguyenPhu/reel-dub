"""Pipeline resumption and checkpoint invalidation tests (requires FFmpeg)."""

from __future__ import annotations

import json
from pathlib import Path

from helpers import media_config, requires_ffmpeg
from video_processor.checkpoint import load_checkpoint
from video_processor.config import PipelineConfig
from video_processor.hashing import file_sha256
from video_processor.media import create_synthetic_video
from video_processor.pipeline import STAGE_SUBTITLES, STAGE_TRANSLATE, run_pipeline


@requires_ffmpeg
def test_pipeline_resumes_using_valid_checkpoints(tmp_path: Path) -> None:
    media = media_config()
    video = create_synthetic_video(
        tmp_path / "input.mp4",
        duration_seconds=1.5,
        width=320,
        height=240,
        media=media,
    )
    work_dir = tmp_path / "work"
    config = PipelineConfig(media=media)

    first = run_pipeline(video_path=video, job_id="job-resume-1", work_dir=work_dir, config=config)
    translate_checkpoint = load_checkpoint(work_dir, STAGE_TRANSLATE)
    assert translate_checkpoint is not None
    first_created = translate_checkpoint.created_at
    first_output_mtime = Path(first.output_video).stat().st_mtime_ns

    second = run_pipeline(video_path=video, job_id="job-resume-1", work_dir=work_dir, config=config)
    translate_checkpoint_again = load_checkpoint(work_dir, STAGE_TRANSLATE)
    assert translate_checkpoint_again is not None
    assert translate_checkpoint_again.created_at == first_created
    assert Path(second.output_video).stat().st_mtime_ns == first_output_mtime
    assert second.status == "COMPLETED"


@requires_ffmpeg
def test_stage_reruns_when_input_hash_changes_even_if_outputs_exist(tmp_path: Path) -> None:
    media = media_config()
    video = create_synthetic_video(
        tmp_path / "input.mp4",
        duration_seconds=1.2,
        width=320,
        height=240,
        media=media,
    )
    work_dir = tmp_path / "work"
    config = PipelineConfig(media=media)
    run_pipeline(video_path=video, job_id="job-invalidate", work_dir=work_dir, config=config)

    translated = work_dir / "translated.json"
    subtitles = work_dir / "subtitles.ass"
    assert translated.exists() and subtitles.exists()
    old_sub_hash = file_sha256(subtitles)
    old_checkpoint = load_checkpoint(work_dir, STAGE_SUBTITLES)
    assert old_checkpoint is not None

    # Mutate translation output; subtitle file still exists on disk.
    payload = json.loads(translated.read_text(encoding="utf-8"))
    payload[0]["text"] = "CHANGED TRANSLATION"
    translated.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    run_pipeline(video_path=video, job_id="job-invalidate", work_dir=work_dir, config=config)
    new_checkpoint = load_checkpoint(work_dir, STAGE_SUBTITLES)
    assert new_checkpoint is not None
    assert new_checkpoint.created_at != old_checkpoint.created_at
    assert new_checkpoint.input_hashes["translated"] == file_sha256(translated)
    assert file_sha256(subtitles) != old_sub_hash
    assert "CHANGED TRANSLATION" in subtitles.read_text(encoding="utf-8")


@requires_ffmpeg
def test_does_not_skip_stage_when_only_output_file_exists(tmp_path: Path) -> None:
    media = media_config()
    video = create_synthetic_video(
        tmp_path / "input.mp4",
        duration_seconds=1.0,
        width=320,
        height=240,
        media=media,
    )
    work_dir = tmp_path / "work"
    config = PipelineConfig(media=media)
    run_pipeline(video_path=video, job_id="job-orphan", work_dir=work_dir, config=config)

    checkpoint_file = work_dir / "checkpoints" / f"{STAGE_SUBTITLES}.json"
    assert checkpoint_file.exists()
    checkpoint_file.unlink()
    # Leave subtitles.ass in place — without checkpoint + hashes it must be regenerated.
    before = (work_dir / "subtitles.ass").read_text(encoding="utf-8")
    (work_dir / "subtitles.ass").write_text(before + "\n; orphan\n", encoding="utf-8")

    run_pipeline(video_path=video, job_id="job-orphan", work_dir=work_dir, config=config)
    assert load_checkpoint(work_dir, STAGE_SUBTITLES) is not None
    assert "; orphan" not in (work_dir / "subtitles.ass").read_text(encoding="utf-8")
