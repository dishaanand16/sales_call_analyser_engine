"""faster-whisper wrapper. The model loads once per process."""

from __future__ import annotations

import os
from functools import lru_cache
from typing import TYPE_CHECKING, Any

from sales_ml.context import CallContext, Word

if TYPE_CHECKING:
    from faster_whisper import WhisperModel

# Fillers in the prompt make Whisper keep more of them (it still drops many).
DEFAULT_PROMPT = "Umm, uh, so, basically, actually, like, you know, matlab, haan, okay."


@lru_cache(maxsize=2)
def _model(size: str, device: str, compute_type: str) -> WhisperModel:
    from faster_whisper import WhisperModel

    return WhisperModel(size, device=device, compute_type=compute_type)


def model_settings() -> tuple[str, str, str]:
    return (
        os.environ.get("ASR_MODEL", "small"),
        os.environ.get("ASR_DEVICE", "cpu"),
        os.environ.get("ASR_COMPUTE_TYPE", "int8"),
    )


def transcribe_file(
    path: str, language: str | None, prompt: str, speaker: str | None
) -> list[Word]:
    import numpy as np
    import soundfile as sf

    # Pass samples, not the path: the files are already 16 kHz mono, and this avoids
    # faster-whisper's own decoder, which breaks with some PyAV versions.
    audio, _sr = sf.read(path, dtype="float32")
    size, device, compute = model_settings()
    segments, _info = _model(size, device, compute).transcribe(
        np.asarray(audio, dtype=np.float32),
        language=language,
        word_timestamps=True,
        vad_filter=True,
        initial_prompt=prompt,
        condition_on_previous_text=False,
    )
    words: list[Word] = []
    for seg in segments:
        for w in seg.words or []:
            text = w.word.strip()
            if text:
                words.append(
                    Word(
                        start=w.start,
                        end=w.end,
                        text=text,
                        probability=w.probability,
                        speaker=speaker,
                    )
                )
    return words


def transcribe(ctx: CallContext, language: str | None = "en", vocabulary: str = "") -> CallContext:
    prompt = f"{vocabulary} {DEFAULT_PROMPT}".strip()
    if ctx.channel_paths:
        # Two-channel call: each side is transcribed separately and already knows its speaker.
        ctx.words = sorted(
            (
                w
                for i, p in enumerate(ctx.channel_paths)
                for w in transcribe_file(p, language, prompt, f"SPEAKER_{i}")
            ),
            key=lambda w: w.start,
        )
    else:
        assert ctx.mono_path  # noqa: S101
        ctx.words = transcribe_file(ctx.mono_path, language, prompt, None)
    size, device, compute = model_settings()
    ctx.versions["asr"] = f"faster-whisper {size} ({device}, {compute})"
    if not ctx.words:
        ctx.warnings.append("No speech was recognised")
    return ctx


def info() -> dict[str, Any]:
    size, device, compute = model_settings()
    return {"model": size, "device": device, "compute_type": compute}
