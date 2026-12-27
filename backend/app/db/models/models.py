"""Schema from section 5 of the playbook, with corrections 6-9 (docs/architecture.md)."""

from __future__ import annotations

import enum
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT, INET, JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, CreatedAt


class UserRole(enum.StrEnum):
    admin = "admin"
    salesperson = "salesperson"


class CallStatus(enum.StrEnum):
    uploaded = "uploaded"
    queued = "queued"
    processing = "processing"
    completed = "completed"
    failed = "failed"
    deleted = "deleted"


class LeadTier(enum.StrEnum):
    hot = "hot"
    warm = "warm"
    cold = "cold"


class ReviewStatus(enum.StrEnum):
    open = "open"  # a salesperson disputes an AI value
    accepted = "accepted"  # an admin agreed: human_value replaces the AI value
    rejected = "rejected"  # an admin kept the AI value


def _enum(e: type[enum.Enum], name: str) -> Enum:
    return Enum(e, name=name, values_callable=lambda x: [m.value for m in x])


def _uuid_pk() -> Mapped[uuid.UUID]:
    return mapped_column(
        UUID(as_uuid=True), primary_key=True, server_default=text("gen_random_uuid()")
    )


class User(CreatedAt, Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = _uuid_pk()
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    password_hash: Mapped[str] = mapped_column(Text)
    full_name: Mapped[str] = mapped_column(Text)
    role: Mapped[UserRole] = mapped_column(_enum(UserRole, "user_role"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    must_change_password: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    profile: Mapped[SalespersonProfile | None] = relationship(
        back_populates="user",
        foreign_keys="SalespersonProfile.user_id",
        uselist=False,
        lazy="joined",
    )


class SalespersonProfile(Base):
    __tablename__ = "salesperson_profiles"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), primary_key=True
    )
    employee_code: Mapped[str | None] = mapped_column(Text, unique=True)
    team: Mapped[str | None] = mapped_column(Text)
    region: Mapped[str | None] = mapped_column(Text)
    manager_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    joined_on: Mapped[date | None] = mapped_column(Date)
    phone: Mapped[str | None] = mapped_column(Text)

    user: Mapped[User] = relationship(back_populates="profile", foreign_keys=[user_id])


class Call(CreatedAt, Base):
    __tablename__ = "calls"
    __table_args__ = (
        CheckConstraint("consent_obtained", name="consent_required"),
        Index("ix_calls_salesperson_started", "salesperson_id", text("call_started_at DESC")),
        Index("ix_calls_status", "status"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    salesperson_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    uploaded_by: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    customer_ref: Mapped[str | None] = mapped_column(Text)  # CRM lead id, never name or phone
    call_started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_s: Mapped[Decimal | None] = mapped_column(Numeric(8, 2))
    audio_uri: Mapped[str | None] = mapped_column(Text)  # storage key; null once audio is deleted
    audio_sha256: Mapped[str | None] = mapped_column(Text)
    original_filename: Mapped[str | None] = mapped_column(Text)
    channels: Mapped[int | None] = mapped_column(SmallInteger)
    language_hint: Mapped[str] = mapped_column(Text, server_default="en")
    consent_obtained: Mapped[bool] = mapped_column(Boolean)
    consent_method: Mapped[str | None] = mapped_column(Text)  # ivr_notice | verbal | written
    consent_notice_version: Mapped[str | None] = mapped_column(Text)
    status: Mapped[CallStatus] = mapped_column(
        _enum(CallStatus, "call_status"), server_default=CallStatus.uploaded.value
    )
    stage: Mapped[str | None] = mapped_column(Text)
    progress: Mapped[float] = mapped_column(Float, server_default=text("0"))
    error_message: Mapped[str | None] = mapped_column(Text)
    audio_retention_until: Mapped[date] = mapped_column(Date)
    transcript_retention_until: Mapped[date] = mapped_column(Date)
    # Business context for the later trained lead model (correction 9).
    lead_source: Mapped[str | None] = mapped_column(Text)
    deal_size: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    industry: Mapped[str | None] = mapped_column(Text)

    salesperson: Mapped[User] = relationship(foreign_keys=[salesperson_id], lazy="joined")
    analysis: Mapped[CallAnalysis | None] = relationship(
        primaryjoin="and_(Call.id == CallAnalysis.call_id, CallAnalysis.is_current)",
        viewonly=True,
        uselist=False,
        lazy="joined",
    )


class ProcessingJob(Base):
    __tablename__ = "processing_jobs"

    id: Mapped[uuid.UUID] = _uuid_pk()
    call_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calls.id", ondelete="CASCADE"), index=True
    )
    stage: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(Text)  # running | completed | failed
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    model_name: Mapped[str | None] = mapped_column(Text)
    model_version: Mapped[str | None] = mapped_column(Text)
    error: Mapped[str | None] = mapped_column(Text)


class TranscriptSegment(Base):
    __tablename__ = "transcript_segments"
    __table_args__ = (UniqueConstraint("call_id", "turn_idx"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    call_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("calls.id", ondelete="CASCADE"))
    turn_idx: Mapped[int] = mapped_column(Integer)
    speaker: Mapped[str] = mapped_column(Text)
    role: Mapped[str] = mapped_column(Text)
    start_s: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    end_s: Mapped[Decimal] = mapped_column(Numeric(8, 2))
    text: Mapped[str] = mapped_column(Text)  # PII-redacted
    asr_confidence: Mapped[float | None] = mapped_column(Float)
    sentiment: Mapped[str | None] = mapped_column(Text)
    sentiment_score: Mapped[float | None] = mapped_column(Float)
    emotion: Mapped[str | None] = mapped_column(Text)
    emotion_score: Mapped[float | None] = mapped_column(Float)


class CallAnalysis(CreatedAt, Base):
    """One row per pipeline run; re-runs keep history (correction 8)."""

    __tablename__ = "call_analyses"
    __table_args__ = (
        Index(
            "uq_call_analyses_current", "call_id", unique=True, postgresql_where=text("is_current")
        ),
        Index("ix_call_analyses_lead_tier", "lead_tier"),
    )

    id: Mapped[uuid.UUID] = _uuid_pk()
    call_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("calls.id", ondelete="CASCADE"))
    is_current: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    pipeline_version: Mapped[str] = mapped_column(Text)
    rubric_version: Mapped[str] = mapped_column(Text)
    # measured
    agent_talk_ratio: Mapped[float | None] = mapped_column(Float)
    interruptions_by_agent: Mapped[int | None] = mapped_column(Integer)
    long_pauses: Mapped[int | None] = mapped_column(Integer)
    filler_per_min: Mapped[float | None] = mapped_column(Float)
    agent_wpm: Mapped[float | None] = mapped_column(Float)
    customer_questions: Mapped[int | None] = mapped_column(Integer)
    # lead
    lead_score: Mapped[int | None] = mapped_column(SmallInteger)
    lead_tier: Mapped[LeadTier | None] = mapped_column(_enum(LeadTier, "lead_tier"))
    lead_score_type: Mapped[str | None] = mapped_column(Text)
    lead_confidence: Mapped[str | None] = mapped_column(Text)
    next_step_committed: Mapped[bool | None] = mapped_column(Boolean)
    unresolved_objections: Mapped[int | None] = mapped_column(Integer)
    # performance (0-100; null when not assessed)
    overall_score: Mapped[int | None] = mapped_column(SmallInteger)
    communication_score: Mapped[int | None] = mapped_column(SmallInteger)
    rapport_score: Mapped[int | None] = mapped_column(SmallInteger)
    enthusiasm_score: Mapped[int | None] = mapped_column(SmallInteger)
    listening_score: Mapped[int | None] = mapped_column(SmallInteger)
    objection_score: Mapped[int | None] = mapped_column(SmallInteger)
    report: Mapped[dict[str, Any]] = mapped_column(JSONB)


class HumanReview(CreatedAt, Base):
    """A salesperson's dispute or an admin's correction of an AI value (correction 6)."""

    __tablename__ = "human_reviews"

    id: Mapped[uuid.UUID] = _uuid_pk()
    call_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calls.id", ondelete="CASCADE"), index=True
    )
    reviewer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    field: Mapped[str] = mapped_column(String(100))
    ai_value: Mapped[Any] = mapped_column(JSONB)
    human_value: Mapped[Any] = mapped_column(JSONB)
    comment: Mapped[str | None] = mapped_column(Text)
    status: Mapped[ReviewStatus] = mapped_column(
        _enum(ReviewStatus, "review_status"), server_default=ReviewStatus.open.value
    )
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolution_comment: Mapped[str | None] = mapped_column(Text)


class CallOutcome(Base):
    __tablename__ = "call_outcomes"

    call_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("calls.id", ondelete="CASCADE"), primary_key=True
    )
    outcome: Mapped[str] = mapped_column(Text)  # won | lost | open
    deal_value: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    decided_at: Mapped[date | None] = mapped_column(Date)
    source: Mapped[str | None] = mapped_column(Text)


class AuditLog(Base):
    __tablename__ = "audit_log"

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    action: Mapped[str] = mapped_column(Text)
    target_type: Mapped[str | None] = mapped_column(Text)
    target_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True))
    ip: Mapped[str | None] = mapped_column(INET)
    at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=text("now()"))
