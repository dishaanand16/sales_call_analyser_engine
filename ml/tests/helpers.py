from sales_ml.context import CallContext, SpeakerSegment, Turn


def turn(
    i: int, role: str, start: float, end: float, text: str, speaker: str | None = None
) -> Turn:
    spk = speaker or ("SPEAKER_0" if role == "agent" else "SPEAKER_1")
    return Turn(turn_idx=i, speaker=spk, role=role, start=start, end=end, text=text)


def seg(start: float, end: float, speaker: str) -> SpeakerSegment:
    return SpeakerSegment(start=start, end=end, speaker=speaker)


def ctx_with(turns: list[Turn], duration: float = 100.0) -> CallContext:
    c = CallContext(audio_path="x.wav", work_dir=".", duration_s=duration)
    c.turns = turns
    c.role_by_speaker = {t.speaker: t.role for t in turns}
    c.role_confidence = 0.9
    return c
