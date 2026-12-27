"""Decide which anonymous speaker is the salesperson (agent)."""

from __future__ import annotations

import re

from sales_ml.context import CallContext, Turn

AGENT_CUES = re.compile(
    r"\b(calling from|this is \w+ from|i'?m \w+ from|my name is|on behalf of|thank you for "
    r"(your )?time|our (product|platform|solution|plans?)|we offer|let me (show|explain)|"
    r"i'?ll send (you )?(the|a) (proposal|quote|deck)|book (a|the) demo)\b",
    re.IGNORECASE,
)
CUSTOMER_CUES = re.compile(
    r"\b(how much|what('?s| is) the (price|cost)|our (budget|team|current vendor)|we (use|need|"
    r"have) |send me|not interested|i('?ll| will) think about it)\b",
    re.IGNORECASE,
)


def score_speakers(turns: list[Turn], early_turns: int = 6) -> dict[str, float]:
    """Positive means agent-like."""
    scores: dict[str, float] = {}
    for t in turns:
        s = scores.setdefault(t.speaker, 0.0)
        weight = 2.0 if t.turn_idx < early_turns else 1.0
        s += weight * len(AGENT_CUES.findall(t.text)) - len(CUSTOMER_CUES.findall(t.text))
        scores[t.speaker] = s
    return scores


def map_roles(ctx: CallContext, agent_name: str | None = None) -> CallContext:
    speakers = list(dict.fromkeys(t.speaker for t in ctx.turns))
    if not speakers:
        return ctx
    scores = score_speakers(ctx.turns)
    if agent_name:
        first = agent_name.split()[0].lower()
        for t in ctx.turns[:6]:
            if re.search(rf"\b(i'?m|this is|my name is) {re.escape(first)}\b", t.text, re.I):
                scores[t.speaker] = scores.get(t.speaker, 0) + 5
    ranked = sorted(speakers, key=lambda s: scores.get(s, 0), reverse=True)
    margin = scores.get(ranked[0], 0) - (scores.get(ranked[1], 0) if len(ranked) > 1 else 0)
    if margin <= 0:
        # No textual evidence either way: outbound sales calls usually open with the agent.
        agent = ctx.turns[0].speaker
        ctx.role_confidence = 0.5
        ctx.warnings.append("Agent identified only by who spoke first; check the transcript")
    else:
        agent = ranked[0]
        ctx.role_confidence = round(min(0.99, 0.6 + 0.1 * margin), 2)
    ctx.role_by_speaker = {s: ("agent" if s == agent else "customer") for s in speakers}
    if len(speakers) > 2:
        ctx.warnings.append(f"{len(speakers)} speakers detected; extra speakers marked customer")
    for t in ctx.turns:
        t.role = ctx.role_by_speaker[t.speaker]
    return ctx
