"""Validate an uploaded recording: size, real file type (magic bytes) and duration."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from app.core.config import get_settings
from app.core.errors import AppError

# extension, MIME type
FORMATS = {"wav": "audio/wav", "mp3": "audio/mpeg", "m4a": "audio/mp4", "ogg": "audio/ogg"}


def sniff(head: bytes) -> str | None:
    if head[:4] == b"RIFF" and head[8:12] == b"WAVE":
        return "wav"
    if head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and head[1] & 0xE0 == 0xE0):
        return "mp3"
    if head[4:8] == b"ftyp":
        return "m4a"
    if head[:4] == b"OggS":
        return "ogg"
    return None


@dataclass
class CheckedAudio:
    path: Path
    ext: str
    content_type: str
    sha256: str
    duration_s: float
    channels: int


def _invalid(message: str) -> AppError:
    return AppError(422, "INVALID_AUDIO", message)


def probe(path: Path) -> tuple[float, int]:
    ffprobe = shutil.which("ffprobe")
    if not ffprobe:
        raise AppError(500, "SERVER_MISCONFIGURED", "ffprobe is not installed on the server")
    out = subprocess.run(  # noqa: S603
        [
            ffprobe,
            "-v",
            "error",
            "-select_streams",
            "a:0",
            "-show_entries",
            "stream=channels:format=duration",
            "-of",
            "json",
            str(path),
        ],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    try:
        info = json.loads(out.stdout)
        return float(info["format"]["duration"]), int(info["streams"][0]["channels"])
    except (ValueError, KeyError, IndexError) as exc:
        raise _invalid("The file could not be read as audio") from exc


def save_and_check(upload: BinaryIO) -> CheckedAudio:
    """Copy the upload to a temp file while hashing and size-checking it."""
    s = get_settings()
    limit = s.max_upload_mb * 1024 * 1024
    digest, size = hashlib.sha256(), 0
    tmp = Path(tempfile.mkdtemp(prefix="upload_")) / "audio"
    head = b""
    with tmp.open("wb") as out:
        while chunk := upload.read(1024 * 1024):
            if not head:
                head = chunk[:16]
            size += len(chunk)
            if size > limit:
                out.close()
                shutil.rmtree(tmp.parent, ignore_errors=True)
                raise AppError(
                    413, "FILE_TOO_LARGE", f"Maximum upload size is {s.max_upload_mb} MB"
                )
            digest.update(chunk)
            out.write(chunk)
    ext = sniff(head)
    if ext is None:
        shutil.rmtree(tmp.parent, ignore_errors=True)
        raise _invalid("Only WAV, MP3, M4A and OGG recordings are accepted")
    try:
        duration, channels = probe(tmp)
        if not s.min_call_seconds <= duration <= s.max_call_seconds:
            raise _invalid(
                f"Calls must be {int(s.min_call_seconds)} seconds to "
                f"{int(s.max_call_seconds // 60)} minutes long "
                f"(this one is {duration:.0f} s)"
            )
    except AppError:
        shutil.rmtree(tmp.parent, ignore_errors=True)
        raise
    final = tmp.with_suffix(f".{ext}")
    tmp.rename(final)
    return CheckedAudio(final, ext, FORMATS[ext], digest.hexdigest(), duration, channels)
