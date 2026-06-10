"""End-to-end integration test using a synthetic FFmpeg video and fake providers."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from helpers import media_config, requires_ffmpeg
from video_processor.config import PipelineConfig
from video_processor.media import create_synthetic_video, probe_media
from video_processor.models import PipelineResult
from video_processor.pipeline import ALL_STAGES, run_pipeline


@requires_ffmpeg
@pytest.mark.integration
def test_full_pipeline_with_synthetic_video(tmp_path: Path) -> None:
    media = media_config()
    video = create_synthetic_video(
        tmp_path / "synthetic.mp4",
        duration_seconds=2.0,
        width=320,
        height=240,
        media=media,
    )
    probe = probe_media(video, media)
    assert probe.has_video and probe.has_audio
    assert probe.container == "mp4"

    work_dir = tmp_path / "job-work"
    result = run_pipeline(
        video_path=video,
        job_id="poc-integration-1",
        work_dir=work_dir,
        config=PipelineConfig(media=media, source_language="en", target_language="vi"),
    )

    assert isinstance(result, PipelineResult)
    assert result.status == "COMPLETED"
    assert result.job_id == "poc-integration-1"
    assert Path(result.output_video).exists()
    assert Path(result.result_path).exists()
    assert Path(result.extracted_audio).exists()
    assert Path(result.subtitles_path).exists()
    assert Path(result.dubbed_audio_path).exists()
    assert len(result.segments) >= 1
    assert all(stage in result.stages_completed for stage in ALL_STAGES)

    payload = json.loads(Path(result.result_path).read_text(encoding="utf-8"))
    assert payload["job_id"] == "poc-integration-1"
    assert payload["output_video"].endswith("output_dubbed.mp4")
    assert payload["segments"][0]["text"].startswith("[vi]")

    output_probe = probe_media(Path(result.output_video), media)
    assert output_probe.has_video
    assert output_probe.has_audio
    assert output_probe.container == "mp4"
