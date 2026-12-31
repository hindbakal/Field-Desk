"""Media checks: the file type comes from its first bytes, never from its name or the browser."""

import secrets
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO


@dataclass(frozen=True)
class MediaType:
    kind: str  # "image" or "video"
    mime: str
    extension: str


class MediaError(Exception):
    def __init__(self, message: str, status_code: int = 422):
        super().__init__(message)
        self.status_code = status_code


def sniff(head: bytes) -> MediaType | None:
    if head.startswith(b"\xff\xd8\xff"):
        return MediaType("image", "image/jpeg", ".jpg")
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return MediaType("image", "image/png", ".png")
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return MediaType("image", "image/webp", ".webp")
    if head[4:8] == b"ftyp":
        brand = head[8:12]
        if brand in (b"heic", b"heix", b"mif1", b"heim"):
            return MediaType("image", "image/heic", ".heic")
        if brand == b"qt  ":
            return MediaType("video", "video/quicktime", ".mov")
        return MediaType("video", "video/mp4", ".mp4")
    return None


def save_upload(
    stream: BinaryIO, media_dir: Path, *, max_image: int, max_video: int, chunk: int = 1024 * 1024
) -> tuple[MediaType, str, int]:
    """Write the upload to disk in chunks, stopping as soon as it passes the size limit."""
    head = stream.read(32)
    media_type = sniff(head)
    if media_type is None:
        raise MediaError("Only JPEG, PNG, WebP or HEIC photos and MP4 or MOV videos can be attached.", 415)
    limit = max_image if media_type.kind == "image" else max_video
    media_dir.mkdir(parents=True, exist_ok=True)
    stored_name = secrets.token_hex(16) + media_type.extension
    target = media_dir / stored_name
    size = len(head)
    try:
        with target.open("wb") as out:
            out.write(head)
            while block := stream.read(chunk):
                size += len(block)
                if size > limit:
                    raise MediaError(f"This {media_type.kind} is larger than {limit // (1024 * 1024)} MB.", 413)
                out.write(block)
    except MediaError:
        target.unlink(missing_ok=True)
        raise
    return media_type, stored_name, size
