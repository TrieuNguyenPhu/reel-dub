"""CLI entrypoint for the local video localization POC."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from video_processor.config import MediaToolConfig, PipelineConfig, PipelineLimits
from video_processor.exceptions import VideoProcessorError
from video_processor.pipeline import run_pipeline


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="video-processor",
        description="Local proof-of-concept video localization pipeline (fake providers).",
    )
    parser.add_argument("--video", required=True, type=Path, help="Path to the input video file")
    parser.add_argument("--job-id", required=True, help="Job identifier written into result.json")
    parser.add_argument(
        "--work-dir",
        required=True,
        type=Path,
        help="Working directory for intermediates, checkpoints, and outputs",
    )
    parser.add_argument("--source-language", default="en")
    parser.add_argument("--target-language", default="vi")
    parser.add_argument("--ffmpeg-path", default="ffmpeg")
    parser.add_argument("--ffprobe-path", default="ffprobe")
    parser.add_argument("--max-duration-seconds", type=float, default=600.0)
    parser.add_argument("--max-width", type=int, default=1920)
    parser.add_argument("--max-height", type=int, default=1080)
    parser.add_argument("--max-file-size-bytes", type=int, default=500 * 1024 * 1024)
    parser.add_argument("--timeout-seconds", type=float, default=300.0)
    parser.add_argument("-v", "--verbose", action="store_true")
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(levelname)s %(name)s: %(message)s",
    )

    config = PipelineConfig(
        source_language=args.source_language,
        target_language=args.target_language,
        limits=PipelineLimits(
            max_duration_seconds=args.max_duration_seconds,
            max_width=args.max_width,
            max_height=args.max_height,
            max_file_size_bytes=args.max_file_size_bytes,
        ),
        media=MediaToolConfig(
            ffmpeg_path=args.ffmpeg_path,
            ffprobe_path=args.ffprobe_path,
            timeout_seconds=args.timeout_seconds,
        ),
    )

    try:
        result = run_pipeline(
            video_path=args.video,
            job_id=args.job_id,
            work_dir=args.work_dir,
            config=config,
        )
    except VideoProcessorError as exc:
        logging.error("%s", exc)
        return 1

    print(result.model_dump_json(indent=2))
    print(f"\nWrote result to {result.result_path}", file=sys.stderr)
    print(f"Output video: {result.output_video}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
