"""真实图片验证及本地不可变文件存储；同步调用必须位于工作线程。"""

from __future__ import annotations

import errno
import io
import os
import re
import stat
import sys
import time
from collections.abc import Buffer, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO
from uuid import uuid4

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.errors import ApiError

MAX_IMAGE_BYTES = 5 * 1024 * 1024
MAX_EDGE = 4096
MAX_PIXELS = 16_000_000
_CHUNK_SIZE = 64 * 1024
_IMAGE_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,199}\.(?:png|jpe?g)", re.IGNORECASE)
_CAPACITY_ERRORS = frozenset({errno.ENOSPC, errno.EDQUOT})


@dataclass(frozen=True, slots=True)
class EncodedImage:
    data: bytes
    content_type: str
    width: int
    height: int
    extension: str


class _LimitedBuffer(io.BytesIO):
    def write(self, data: Buffer, /) -> int:
        if self.tell() + memoryview(data).nbytes > MAX_IMAGE_BYTES:
            raise ApiError(413)
        return super().write(data)


def _bounded_read(stream: BinaryIO) -> bytes:
    data = bytearray()
    while True:
        chunk = stream.read(min(_CHUNK_SIZE, MAX_IMAGE_BYTES + 1 - len(data)))
        if not chunk:
            return bytes(data)
        data.extend(chunk)
        if len(data) > MAX_IMAGE_BYTES:
            raise ApiError(413)


def _check_header(image: Image.Image) -> None:
    if image.format not in {"PNG", "JPEG"}:
        raise ApiError(415)
    width, height = image.size
    if width < 1 or height < 1 or max(width, height) > MAX_EDGE or width * height > MAX_PIXELS:
        raise ApiError(400)
    if getattr(image, "n_frames", 1) != 1:
        raise ApiError(415)


def _load_image(data: bytes) -> tuple[Image.Image, str]:
    try:
        with Image.open(io.BytesIO(data)) as probe:
            _check_header(probe)
            image_format = str(probe.format)
            probe.verify()
        with Image.open(io.BytesIO(data)) as image:
            _check_header(image)
            image.load()
            return ImageOps.exif_transpose(image), image_format
    except (Image.DecompressionBombError, Image.DecompressionBombWarning):
        raise ApiError(400) from None
    except (UnidentifiedImageError, OSError, SyntaxError, ValueError, EOFError):
        raise ApiError(415) from None


def decode_image(stream: BinaryIO) -> EncodedImage:
    """限制原字节、头尺寸及实际解码，创建无原始元数据的新图再重编码。"""
    raw = _bounded_read(stream)
    image, image_format = _load_image(raw)
    with image:
        mode = (
            "RGBA"
            if image_format == "PNG"
            and (image.mode in {"RGBA", "LA"} or "transparency" in image.info)
            else "RGB"
        )
        with image.convert(mode) as converted, Image.new(mode, image.size) as clean:
            clean.paste(converted)
            output = _LimitedBuffer()
            try:
                if image_format == "JPEG":
                    clean.save(output, format="JPEG", quality=90)
                else:
                    clean.save(output, format="PNG")
            except OSError:
                raise ApiError(415) from None
            return EncodedImage(
                data=output.getvalue(),
                content_type="image/jpeg" if image_format == "JPEG" else "image/png",
                width=clean.width,
                height=clean.height,
                extension=".jpg" if image_format == "JPEG" else ".png",
            )


def validate_image_id(image_id: str) -> bool:
    """兼容旧图片标识；禁止隐藏文件、编码分隔符及任意子目录。"""
    return _IMAGE_ID.fullmatch(image_id) is not None


def safe_avatar_root(avatar_dir: Path) -> Path:
    try:
        root = avatar_dir.absolute()
        if root.resolve() != root or not root.is_dir():
            raise ApiError(503)
        return root
    except (OSError, RuntimeError):
        raise ApiError(503) from None


def _storage_error(error: OSError) -> ApiError:
    return ApiError(507 if error.errno in _CAPACITY_ERRORS else 503)


def _safe_open(path: Path, flags: int, mode: int = 0o600) -> int:
    # O_NOFOLLOW prevents a last-component swap on Unix. Checking resolve also
    # rejects ancestor links, including Windows reparse links exposed by pathlib.
    try:
        if path.is_symlink() or path.parent.resolve() != path.parent.absolute():
            raise ApiError(503)
    except (OSError, RuntimeError):
        raise ApiError(503) from None
    return os.open(path, flags | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0), mode)


def read_image(avatar_dir: Path, image_id: str) -> tuple[bytes, str]:
    """公开读取不推定绑定权限；缺图/非法内容一律404且不泄露物理路径。"""
    if not validate_image_id(image_id):
        raise ApiError(404)
    try:
        root = safe_avatar_root(avatar_dir)
        descriptor = _safe_open(root / image_id, os.O_RDONLY | getattr(os, "O_NONBLOCK", 0))
        with os.fdopen(descriptor, "rb") as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_IMAGE_BYTES:
                raise ApiError(404)
            data = _bounded_read(stream)
        image, image_format = _load_image(data)
        image.close()
        return data, "image/jpeg" if image_format == "JPEG" else "image/png"
    except (ApiError, OSError):
        raise ApiError(404) from None


@contextmanager
def storage_lock(avatar_dir: Path, timeout_seconds: float = 5) -> Iterator[None]:
    """跨进程有界独占锁；锁文件永久保留，避免删除锁文件造成两个锁域。"""
    try:
        root = safe_avatar_root(avatar_dir)
        descriptor = _safe_open(root.parent / ".image-storage.lock", os.O_RDWR | os.O_CREAT)
        if not stat.S_ISREG(os.fstat(descriptor).st_mode):
            os.close(descriptor)
            raise ApiError(503)
        with os.fdopen(descriptor, "r+b", buffering=0) as lock_file:
            # Windows locks a byte range; keep one byte without truncating the inode.
            if os.fstat(lock_file.fileno()).st_size == 0:
                lock_file.write(b"\0")
                lock_file.flush()
            deadline = time.monotonic() + timeout_seconds
            while True:
                try:
                    _try_lock(lock_file)
                    break
                except OSError as error:
                    if error.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                        raise
                    if time.monotonic() >= deadline:
                        raise ApiError(503) from None
                    time.sleep(min(0.025, max(0, deadline - time.monotonic())))
            try:
                yield
            finally:
                _unlock(lock_file)
    except OSError as error:
        raise _storage_error(error) from None


def _try_lock(stream: BinaryIO) -> None:
    if sys.platform == "win32":
        import msvcrt

        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
    else:
        import fcntl

        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)


def _unlock(stream: BinaryIO) -> None:
    if sys.platform == "win32":
        import msvcrt

        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
    else:
        import fcntl

        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def directory_usage(avatar_dir: Path) -> tuple[int, int]:
    """在存储锁内扫描实际占用；包含旧图和崩溃残留，拒绝链接/子目录。"""
    try:
        root = safe_avatar_root(avatar_dir)
        size, count = 0, 0
        with os.scandir(root) as entries:
            for entry in entries:
                info = entry.stat(follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode):
                    raise ApiError(503)
                size += info.st_size
                count += 1
        return size, count
    except OSError as error:
        raise _storage_error(error) from None


def publish_image(avatar_dir: Path, image_id: str, data: bytes) -> None:
    """调用者持有存储锁；新文件落盘后原子发布，失败只清理自身临时文件。"""
    if not validate_image_id(image_id):
        raise ApiError(400)
    if not data or len(data) > MAX_IMAGE_BYTES:
        raise ApiError(413)
    temporary: Path | None = None
    published: Path | None = None
    try:
        root = safe_avatar_root(avatar_dir)
        target = root / image_id
        if target.exists() or target.is_symlink():
            raise ApiError(409)
        temporary = root / f".pending-{uuid4().hex}"
        descriptor = _safe_open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL)
        with os.fdopen(descriptor, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        # Only this application publishes under the shared lock. Recheck after
        # writing so an unexpected existing destination is never overwritten.
        if target.exists() or target.is_symlink():
            raise ApiError(409)
        os.replace(temporary, target)
        temporary = None
        published = target
        if sys.platform != "win32":
            # Windows has no portable directory-fsync API; fsync the file above,
            # and retain atomic same-volume publication through os.replace.
            descriptor = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
            try:
                os.fsync(descriptor)
            finally:
                os.close(descriptor)
    except OSError as error:
        if published is not None:
            published.unlink(missing_ok=True)
        raise _storage_error(error) from None
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
