from __future__ import annotations

import shutil
import uuid
from datetime import UTC, date, datetime, timedelta
from typing import Any

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import Call, CallAnalysis, CallStatus, User
from app.schemas.schemas import CallSummary, PersonRef
from app.services.audio_check import CheckedAudio
from app.services.storage import Storage


def summary(call: Call) -> CallSummary:
    a = call.analysis
    return CallSummary(
        id=call.id,
        call_started_at=call.call_started_at,
        created_at=call.created_at,
        duration_s=float(call.duration_s) if call.duration_s is not None else None,
        salesperson=PersonRef(id=call.salesperson.id, name=call.salesperson.full_name),
        customer_ref=call.customer_ref,
        status=call.status,
        stage=call.stage,
        lead_tier=a.lead_tier if a else None,
        lead_score=a.lead_score if a else None,
        overall_score=a.overall_score if a else None,
        lead_confidence=a.lead_confidence if a else None,
    )


def create_call(
    db: Session,
    storage: Storage,
    audio: CheckedAudio,
    *,
    uploader: User,
    salesperson: User,
    meta: dict[str, Any],
) -> Call:
    s = get_settings()
    today = date.today()
    call = Call(
        id=uuid.uuid4(),
        salesperson_id=salesperson.id,
        uploaded_by=uploader.id,
        duration_s=round(audio.duration_s, 2),
        channels=audio.channels,
        audio_sha256=audio.sha256,
        consent_obtained=True,
        consent_notice_version=s.consent_notice_version,
        status=CallStatus.queued,
        audio_retention_until=today + timedelta(days=s.audio_retention_days),
        transcript_retention_until=today + timedelta(days=s.transcript_retention_days),
        **meta,
    )
    key = f"calls/{call.id}/audio.{audio.ext}"
    try:
        storage.put_file(key, audio.path, audio.content_type)
    finally:
        shutil.rmtree(audio.path.parent, ignore_errors=True)
    call.audio_uri = key
    db.add(call)
    db.flush()
    return call


def delete_call(db: Session, storage: Storage, call: Call) -> None:
    """Erase audio and every derived record; keep a tombstone row for the audit trail."""
    if call.audio_uri:
        storage.delete(call.audio_uri)
    from app.db.models import HumanReview, ProcessingJob, TranscriptSegment

    for model in (TranscriptSegment, CallAnalysis, HumanReview, ProcessingJob):
        db.query(model).filter(model.call_id == call.id).delete()
    shutil.rmtree(get_settings().work_dir / str(call.id), ignore_errors=True)
    call.audio_uri = None
    call.customer_ref = None
    call.original_filename = None
    call.status = CallStatus.deleted
    call.error_message = None


def mark_queued(db: Session, call: Call) -> None:
    call.status = CallStatus.queued
    call.error_message = None
    call.progress = 0.0
    call.stage = None


def set_current_analysis(db: Session, call_id: uuid.UUID, analysis: CallAnalysis) -> None:
    db.execute(
        update(CallAnalysis)
        .where(CallAnalysis.call_id == call_id, CallAnalysis.is_current)
        .values(is_current=False)
    )
    db.flush()
    db.add(analysis)


def now() -> datetime:
    return datetime.now(UTC)
