"""Compatibility helpers retained from the initial scaffold."""

from __future__ import annotations


def probe_command(input_path: str, *, ffprobe_path: str = "ffprobe") -> list[str]:
    """Return an FFprobe argument array (never a shell string)."""
    return [
        ffprobe_path,
        "-v",
        "error",
        "-show_format",
        "-show_streams",
        "-of",
        "json",
        input_path,
    ]


def main() -> None:
    """Delegate to the CLI module."""
    from video_processor.cli import main as cli_main

    raise SystemExit(cli_main())


if __name__ == "__main__":
    main()
