"""Strict, in-memory codecs for single-frame branding assets."""

from __future__ import annotations

import struct
import zlib

import pyvips


# Do not retain private image buffers in the process-wide operation cache.
# Limit native parallelism as well as the number of concurrent upload jobs.
pyvips.cache_set_max(0)
pyvips.concurrency_set(min(2, pyvips.concurrency_get()))

_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def _check_png(content: bytes) -> None:
    """Validate chunk boundaries and CRCs. The PNG loader alone can silently flatten APNG."""
    data = memoryview(content)
    offset = len(_PNG_SIGNATURE)
    while offset + 12 <= len(data):
        size, chunk = struct.unpack_from(">I4s", data, offset)
        end = offset + 8 + size
        if end + 4 > len(data) or chunk in (b"acTL", b"fcTL", b"fdAT"):
            raise ValueError("Invalid or animated PNG")
        if zlib.crc32(data[offset + 4 : end]) != struct.unpack_from(">I", data, end)[0]:
            raise ValueError("Invalid PNG checksum")
        offset = end + 4
        if chunk == b"IEND":
            if size or offset != len(data):
                raise ValueError("Invalid PNG end")
            return
    raise ValueError("Incomplete PNG")


def _check_webp(content: bytes) -> None:
    """Reject animation containers even when they contain only one displayable frame."""
    if int.from_bytes(content[4:8], "little") != len(content) - 8:
        raise ValueError("Incomplete WebP")
    offset = 12
    while offset + 8 <= len(content):
        chunk, size = struct.unpack_from("<4sI", content, offset)
        offset += 8
        if offset + size > len(content) or chunk in (b"ANIM", b"ANMF"):
            raise ValueError("Invalid or animated WebP")
        if chunk == b"VP8X" and (size != 10 or content[offset] & 0x02):
            raise ValueError("Invalid or animated WebP header")
        offset += size + (size & 1)
    if offset != len(content):
        raise ValueError("Invalid WebP padding")


def _load(kind: str, content: bytes, claimed_mime: str | None) -> pyvips.Image:
    # Never use generic loader discovery on untrusted input.
    if content.startswith(_PNG_SIGNATURE):
        _check_png(content)
        mime, loader = "image/png", pyvips.Image.pngload_buffer
    elif content.startswith(b"RIFF") and content[8:12] == b"WEBP":
        _check_webp(content)
        mime, loader = "image/webp", pyvips.Image.webpload_buffer
    elif kind != "favicon" and content.startswith(b"\xff\xd8\xff"):
        mime, loader = "image/jpeg", pyvips.Image.jpegload_buffer
    else:
        raise ValueError("Unsupported image type")
    if claimed_mime and claimed_mime not in ("application/octet-stream", mime):
        raise ValueError("Image type mismatch")
    image = loader(content, fail_on="warning")
    if image.get_typeof("n-pages") and image.get("n-pages") != 1:
        raise ValueError("Multiple frames")
    return image


def normalize(
    kind: str, content: bytes, claimed_mime: str | None, limit: dict[str, int]
) -> tuple[bytes, str, str, int, int]:
    """Read dimensions before forcing pixel evaluation. Validate display size after EXIF rotation."""
    try:
        image = _load(kind, content, claimed_mime)
        if min(image.width, image.height) < 1 or image.width * image.height > limit["pixels"]:
            raise ValueError("Image pixel limit exceeded")
        image = image.autorot()
        width, height = image.width, image.height
        if (
            width < limit["min_width"]
            or height < limit.get("min_height", 1)
            or width > limit.get("max_width", width)
            or (kind == "favicon" and width != height)
            or max(width, height) > min(width, height) * (8 if kind == "logo" else 4)
        ):
            raise ValueError("Invalid image dimensions")

        image = image.colourspace("srgb")
        if kind == "login_background":
            rgb = image.extract_band(0, n=3)
            encoded = rgb.webpsave_buffer(Q=88, effort=6, keep=pyvips.enums.ForeignKeep.NONE)
            return encoded, "image/webp", "webp", width, height
        if not image.hasalpha():
            image = image.addalpha()
        encoded = image.pngsave_buffer(compression=9, bitdepth=8, keep=pyvips.enums.ForeignKeep.NONE)
        return encoded, "image/png", "png", width, height
    except pyvips.Error as exc:
        raise ValueError("Invalid image data") from exc
