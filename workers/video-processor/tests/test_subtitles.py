from pathlib import Path

from video_processor.models import TimestampedSegment
from video_processor.subtitles import escape_ass_text, generate_ass_subtitles


def test_escape_ass_text() -> None:
    assert escape_ass_text(r"a{b}c\d") == r"a\{b\}c\\d"
    assert escape_ass_text("line1\nline2") == r"line1\Nline2"


def test_generate_ass_subtitles_contains_dialogue(tmp_path: Path) -> None:
    segments = [
        TimestampedSegment(index=0, start_ms=0, end_ms=1500, text="Hello"),
        TimestampedSegment(index=1, start_ms=1600, end_ms=3000, text="World"),
    ]
    out = generate_ass_subtitles(segments, tmp_path / "subs.ass")
    content = out.read_text(encoding="utf-8")
    assert "[Script Info]" in content
    assert "Dialogue: 0,0:00:00.00,0:00:01.50,Default,,0,0,0,,Hello" in content
    assert "Dialogue: 0,0:00:01.60,0:00:03.00,Default,,0,0,0,,World" in content
