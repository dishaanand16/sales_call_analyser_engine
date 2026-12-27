"""Assign words to speakers and group them into turns."""

from __future__ import annotations

from sales_ml.context import CallContext, SpeakerSegment, Turn, Word

TURN_GAP_S = 1.5  # same speaker, longer silence: new turn


def _speaker_for(word: Word, segments: list[SpeakerSegment]) -> str:
    if word.speaker:
        return word.speaker
    best, best_overlap = None, 0.0
    for seg in segments:
        overlap = min(word.end, seg.end) - max(word.start, seg.start)
        if overlap > best_overlap:
            best, best_overlap = seg.speaker, overlap
    if best is not None:
        return best
    # No overlap (word fell in a gap): nearest segment.
    mid = (word.start + word.end) / 2
    nearest = min(segments, key=lambda s: min(abs(mid - s.start), abs(mid - s.end)), default=None)
    return nearest.speaker if nearest else "SPEAKER_0"


def build_turns(words: list[Word], segments: list[SpeakerSegment]) -> list[Turn]:
    turns: list[Turn] = []
    probs: list[list[float]] = []
    for w in sorted(words, key=lambda w: w.start):
        spk = _speaker_for(w, segments)
        last = turns[-1] if turns else None
        if last and last.speaker == spk and w.start - last.end < TURN_GAP_S:
            last.text += " " + w.text
            last.end = max(last.end, w.end)
            probs[-1].append(w.probability)
        else:
            turns.append(
                Turn(turn_idx=len(turns), speaker=spk, start=w.start, end=w.end, text=w.text)
            )
            probs.append([w.probability])
    for t, p in zip(turns, probs, strict=True):
        t.confidence = round(sum(p) / len(p), 3)
    return turns


def align(ctx: CallContext) -> CallContext:
    ctx.turns = build_turns(ctx.words, ctx.segments)
    return ctx
