"""Shared data passed between pipeline stages. Everything is JSON-serialisable."""

from __future__ import annotations

from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, Field

Role = Literal["agent", "customer", "unknown"]


class Word(BaseModel):
    start: float
    end: float
    text: str
    probability: float = 1.0
    speaker: str | None = None


class SpeakerSegment(BaseModel):
    start: float
    end: float
    speaker: str


class Turn(BaseModel):
    turn_idx: int
    speaker: str
    role: Role = "unknown"
    start: float
    end: float
    text: str
    confidence: float = 1.0
    sentiment: str | None = None
    sentiment_score: float | None = None

    @property
    def duration(self) -> float:
        return max(0.0, self.end - self.start)


class StageRecord(BaseModel):
    stage: str
    seconds: float
    model: str | None = None


class CallContext(BaseModel):
    """State of one call as it moves through the pipeline."""

    audio_path: str
    work_dir: str
    salesperson_name: str | None = None

    duration_s: float = 0.0
    channels: int = 1
    channel_paths: list[str] = Field(default_factory=list)  # per-speaker mono files (stereo)
    mono_path: str | None = None

    words: list[Word] = Field(default_factory=list)
    # Exclusive: one speaker at a time, used to assign words.
    segments: list[SpeakerSegment] = Field(default_factory=list)
    # Regular: may overlap, used to measure interruptions.
    overlap_segments: list[SpeakerSegment] = Field(default_factory=list)
    turns: list[Turn] = Field(default_factory=list)
    role_by_speaker: dict[str, Role] = Field(default_factory=dict)
    role_confidence: float = 0.0

    features: dict[str, Any] = Field(default_factory=dict)
    sentiment: dict[str, Any] = Field(default_factory=dict)
    extraction: dict[str, Any] | None = None
    lead: dict[str, Any] | None = None
    performance: dict[str, Any] | None = None
    report: dict[str, Any] | None = None

    versions: dict[str, str] = Field(default_factory=dict)
    warnings: list[str] = Field(default_factory=list)
    stages: list[StageRecord] = Field(default_factory=list)

    def save(self, path: Path) -> None:
        path.write_text(self.model_dump_json(indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path) -> CallContext:
        return cls.model_validate_json(path.read_text(encoding="utf-8"))
