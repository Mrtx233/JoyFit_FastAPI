"""Pillow、真实文件、故障清理和独立进程文件锁验收。"""

from __future__ import annotations

import errno
import io
import multiprocessing
import os
import struct
import sys
import zlib
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, BinaryIO

import pytest
from PIL import Image, PngImagePlugin

from app.core.errors import ApiError
from app.services import image_storage
from app.services.image_storage import (
    MAX_IMAGE_BYTES,
    decode_image,
    directory_usage,
    publish_image,
    read_image,
    storage_lock,
    validate_image_id,
)


def _png(size: tuple[int, int] = (2, 3)) -> bytes:
    stream = io.BytesIO()
    with Image.new("RGB", size, "white") as image:
        image.save(stream, format="PNG")
    return stream.getvalue()


def _resize_png_header(data: bytes, width: int, height: int) -> bytes:
    header = struct.pack(">II", width, height) + data[24:29]
    checksum = struct.pack(">I", zlib.crc32(b"IHDR" + header))
    return data[:16] + header + checksum + data[33:]


@pytest.fixture
def avatar_dir(tmp_path: Path) -> Path:
    directory = tmp_path / "uploads" / "avatar"
    directory.mkdir(parents=True)
    return directory


@pytest.mark.parametrize(
    ("mode", "image_format"), [("RGBA", "PNG"), ("P", "PNG"), ("CMYK", "JPEG")]
)
def test_decode_real_images_reencodes_pixels_and_discards_metadata(
    mode: str, image_format: str
) -> None:
    stream = io.BytesIO()
    with Image.new(mode, (5, 7)) as image:
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Secret", "synthetic hidden text")
        image.save(
            stream,
            format=image_format,
            pnginfo=metadata,
            exif=Image.Exif(),
            icc_profile=b"synthetic hidden profile",
        )
    result = decode_image(io.BytesIO(stream.getvalue()))
    assert (result.width, result.height) == (5, 7)
    assert result.content_type == ("image/png" if image_format == "PNG" else "image/jpeg")
    assert result.extension == (".png" if image_format == "PNG" else ".jpg")
    with Image.open(io.BytesIO(result.data)) as decoded:
        decoded.load()
        assert "Secret" not in decoded.info and "icc_profile" not in decoded.info
        assert not decoded.getexif()
        assert decoded.mode == ("RGBA" if mode == "RGBA" else "RGB")
    assert b"synthetic hidden" not in result.data


def test_jpeg_orientation_is_applied_before_metadata_removal() -> None:
    stream = io.BytesIO()
    exif = Image.Exif()
    exif[274] = 6
    with Image.new("RGB", (5, 7)) as image:
        image.save(stream, format="JPEG", exif=exif)
    result = decode_image(io.BytesIO(stream.getvalue()))
    assert (result.width, result.height) == (7, 5)
    with Image.open(io.BytesIO(result.data)) as decoded:
        assert not decoded.getexif()


@pytest.mark.parametrize("raw", [b"", b"<html>fake image</html>", b"<svg></svg>", _png()[:-20]])
def test_empty_fake_or_truncated_images_are_415(raw: bytes) -> None:
    with pytest.raises(ApiError) as error:
        decode_image(io.BytesIO(raw))
    assert error.value.status_code == 415


def test_non_png_jpeg_content_is_rejected_despite_decodable_pixels() -> None:
    stream = io.BytesIO()
    with Image.new("RGB", (2, 3)) as image:
        image.save(stream, format="GIF")
    with pytest.raises(ApiError) as error:
        decode_image(io.BytesIO(stream.getvalue()))
    assert error.value.status_code == 415


def test_animated_png_is_rejected() -> None:
    stream = io.BytesIO()
    with Image.new("RGB", (2, 3), "white") as first, Image.new("RGB", (2, 3), "black") as second:
        first.save(stream, format="PNG", save_all=True, append_images=[second], duration=10)
    with pytest.raises(ApiError) as error:
        decode_image(io.BytesIO(stream.getvalue()))
    assert error.value.status_code == 415


@pytest.mark.parametrize("size", [(4097, 1), (1, 4097), (4001, 4000), (100_000, 100_000)])
def test_header_limits_are_checked_before_pixel_decode(
    size: tuple[int, int], monkeypatch: pytest.MonkeyPatch
) -> None:
    def unexpected_load(self: Image.Image, *args: Any, **kwargs: Any) -> None:
        raise AssertionError("oversized image reached pixel decoding")

    raw = _resize_png_header(_png(), *size)
    monkeypatch.setattr(Image.Image, "load", unexpected_load)
    with pytest.raises(ApiError) as error:
        decode_image(io.BytesIO(raw))
    assert error.value.status_code == 400


@pytest.mark.parametrize("size", [(4096, 1), (4000, 4000)])
def test_exact_edge_and_total_pixel_boundaries_are_accepted(size: tuple[int, int]) -> None:
    result = decode_image(io.BytesIO(_png(size)))
    assert (result.width, result.height) == size


def test_original_file_exact_five_mib_accepted_and_one_more_byte_rejected() -> None:
    raw = _png()
    exact = raw + bytes(MAX_IMAGE_BYTES - len(raw))
    result = decode_image(io.BytesIO(exact))
    assert len(result.data) < len(raw) + 10
    with pytest.raises(ApiError) as error:
        decode_image(io.BytesIO(exact + b"x"))
    assert error.value.status_code == 413


def test_input_stream_is_read_in_bounded_chunks() -> None:
    class BoundedStream(io.BytesIO):
        def read(self, size: int | None = -1, /) -> bytes:
            assert size is not None and 0 < size <= 65536
            return super().read(size)

    assert decode_image(BoundedStream(_png())).width == 2


def test_encoded_output_size_is_independently_limited(monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _png()
    monkeypatch.setattr(image_storage, "MAX_IMAGE_BYTES", len(raw))

    def oversized_save(self: Image.Image, stream: BinaryIO, **kwargs: Any) -> None:
        stream.write(bytes(len(raw) + 1))

    monkeypatch.setattr(Image.Image, "save", oversized_save)
    with pytest.raises(ApiError) as error:
        decode_image(io.BytesIO(raw))
    assert error.value.status_code == 413


@pytest.mark.parametrize(
    "image_id",
    [
        "../other.png",
        ".hidden.png",
        "a/b.png",
        "a\\b.png",
        "%2e.png",
        "a?.png",
        "a.html",
        "a\x00.png",
    ],
)
def test_static_identifiers_reject_paths_hidden_files_and_unknown_suffixes(
    avatar_dir: Path, image_id: str
) -> None:
    assert not validate_image_id(image_id)
    with pytest.raises(ApiError) as error:
        read_image(avatar_dir, image_id)
    assert error.value.status_code == 404


def test_static_reads_old_original_bytes_with_actual_type_and_missing_is_404(
    avatar_dir: Path,
) -> None:
    raw = _png()
    (avatar_dir / "old-name.JPG").write_bytes(raw)
    assert read_image(avatar_dir, "old-name.JPG") == (raw, "image/png")
    with pytest.raises(ApiError) as error:
        read_image(avatar_dir, "missing.png")
    assert error.value.status_code == 404


@pytest.mark.parametrize("kind", ["fake", "directory", "symlink", "parent_symlink", "fifo"])
def test_static_reads_reject_non_images_nonregular_files_and_links(
    avatar_dir: Path, tmp_path: Path, kind: str
) -> None:
    candidate = avatar_dir / "unsafe.png"
    if kind == "fake":
        candidate.write_bytes(b"<html>fake</html>")
    elif kind == "directory":
        candidate.mkdir()
    elif kind == "symlink":
        outside = tmp_path / "outside.png"
        outside.write_bytes(_png())
        candidate.symlink_to(outside)
    elif kind == "parent_symlink":
        linked = tmp_path / "linked"
        linked.symlink_to(avatar_dir, target_is_directory=True)
        candidate.write_bytes(_png())
        avatar_dir = linked
    elif hasattr(os, "mkfifo"):
        os.mkfifo(candidate)
    else:
        pytest.skip("FIFO is unavailable on this platform")
    with pytest.raises(ApiError) as error:
        read_image(avatar_dir, "unsafe.png")
    assert error.value.status_code == 404


def test_usage_counts_legacy_and_pending_bytes_without_in_memory_state(avatar_dir: Path) -> None:
    (avatar_dir / "old.jpg").write_bytes(b"123")
    (avatar_dir / ".pending-leftover").write_bytes(b"12345")
    assert directory_usage(avatar_dir) == (8, 2)
    (avatar_dir / "another.png").write_bytes(b"x")
    assert directory_usage(avatar_dir) == (9, 3)


@pytest.mark.parametrize("kind", ["symlink", "directory"])
def test_usage_refuses_unsafe_entries(avatar_dir: Path, kind: str) -> None:
    entry = avatar_dir / "unsafe"
    if kind == "symlink":
        entry.symlink_to(avatar_dir / "not-existing")
    else:
        entry.mkdir()
    with pytest.raises(ApiError) as error:
        directory_usage(avatar_dir)
    assert error.value.status_code == 503


def test_publish_is_readable_atomic_and_does_not_overwrite_existing_file(avatar_dir: Path) -> None:
    raw = _png()
    with storage_lock(avatar_dir):
        publish_image(avatar_dir, "new.png", raw)
    assert read_image(avatar_dir, "new.png") == (raw, "image/png")
    assert list(avatar_dir.iterdir()) == [avatar_dir / "new.png"]
    with storage_lock(avatar_dir), pytest.raises(ApiError) as error:
        publish_image(avatar_dir, "new.png", b"replacement")
    assert error.value.status_code == 409
    assert (avatar_dir / "new.png").read_bytes() == raw


@pytest.mark.parametrize("error_code", [errno.ENOSPC, errno.EDQUOT, errno.EIO])
def test_publish_failure_cleans_temporary_files_and_has_safe_status(
    avatar_dir: Path, monkeypatch: pytest.MonkeyPatch, error_code: int
) -> None:
    def fail_replace(source: Path, destination: Path) -> None:
        raise OSError(error_code, "synthetic secret physical path")

    monkeypatch.setattr(os, "replace", fail_replace)
    with storage_lock(avatar_dir), pytest.raises(ApiError) as error:
        publish_image(avatar_dir, "never.png", _png())
    assert error.value.status_code == (507 if error_code in {errno.ENOSPC, errno.EDQUOT} else 503)
    assert "synthetic" not in str(error.value)
    assert list(avatar_dir.iterdir()) == []


@pytest.mark.parametrize("failure_call", [1, 2])
def test_file_and_directory_sync_failures_clean_temporary_and_published_files(
    avatar_dir: Path, monkeypatch: pytest.MonkeyPatch, failure_call: int
) -> None:
    if failure_call == 2 and sys.platform == "win32":
        pytest.skip("Windows has no portable directory-fsync API")
    original = os.fsync
    calls = 0

    def fail_sync(descriptor: int) -> None:
        nonlocal calls
        calls += 1
        if calls == failure_call:
            raise OSError(errno.ENOSPC, "synthetic sync failure")
        original(descriptor)

    # Acquire the real lock before fault injection so the injected call is
    # specifically file fsync or directory fsync in the publish operation.
    with storage_lock(avatar_dir):
        monkeypatch.setattr(os, "fsync", fail_sync)
        with pytest.raises(ApiError) as error:
            publish_image(avatar_dir, "never.png", _png())
    assert error.value.status_code == 507
    assert list(avatar_dir.iterdir()) == []


def _hold_lock(directory: str, ready: Any, release: Any) -> None:
    with storage_lock(Path(directory)):
        ready.set()
        assert release.wait(timeout=10)


@contextmanager
def _independent_lock_holder(avatar_dir: Path) -> Iterator[None]:
    context = multiprocessing.get_context("spawn")
    ready, release = context.Event(), context.Event()
    process = context.Process(target=_hold_lock, args=(str(avatar_dir), ready, release))
    process.start()
    try:
        assert ready.wait(timeout=10)
        yield
    finally:
        release.set()
        process.join(timeout=10)
        if process.is_alive():
            process.terminate()
            process.join(timeout=10)
        assert process.exitcode == 0


def test_file_lock_serializes_independent_processes_with_bounded_wait(avatar_dir: Path) -> None:
    with (
        _independent_lock_holder(avatar_dir),
        pytest.raises(ApiError) as error,
        storage_lock(avatar_dir, timeout_seconds=0.05),
    ):
        pytest.fail("two processes acquired the same exclusive lock")
    assert error.value.status_code == 503
    with storage_lock(avatar_dir, timeout_seconds=0.1):
        assert directory_usage(avatar_dir) == (0, 0)
    assert (avatar_dir.parent / ".image-storage.lock").is_file()


def test_lock_rejects_symbolic_link_file(avatar_dir: Path, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.write_bytes(b"must stay intact")
    (avatar_dir.parent / ".image-storage.lock").symlink_to(outside)
    with pytest.raises(ApiError) as error, storage_lock(avatar_dir):
        pytest.fail("followed symbolic link lock file")
    assert error.value.status_code == 503
    assert outside.read_bytes() == b"must stay intact"
