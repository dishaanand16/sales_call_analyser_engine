"""What the LLM must return. Every claim carries a turn number and a verbatim quote."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

SIGNALS = ("need_pain_point", "budget", "authority", "timeline", "buying_questions", "next_step")
PARAMETERS = (
    "communication_clarity",
    "confidence",
    "enthusiasm",
    "rapport",
    "active_listening",
    "customer_engagement",
    "professionalism",
    "empathy",
    "product_knowledge",
    "objection_handling",
    "persuasiveness",
    "conversation_control",
)


class Evidence(BaseModel):
    turn: int = Field(description="turn number from the transcript")
    quote: str = Field(description="exact words copied from that turn")


class Signal(BaseModel):
    strength: Literal[0, 1, 2] = Field(description="0 absent, 1 partial or implied, 2 explicit")
    evidence: list[Evidence]


class Signals(BaseModel):
    need_pain_point: Signal
    budget: Signal
    authority: Signal
    timeline: Signal
    buying_questions: Signal
    next_step: Signal


class Objection(BaseModel):
    type: Literal[
        "price", "competitor", "timing", "authority", "need", "integration", "trust", "other"
    ]
    turn: int
    quote: str
    resolved: bool = Field(description="true only if the customer accepted the answer")


class LeadExtraction(BaseModel):
    signals: Signals
    objections: list[Objection]
    hard_negatives: list[Evidence] = Field(
        description="clear rejections such as 'not interested' or 'we already bought one'"
    )
    buying_intent: Literal["low", "medium", "high"]
    buying_intent_evidence: list[Evidence]
    budget_status: Literal["unknown", "none", "partial", "confirmed"]
    decision_process_note: str
    recommended_follow_up: list[str] = Field(description="2-4 concrete next actions")


class ParameterScore(BaseModel):
    score: Literal[1, 2, 3, 4, 5]
    evidence: list[Evidence]
    note: str = Field(description="one sentence; empty if nothing to add")


class PerformanceScores(BaseModel):
    communication_clarity: ParameterScore
    confidence: ParameterScore
    enthusiasm: ParameterScore
    rapport: ParameterScore
    active_listening: ParameterScore
    customer_engagement: ParameterScore
    professionalism: ParameterScore
    empathy: ParameterScore
    product_knowledge: ParameterScore
    objection_handling: ParameterScore
    persuasiveness: ParameterScore
    conversation_control: ParameterScore


class PerformanceAssessment(BaseModel):
    scores: PerformanceScores
    strengths: list[str] = Field(description="2-3 items, each tied to something said")
    weaknesses: list[str] = Field(description="1-3 items, each tied to something said")
    improvement_suggestions: list[str] = Field(description="1-3 specific, actionable items")


class CallAssessment(BaseModel):
    lead: LeadExtraction
    performance: PerformanceAssessment
