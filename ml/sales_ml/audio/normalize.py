"""Probe and convert audio with ffmpeg. Stereo is split per channel *before* downmixing."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

from sales_ml.context import CallContext

SAMPLE_RATE = 16_000


class AudioError(RuntimeError):
    pass


def _ffmpeg(name: str) -> str:
    path = shutil.which(name)
    if not path:
        raise AudioError(f"{name} is not installed or not on PATH")
    return path


def probe(path: Path) -> tuple[float, int]:
    """Return (duration in seconds, channel count)."""
    out = subprocess.run(  # noqa: S603
        [
            _ffmpeg("ffprobe"),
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
    )
    if out.returncode != 0:
        raise AudioError(f"Not a readable audio file: {out.stderr.strip()[:200]}")
    info = json.loads(out.stdout)
    if not info.get("streams"):
        raise AudioError("File has no audio stream")
    return float(info["format"]["duration"]), int(info["streams"][0]["channels"])


def _convert(src: Path, dst: Path, audio_filter: str | None = None) -> None:
    cmd = [_ffmpeg("ffmpeg"), "-v", "error", "-y", "-i", str(src)]
    if audio_filter:
        cmd += ["-af", audio_filter]
    cmd += ["-ac", "1", "-ar", str(SAMPLE_RATE), "-c:a", "pcm_s16le", str(dst)]
    out = subprocess.run(cmd, capture_output=True, text=True, check=False)  # noqa: S603
    if out.returncode != 0:
        raise AudioError(f"ffmpeg failed: {out.stderr.strip()[:200]}")


def normalize(ctx: CallContext) -> CallContext:
    src, work = Path(ctx.audio_path), Path(ctx.work_dir)
    work.mkdir(parents=True, exist_ok=True)
    ctx.duration_s, ctx.channels = probe(src)

    mono = work / "mono.wav"
    _convert(src, mono)
    ctx.mono_path = str(mono)

    if ctx.channels == 2:
        ctx.channel_paths = []
        for i in (0, 1):
            dst = work / f"channel_{i}.wav"
            _convert(src, dst, audio_filter=f"pan=mono|c0=c{i}")
            ctx.channel_paths.append(str(dst))
    elif ctx.channels > 2:
        ctx.warnings.append(f"{ctx.channels}-channel audio was downmixed; channel split skipped")
    return ctx
