from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.deps import DB, AdminUser, CurrentUser
from app.auth.scoping import get_call_or_404, scoped_calls
from app.core.errors import AppError, not_found
from app.db.models import (
    Call,
    CallAnalysis,
    CallStatus,
    HumanReview,
    LeadTier,
    ReviewStatus,
    TranscriptSegment,
    User,
    UserRole,
)
from app.schemas.schemas import (
    CallSummary,
    JobOut,
    Page,
    ProcessIn,
    ReviewIn,
    ReviewOut,
    SegmentOut,
    StatusOut,
    UploadOut,
)
from app.services import audit, call_service, queue
from app.services.audio_check import save_and_check
from app.services.storage import Storage, get_storage

router = APIRouter(prefix="/calls", tags=["calls"])
StorageDep = Annotated[Storage, Depends(get_storage)]
STAGES = ("normalize", "asr", "diarization", "roles", "features", "sentiment", "llm", "scoring")
REVIEWABLE = {
    "lead_tier": "lead_tier",
    "lead_score": "lead_score",
    "overall_score": "overall_score",
    "communication_score": "communication_score",
    "rapport_score": "rapport_score",
    "enthusiasm_score": "enthusiasm_score",
    "listening_score": "listening_score",
    "objection_score": "objection_score",
}
SORTS = {
    "call_started_at": func.coalesce(Call.call_started_at, Call.created_at),
    "lead_score": CallAnalysis.lead_score,
    "overall_score": CallAnalysis.overall_score,
    "duration_s": Call.duration_s,
}


def _salesperson_for(db: Session, user: User, salesperson_id: uuid.UUID | None) -> User:
    if user.role == UserRole.salesperson:
        return user  # salespeople can only upload their own calls
    if salesperson_id is None:
        raise AppError(422, "VALIDATION_ERROR", "salesperson_id is required for admins")
    target = db.get(User, salesperson_id)
    if target is None or target.role != UserRole.salesperson or not target.is_active:
        raise not_found("Salesperson")
    return target


@router.post("", status_code=202)
def upload(
    request: Request,
    user: CurrentUser,
    db: DB,
    storage: StorageDep,
    file: Annotated[UploadFile, File()],
    consent_obtained: Annotated[bool, Form()],
    consent_method: Annotated[Literal["ivr_notice", "verbal", "written"], Form()],
    salesperson_id: Annotated[uuid.UUID | None, Form()] = None,
    call_started_at: Annotated[datetime | None, Form()] = None,
    customer_ref: Annotated[str | None, Form(max_length=100)] = None,
    language_hint: Annotated[str, Form(max_length=10)] = "en",
    lead_source: Annotated[str | None, Form(max_length=100)] = None,
    industry: Annotated[str | None, Form(max_length=100)] = None,
) -> UploadOut:
    if not consent_obtained:
        raise AppError(422, "CONSENT_REQUIRED", "Recording consent must be confirmed")
    salesperson = _salesperson_for(db, user, salesperson_id)
    audio = save_and_check(file.file)
    call = call_service.create_call(
        db,
        storage,
        audio,
        uploader=user,
        salesperson=salesperson,
        meta={
            "consent_method": consent_method,
            "call_started_at": call_started_at,
            "customer_ref": customer_ref,
            "language_hint": language_hint,
            "lead_source": lead_source,
            "industry": industry,
            "original_filename": (file.filename or "")[:200] or None,
        },
    )
    audit.record(db, user, "call.upload", "call", call.id, request)
    db.commit()
    job_id = queue.enqueue_processing(call.id)
    return UploadOut(call_id=call.id, status=call.status, job_id=job_id)


@router.get("")
def list_calls(
    user: CurrentUser,
    db: DB,
    from_: Annotated[date | None, Query(alias="from")] = None,
    to: date | None = None,
    salesperson_id: uuid.UUID | None = None,
    lead_tier: LeadTier | None = None,
    status: CallStatus | None = None,
    min_score: Annotated[int | None, Query(ge=0, le=100)] = None,
    max_score: Annotated[int | None, Query(ge=0, le=100)] = None,
    sort: str = "-call_started_at",
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[CallSummary]:
    when = func.coalesce(Call.call_started_at, Call.created_at)
    q = scoped_calls(user).outerjoin(
        CallAnalysis, (CallAnalysis.call_id == Call.id) & CallAnalysis.is_current
    )
    if from_:
        q = q.where(func.date(when) >= from_)
    if to:
        q = q.where(func.date(when) <= to)
    if salesperson_id and user.role == UserRole.admin:
        q = q.where(Call.salesperson_id == salesperson_id)
    if lead_tier:
        q = q.where(CallAnalysis.lead_tier == lead_tier)
    if status:
        q = q.where(Call.status == status)
    if min_score is not None:
        q = q.where(CallAnalysis.lead_score >= min_score)
    if max_score is not None:
        q = q.where(CallAnalysis.lead_score <= max_score)
    key = sort.lstrip("-")
    if key not in SORTS:
        raise AppError(422, "VALIDATION_ERROR", f"sort must be one of {', '.join(SORTS)}")
    col = SORTS[key]
    order = col.desc().nulls_last() if sort.startswith("-") else col.asc().nulls_last()
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    calls = (
        db.scalars(q.order_by(order, Call.id).offset((page - 1) * size).limit(size)).unique().all()
    )
    return Page(items=[call_service.summary(c) for c in calls], total=total, page=page, size=size)


@router.get("/{call_id}")
def get_call(call_id: uuid.UUID, user: CurrentUser, db: DB) -> CallSummary:
    return call_service.summary(get_call_or_404(db, user, call_id))


@router.get("/{call_id}/status")
def get_status(call_id: uuid.UUID, user: CurrentUser, db: DB) -> StatusOut:
    call = get_call_or_404(db, user, call_id)
    return StatusOut(
        status=call.status,
        stage=call.stage,
        progress=round(call.progress, 2),
        error=call.error_message,
    )


@router.get("/{call_id}/analysis")
def get_analysis(call_id: uuid.UUID, user: CurrentUser, db: DB, request: Request) -> dict[str, Any]:
    call = get_call_or_404(db, user, call_id)
    if call.analysis is None:
        raise AppError(409, "ANALYSIS_NOT_READY", f"The call is {call.status.value}")
    reviews = db.scalars(
        select(HumanReview).where(HumanReview.call_id == call.id).order_by(HumanReview.created_at)
    ).all()
    report = dict(call.analysis.report)
    report["human_review"] = {
        "status": "reviewed"
        if any(r.status != ReviewStatus.open for r in reviews)
        else "disputed"
        if reviews
        else "not_reviewed",
        "disputes": [ReviewOut.model_validate(r).model_dump(mode="json") for r in reviews],
    }
    audit.record(db, user, "report.view", "call", call.id, request)
    db.commit()
    return report


@router.get("/{call_id}/transcript")
def get_transcript(call_id: uuid.UUID, user: CurrentUser, db: DB) -> list[SegmentOut]:
    call = get_call_or_404(db, user, call_id)
    rows = db.scalars(
        select(TranscriptSegment)
        .where(TranscriptSegment.call_id == call.id)
        .order_by(TranscriptSegment.turn_idx)
    ).all()
    return [SegmentOut.model_validate(r) for r in rows]


@router.get("/{call_id}/audio")
def get_audio(
    call_id: uuid.UUID, user: CurrentUser, db: DB, storage: StorageDep, request: Request
) -> StreamingResponse:
    call = get_call_or_404(db, user, call_id)
    if not call.audio_uri:
        raise AppError(410, "AUDIO_DELETED", "The recording has been deleted")
    body, length = storage.stream(call.audio_uri)
    audit.record(db, user, "audio.play", "call", call.id, request)
    db.commit()
    ext = call.audio_uri.rsplit(".", 1)[-1]
    mime = {"wav": "audio/wav", "mp3": "audio/mpeg", "m4a": "audio/mp4", "ogg": "audio/ogg"}
    return StreamingResponse(
        body,
        media_type=mime.get(ext, "application/octet-stream"),
        headers={"Content-Length": str(length), "Cache-Control": "no-store"},
    )


@router.delete("/{call_id}", status_code=204)
def delete(
    call_id: uuid.UUID, admin: AdminUser, db: DB, storage: StorageDep, request: Request
) -> None:
    call = get_call_or_404(db, admin, call_id)
    call_service.delete_call(db, storage, call)
    audit.record(db, admin, "call.delete", "call", call.id, request)
    db.commit()


@router.post("/{call_id}/process", status_code=202)
def reprocess(
    call_id: uuid.UUID, body: ProcessIn, admin: AdminUser, db: DB, request: Request
) -> JobOut:
    call = get_call_or_404(db, admin, call_id)
    if body.from_stage and body.from_stage not in STAGES:
        raise AppError(422, "VALIDATION_ERROR", f"from_stage must be one of {', '.join(STAGES)}")
    if call.status in (CallStatus.queued, CallStatus.processing):
        raise AppError(409, "ALREADY_PROCESSING", "The call is already being processed")
    if not call.audio_uri and (body.from_stage in (None, "normalize", "asr")):
        raise AppError(410, "AUDIO_DELETED", "The recording has been deleted")
    call_service.mark_queued(db, call)
    audit.record(db, admin, "call.reprocess", "call", call.id, request)
    db.commit()
    return JobOut(job_id=queue.enqueue_processing(call.id, body.from_stage), status=call.status)


@router.post("/{call_id}/reviews", status_code=201)
def create_review(
    call_id: uuid.UUID, body: ReviewIn, user: CurrentUser, db: DB, request: Request
) -> ReviewOut:
    """Salespeople dispute an AI value on their own call; admins record a correction."""
    call = get_call_or_404(db, user, call_id)
    if call.analysis is None:
        raise AppError(409, "ANALYSIS_NOT_READY", "There is no analysis to review yet")
    column = REVIEWABLE.get(body.field)
    ai_value = getattr(call.analysis, column) if column else None
    is_admin = user.role == UserRole.admin
    review = HumanReview(
        call_id=call.id,
        reviewer_id=user.id,
        field=body.field,
        ai_value=getattr(ai_value, "value", ai_value),
        human_value=body.human_value,
        comment=body.comment,
        status=ReviewStatus.accepted if is_admin else ReviewStatus.open,
        resolved_by=user.id if is_admin else None,
        resolved_at=call_service.now() if is_admin else None,
    )
    db.add(review)
    db.flush()
    audit.record(db, user, "review.create", "review", review.id, request)
    db.commit()
    return ReviewOut.model_validate(review)
