"""Who spoke when.

Two-channel calls need no model: each channel is one speaker. Mono calls use pyannote when a
Hugging Face token is set, otherwise a crude two-speaker clustering fallback that is flagged
in the report's warnings.
"""

from __future__ import annotations

import os
from functools import lru_cache
from typing import TYPE_CHECKING, Any

import numpy as np

from sales_ml.context import CallContext, SpeakerSegment

if TYPE_CHECKING:
    from numpy.typing import NDArray

PYANNOTE_MODEL = "pyannote/speaker-diarization-community-1"


def _segments_from_words(ctx: CallContext) -> list[SpeakerSegment]:
    """For channel-split audio: each word already carries its speaker."""
    segs: list[SpeakerSegment] = []
    for w in ctx.words:
        assert w.speaker  # noqa: S101
        if segs and segs[-1].speaker == w.speaker and w.start - segs[-1].end < 1.0:
            segs[-1].end = w.end
        else:
            segs.append(SpeakerSegment(start=w.start, end=w.end, speaker=w.speaker))
    return segs


def _exclusive(segs: list[SpeakerSegment]) -> list[SpeakerSegment]:
    """Cut overlaps so at most one speaker is active at any time (later speaker wins)."""
    out: list[SpeakerSegment] = []
    for s in sorted(segs, key=lambda s: s.start):
        if out and s.start < out[-1].end:
            prev = out[-1]
            tail = (
                SpeakerSegment(start=s.end, end=prev.end, speaker=prev.speaker)
                if prev.end > s.end
                else None
            )
            prev.end = s.start
            if prev.end - prev.start <= 0:
                out.pop()
            out.append(s.model_copy())
            if tail:
                out.append(tail)
        else:
            out.append(s.model_copy())
    return sorted(out, key=lambda s: s.start)


@lru_cache(maxsize=1)
def _pyannote(token: str) -> Any:
    from pyannote.audio import Pipeline

    return Pipeline.from_pretrained(PYANNOTE_MODEL, token=token)


def _waveform(path: str) -> tuple[NDArray[np.float32], int]:
    import soundfile as sf

    data, sr = sf.read(path, dtype="float32", always_2d=False)
    return np.asarray(data, dtype=np.float32), int(sr)


def _run_pyannote(ctx: CallContext, token: str) -> None:
    import torch

    assert ctx.mono_path  # noqa: S101
    audio, sr = _waveform(ctx.mono_path)
    # Waveform in memory: avoids pyannote's ffmpeg decoding, which needs shared DLLs on Windows.
    output = _pyannote(token)(
        {"waveform": torch.from_numpy(audio)[None, :], "sample_rate": sr}, num_speakers=2
    )
    ctx.overlap_segments = [
        SpeakerSegment(start=t.start, end=t.end, speaker=str(spk))
        for t, _, spk in output.speaker_diarization.itertracks(yield_label=True)
    ]
    ctx.segments = [
        SpeakerSegment(start=t.start, end=t.end, speaker=str(spk))
        for t, _, spk in output.exclusive_speaker_diarization.itertracks(yield_label=True)
    ]
    ctx.versions["diarization"] = "pyannote community-1"


def _kmeans2(x: NDArray[np.float64], iters: int = 50) -> NDArray[np.int_]:
    centers = x[[int(np.argmin(x[:, 0])), int(np.argmax(x[:, 0]))]].copy()
    labels = np.zeros(len(x), dtype=int)
    for _ in range(iters):
        labels = np.argmin(((x[:, None, :] - centers[None]) ** 2).sum(-1), axis=1)
        new = np.array(
            [x[labels == k].mean(0) if (labels == k).any() else centers[k] for k in (0, 1)]
        )
        if np.allclose(new, centers):
            break
        centers = new
    return labels


def _run_fallback(ctx: CallContext) -> None:
    """Cluster pause-separated speech chunks by voice timbre (MFCC). Low accuracy."""
    import librosa

    assert ctx.mono_path  # noqa: S101
    chunks: list[tuple[float, float]] = []
    for w in ctx.words:
        if chunks and w.start - chunks[-1][1] < 0.6:
            chunks[-1] = (chunks[-1][0], w.end)
        else:
            chunks.append((w.start, w.end))
    if len(chunks) < 2:
        ctx.segments = [SpeakerSegment(start=s, end=e, speaker="SPEAKER_0") for s, e in chunks]
        return
    audio, sr = _waveform(ctx.mono_path)
    feats = []
    for s, e in chunks:
        piece = audio[int(s * sr) : max(int(e * sr), int(s * sr) + sr // 10)]
        mfcc = librosa.feature.mfcc(y=piece, sr=sr, n_mfcc=20)
        feats.append(np.concatenate([mfcc.mean(1), mfcc.std(1)]))
    x = np.array(feats, dtype=np.float64)
    x = (x - x.mean(0)) / (x.std(0) + 1e-9)
    labels = _kmeans2(x)
    ctx.segments = [
        SpeakerSegment(start=s, end=e, speaker=f"SPEAKER_{int(k)}")
        for (s, e), k in zip(chunks, labels, strict=True)
    ]
    ctx.versions["diarization"] = "fallback mfcc-kmeans"
    ctx.warnings.append(
        "Mono audio without pyannote: speaker separation is approximate. "
        "Set HF_TOKEN or use two-channel recordings."
    )


def diarize(ctx: CallContext) -> CallContext:
    if ctx.channel_paths:
        ctx.overlap_segments = _segments_from_words(ctx)
        ctx.segments = _exclusive(ctx.overlap_segments)
        ctx.versions["diarization"] = "channel split"
    elif token := os.environ.get("HF_TOKEN"):
        _run_pyannote(ctx, token)
    else:
        _run_fallback(ctx)
    return ctx
