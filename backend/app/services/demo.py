"""Synthetic call analyses for demos and tests. No audio, no real people.

Transcripts are assembled from template lines, then scored by the real sales_ml code, so the
numbers on demo dashboards behave like real ones.
"""

from __future__ import annotations

import random
from typing import Any

from sales_ml.context import CallContext, SpeakerSegment, Turn
from sales_ml.llm.client import RulesProvider
from sales_ml.llm.grounding import ground
from sales_ml.llm.schemas import PARAMETERS
from sales_ml.nlp.features import compute
from sales_ml.report.builder import build
from sales_ml.scoring import lead_rubric, performance

OPENING = "Hi, this is {agent} from TrackWise. Thank you for your time today."
CUSTOMER = {
    "need_pain_point": "Our biggest problem is fuel going missing on the long routes.",
    "budget": "We've set aside around five lakh for this.",
    "budget_partial": "We have some budget, but I'd need to justify it.",
    "authority": "I sign off, but finance needs to see the quote.",
    "timeline": "We need this live before the April route expansion.",
    "buying_questions": "How long does installation take per vehicle?",
    "next_step": "Send me the proposal and let's do the demo on Thursday at four.",
    "next_step_partial": "Send me the details and I'll think about it.",
    "objection": "Your price is higher than what TrackCo quoted, though.",
    "negative": "Honestly, we're not interested right now.",
    "filler": "Okay.",
}
AGENT = [
    "So the main issue is fuel loss on the long routes, right?",
    "In short, each truck gets a sensor and you see fuel levels live on one screen.",
    "What does a typical week of losses look like for you?",
    "That makes sense. Our customers usually see savings within two months.",
    "Who else should be part of the decision?",
    "Let me explain how the alerts work.",
]


def synthetic_context(rng: random.Random, agent: str, skill: float) -> CallContext:
    """skill 0-1 shifts both lead signals and performance scores."""
    turns: list[tuple[str, str]] = [("agent", OPENING.format(agent=agent.split()[0]))]
    keys = ["need_pain_point", "budget", "authority", "timeline", "buying_questions"]
    for key in keys:
        if rng.random() < 0.25 + 0.6 * skill:
            if key == "budget" and rng.random() < 0.5:
                key = "budget_partial"
            turns += [("agent", rng.choice(AGENT)), ("customer", CUSTOMER[key])]
    if rng.random() < 0.5:
        turns += [("customer", CUSTOMER["objection"]), ("agent", rng.choice(AGENT))]
    if rng.random() < 0.08:
        turns.append(("customer", CUSTOMER["negative"]))
    r = rng.random()
    if r < 0.2 + 0.6 * skill:
        turns.append(("customer", CUSTOMER["next_step"]))
    elif r < 0.85:
        turns.append(("customer", CUSTOMER["next_step_partial"]))
    turns.append(("agent", "Thank you, I'll follow up today."))

    ctx = CallContext(audio_path="demo", work_dir="demo")
    t = 0.0
    talkative = 1.0 + (1 - skill) * rng.uniform(0.5, 2.5)
    for i, (role, text) in enumerate(turns):
        dur = len(text.split()) * (0.42 if role == "customer" else 0.38 * talkative)
        ctx.turns.append(
            Turn(
                turn_idx=i,
                speaker="SPEAKER_0" if role == "agent" else "SPEAKER_1",
                role=role,
                start=round(t, 2),
                end=round(t + dur, 2),
                text=text,
                confidence=round(rng.uniform(0.75, 0.97), 3),
            )
        )
        t += dur + rng.uniform(0.3, 1.2)
    ctx.duration_s = t + rng.uniform(120, 600)
    ctx.channels = 2
    ctx.role_by_speaker = {"SPEAKER_0": "agent", "SPEAKER_1": "customer"}
    ctx.role_confidence = 0.97
    ctx.overlap_segments = [
        SpeakerSegment(start=x.start, end=x.end, speaker=x.speaker) for x in ctx.turns
    ]
    ctx.features = compute(ctx)
    trend = rng.choices(["improving", "stable", "declining"], [0.3 + skill * 0.4, 0.4, 0.3])[0]
    ctx.sentiment = {"trend": trend, "positive": 0.3, "neutral": 0.55, "negative": 0.15}

    extraction = RulesProvider().assess_turns(ctx.turns)
    agent_turns = [x for x in ctx.turns if x.role == "agent"]
    scores: dict[str, Any] = {}
    for p in PARAMETERS:
        s = max(1, min(5, round(rng.gauss(1.5 + 3 * skill, 0.8))))
        ev = rng.choice(agent_turns)
        scores[p] = {
            "score": s,
            "note": "",
            "evidence": [{"turn": ev.turn_idx, "quote": ev.text}] if s != 3 else [],
        }
    extraction["performance"] = {
        "scores": scores,
        "strengths": ["Clear, jargon-free product explanation"],
        "weaknesses": ["Price objection answered by assertion rather than value"],
        "improvement_suggestions": ["Ask what the competitor quote includes before responding"],
    }
    ctx.extraction, rate = ground(extraction, ctx.turns)
    ctx.versions = {
        "asr": "demo (synthetic transcript)",
        "diarization": "demo",
        "llm": "demo (synthetic assessment)",
    }
    ctx.lead = lead_rubric.score(ctx.extraction["lead"], ctx.features, ctx.sentiment)
    ctx.performance = performance.score(ctx.extraction["performance"])
    ctx.report = build(ctx, rate)
    return ctx
