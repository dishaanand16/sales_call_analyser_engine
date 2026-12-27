"""Measured conversation features: computed from timestamps and words, never judged."""

from __future__ import annotations

import re
from typing import Any

from sales_ml.context import CallContext, Role, SpeakerSegment, Turn

FILLERS = re.compile(
    r"\b(um+|umm+|uh+|uhm+|erm|hmm+|like|basically|actually|you know|i mean|matlab|na)\b",
    re.IGNORECASE,
)
OPEN_QUESTION = re.compile(
    r"^\s*(what|how|why|which|tell me|could you (describe|explain|walk)|can you (describe|"
    r"explain|walk)|walk me)\b",
    re.IGNORECASE,
)
QUESTION_START = re.compile(
    r"^\s*(what|how|why|which|who|when|where|do|does|did|is|are|can|could|would|will|should|"
    r"have|has)\b",
    re.IGNORECASE,
)
SENTENCE = re.compile(r"[^.?!]+[.?!]?")
TARGET_BAND = (0.40, 0.60)
LONG_PAUSE_S = 3.0


def questions(text: str) -> tuple[int, int]:
    """(questions, open questions) in a turn."""
    total = opened = 0
    for sentence in SENTENCE.findall(text):
        s = sentence.strip()
        if not s:
            continue
        if s.endswith("?") or (QUESTION_START.match(s) and not s.endswith(".")):
            total += 1
            opened += bool(OPEN_QUESTION.match(s))
    return total, opened


def talk_stats(turns: list[Turn], total_dur: float) -> dict[str, float]:
    agent = sum(t.duration for t in turns if t.role == "agent")
    cust = sum(t.duration for t in turns if t.role == "customer")
    speech = agent + cust
    return {
        "agent_talk_ratio": round(agent / speech, 3) if speech else 0.0,
        "customer_talk_ratio": round(cust / speech, 3) if speech else 0.0,
        "silence_ratio": round(max(0.0, 1 - speech / total_dur), 3) if total_dur else 0.0,
        "longest_monologue_s": round(
            max((t.duration for t in turns if t.role == "agent"), default=0.0), 1
        ),
    }


def interruptions(
    segments: list[SpeakerSegment],
    roles: dict[str, Role],
    min_overlap: float = 0.5,
    backchannel_max: float = 1.0,
) -> int:
    """Agent starts speaking while the customer is mid-turn, and keeps going (not 'okay')."""
    n = 0
    cust = [s for s in segments if roles.get(s.speaker) == "customer"]
    for a in (s for s in segments if roles.get(s.speaker) == "agent"):
        if a.end - a.start <= backchannel_max:
            continue
        for c in cust:
            if c.start < a.start < c.end and min(a.end, c.end) - a.start > min_overlap:
                n += 1
                break
    return n


def long_pauses(turns: list[Turn]) -> int:
    n = 0
    for prev, cur in zip(turns, turns[1:], strict=False):
        if cur.start - prev.end > LONG_PAUSE_S:
            after_agent_question = prev.role == "agent" and questions(prev.text)[0] > 0
            n += not after_agent_question
    return n


def compute(ctx: CallContext) -> dict[str, Any]:
    turns = ctx.turns
    agent_turns = [t for t in turns if t.role == "agent"]
    cust_turns = [t for t in turns if t.role == "customer"]
    agent_words = sum(len(t.text.split()) for t in agent_turns)
    agent_minutes = sum(t.duration for t in agent_turns) / 60
    fillers = sum(len(FILLERS.findall(t.text)) for t in agent_turns)
    aq = [questions(t.text) for t in agent_turns]
    cq = sum(questions(t.text)[0] for t in cust_turns)

    feats: dict[str, Any] = talk_stats(turns, ctx.duration_s)
    feats.update(
        {
            "target_band": list(TARGET_BAND),
            "agent_wpm": round(agent_words / agent_minutes) if agent_minutes else 0,
            "filler_per_min": round(fillers / agent_minutes, 2) if agent_minutes else 0.0,
            "filler_note": "Lower bound: speech recognition drops some fillers",
            "long_pauses_gt3s": long_pauses(turns),
            "agent_questions": sum(q for q, _ in aq),
            "open_questions": sum(o for _, o in aq),
            "customer_questions": cq,
            "customer_mean_turn_s": round(sum(t.duration for t in cust_turns) / len(cust_turns), 1)
            if cust_turns
            else 0.0,
            "turns": len(turns),
        }
    )
    if ctx.overlap_segments:
        feats["interruptions_by_agent"] = interruptions(ctx.overlap_segments, ctx.role_by_speaker)
    else:
        feats["interruptions_by_agent"] = None
        feats["interruptions_note"] = "Not measurable without overlap-aware diarization"
    return feats


def measure(ctx: CallContext) -> CallContext:
    ctx.features = compute(ctx)
    return ctx
