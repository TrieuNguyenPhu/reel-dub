"""ASS subtitle generation from translated timestamped segments."""

from __future__ import annotations

from pathlib import Path

from video_processor.models import TimestampedSegment


def _format_ass_time(ms: int) -> str:
    """Format milliseconds as ASS H:MM:SS.cs (centiseconds)."""
    if ms < 0:
        ms = 0
    total_cs = ms // 10
    hours = total_cs // 360_000
    minutes = (total_cs % 360_000) // 6_000
    seconds = (total_cs % 6_000) // 100
    centiseconds = total_cs % 100
    return f"{hours}:{minutes:02d}:{seconds:02d}.{centiseconds:02d}"


def escape_ass_text(text: str) -> str:
    """Escape characters that are special inside ASS dialogue text."""
    return text.replace("\\", r"\\").replace("{", r"\{").replace("}", r"\}").replace("\n", r"\N")


def generate_ass_subtitles(
    segments: list[TimestampedSegment],
    output_path: Path,
    *,
    title: str = "ReelDub",
) -> Path:
    """Write an ASS subtitle file for the given segments."""
    output_path.parent.mkdir(parents=True, exist_ok=True)
    style_format = (
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, "
        "BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, "
        "BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding"
    )
    style_line = (
        "Style: Default,Arial,48,&H00FFFFFF,&H000000FF,&H00000000,&H64000000,"
        "0,0,0,0,100,100,0,0,1,2,1,2,40,40,40,1"
    )
    header = "\n".join(
        [
            "[Script Info]",
            f"Title: {title}",
            "ScriptType: v4.00+",
            "WrapStyle: 0",
            "ScaledBorderAndShadow: yes",
            "YCbCr Matrix: None",
            "",
            "[V4+ Styles]",
            style_format,
            style_line,
            "",
            "[Events]",
            "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
        ]
    )
    lines = [header, ""]
    for segment in segments:
        start = _format_ass_time(segment.start_ms)
        end = _format_ass_time(segment.end_ms)
        text = escape_ass_text(segment.text)
        lines.append(f"Dialogue: 0,{start},{end},Default,,0,0,0,,{text}")
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output_path
