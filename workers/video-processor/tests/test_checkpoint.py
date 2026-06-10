from pathlib import Path

from video_processor.checkpoint import is_checkpoint_valid, save_checkpoint
from video_processor.hashing import content_sha256, file_sha256


def test_checkpoint_valid_when_hashes_and_outputs_match(tmp_path: Path) -> None:
    output = tmp_path / "out.txt"
    output.write_text("ok", encoding="utf-8")
    input_file = tmp_path / "in.bin"
    input_file.write_bytes(b"abc")
    hashes = {"input": file_sha256(input_file)}

    save_checkpoint(
        tmp_path,
        stage="demo",
        input_hashes=hashes,
        outputs={"out": "out.txt"},
    )
    assert is_checkpoint_valid(tmp_path, "demo", hashes) is True


def test_checkpoint_invalid_when_input_hash_changes(tmp_path: Path) -> None:
    output = tmp_path / "out.txt"
    output.write_text("ok", encoding="utf-8")
    input_file = tmp_path / "in.bin"
    input_file.write_bytes(b"abc")
    hashes = {"input": file_sha256(input_file)}
    save_checkpoint(
        tmp_path,
        stage="demo",
        input_hashes=hashes,
        outputs={"out": "out.txt"},
    )

    input_file.write_bytes(b"changed")
    new_hashes = {"input": file_sha256(input_file)}
    assert is_checkpoint_valid(tmp_path, "demo", new_hashes) is False
    # Original hashes still appear to match metadata, but call uses current expected hashes.
    assert is_checkpoint_valid(tmp_path, "demo", hashes) is True


def test_checkpoint_not_skipped_on_file_existence_alone(tmp_path: Path) -> None:
    """Outputs can exist without a matching checkpoint/hash — must not be considered valid."""
    output = tmp_path / "out.txt"
    output.write_text("orphaned", encoding="utf-8")
    expected = {"input": content_sha256("whatever")}
    assert is_checkpoint_valid(tmp_path, "demo", expected) is False


def test_checkpoint_invalid_when_output_missing(tmp_path: Path) -> None:
    hashes = {"input": content_sha256("x")}
    save_checkpoint(
        tmp_path,
        stage="demo",
        input_hashes=hashes,
        outputs={"out": "missing.txt"},
    )
    assert is_checkpoint_valid(tmp_path, "demo", hashes) is False
