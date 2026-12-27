from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field

from app.db.models import CallStatus, LeadTier, ReviewStatus, UserRole


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- auth ---
class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=200)


class RefreshIn(BaseModel):
    refresh_token: str


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str = Field(min_length=10, max_length=200)


class UserOut(ORM):
    id: uuid.UUID
    email: str
    full_name: str
    role: UserRole
    is_active: bool
    must_change_password: bool


class TokenOut(BaseModel):
    access_token: str
    refresh_token: str
    token_type: Literal["bearer"] = "bearer"  # noqa: S105
    expires_in: int
    user: UserOut


# --- salespeople ---
class SalespersonCreate(BaseModel):
    full_name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    employee_code: str | None = Field(None, max_length=50)
    team: str | None = Field(None, max_length=100)
    region: str | None = Field(None, max_length=100)
    phone: str | None = Field(None, max_length=30)
    joined_on: date | None = None
    temporary_password: str = Field(min_length=10, max_length=200)


class SalespersonUpdate(BaseModel):
    full_name: str | None = Field(None, min_length=1, max_length=200)
    employee_code: str | None = Field(None, max_length=50)
    team: str | None = Field(None, max_length=100)
    region: str | None = Field(None, max_length=100)
    phone: str | None = Field(None, max_length=30)
    joined_on: date | None = None
    is_active: bool | None = None


class SalespersonOut(BaseModel):
    id: uuid.UUID
    full_name: str
    email: str
    role: UserRole
    is_active: bool
    must_change_password: bool
    employee_code: str | None = None
    team: str | None = None
    region: str | None = None
    phone: str | None = None
    joined_on: date | None = None
    calls_30d: int = 0
    avg_overall_score_30d: float | None = None


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    size: int


# --- calls ---
class UploadOut(BaseModel):
    call_id: uuid.UUID
    status: CallStatus
    job_id: str


class ProcessIn(BaseModel):
    from_stage: str | None = None


class JobOut(BaseModel):
    job_id: str
    status: CallStatus


class StatusOut(BaseModel):
    status: CallStatus
    stage: str | None
    progress: float
    error: str | None


class PersonRef(BaseModel):
    id: uuid.UUID
    name: str


class CallSummary(BaseModel):
    id: uuid.UUID
    call_started_at: datetime | None
    created_at: datetime
    duration_s: float | None
    salesperson: PersonRef
    customer_ref: str | None
    status: CallStatus
    stage: str | None
    lead_tier: LeadTier | None = None
    lead_score: int | None = None
    overall_score: int | None = None
    lead_confidence: str | None = None


class SegmentOut(ORM):
    turn_idx: int
    speaker: str
    role: str
    start_s: float
    end_s: float
    text: str
    asr_confidence: float | None
    sentiment: str | None
    sentiment_score: float | None


# --- reviews ---
class ReviewIn(BaseModel):
    field: str = Field(
        min_length=1,
        max_length=100,
        description="e.g. lead_tier, lead_score, overall_score, rapport_score",
    )
    human_value: Any = None
    comment: str | None = Field(None, max_length=2000)


class ReviewResolve(BaseModel):
    status: Literal[ReviewStatus.accepted, ReviewStatus.rejected]
    human_value: Any = None
    comment: str | None = Field(None, max_length=2000)


class ReviewOut(ORM):
    id: uuid.UUID
    call_id: uuid.UUID
    reviewer_id: uuid.UUID
    field: str
    ai_value: Any
    human_value: Any
    comment: str | None
    status: ReviewStatus
    resolved_by: uuid.UUID | None
    resolved_at: datetime | None
    resolution_comment: str | None
    created_at: datetime
