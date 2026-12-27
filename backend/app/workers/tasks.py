"""process_call: download the audio, run sales_ml, store transcript and analysis."""

from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    Call,
    CallAnalysis,
    CallStatus,
    LeadTier,
    ProcessingJob,
    TranscriptSegment,
)
from app.db.session import session_factory
from app.services import call_service
from app.services.storage import get_storage
from app.workers.celery_app import celery_app

if TYPE_CHECKING:
    from sales_ml.context import CallContext

logger = logging.getLogger(__name__)


def run_pipeline(
    audio: Path, work_dir: Path, salesperson_name: str, from_stage: str | None, progress: Any
) -> CallContext:
    """The ML entry point. Replaced in tests."""
    from sales_ml.pipeline import new_context, run

    return run(new_context(audio, work_dir, salesperson_name), from_stage, progress)


class _Progress:
    """Writes the current stage to the call row and one processing_jobs row per stage."""

    def __init__(self, db: Session, call: Call) -> None:
        self.db, self.call = db, call
        self.job: ProcessingJob | None = None

    def _close(self, status: str, error: str | None = None) -> None:
        if self.job:
            self.job.status, self.job.finished_at, self.job.error = status, datetime.now(UTC), error

    def __call__(self, stage: str, fraction: float) -> None:
        self._close("completed")
        self.call.stage, self.call.progress = stage, fraction
        if stage != "done":
            self.job = ProcessingJob(
                call_id=self.call.id, stage=stage, status="running", started_at=datetime.now(UTC)
            )
            self.db.add(self.job)
        self.db.commit()

    def fail(self, error: str) -> None:
        self._close("failed", error)


def _analysis(call: Call, ctx: CallContext) -> CallAnalysis:
    r: dict[str, Any] = ctx.report or {}
    lead = r["customer_analysis"]["lead"]
    perf = r["salesperson_analysis"]
    f = ctx.features
    rollups = perf["assessed"]["rollups"]
    objections = r["customer_analysis"]["assessed"]["objections"]
    return CallAnalysis(
        call_id=call.id,
        is_current=True,
        pipeline_version=r["versions"]["pipeline"],
        rubric_version=f"lead {lead['rubric_version']}, performance "
        f"{r['versions']['performance_rubric']}",
        agent_talk_ratio=f.get("agent_talk_ratio"),
        interruptions_by_agent=f.get("interruptions_by_agent"),
        long_pauses=f.get("long_pauses_gt3s"),
        filler_per_min=f.get("filler_per_min"),
        agent_wpm=f.get("agent_wpm"),
        customer_questions=f.get("customer_questions"),
        lead_score=lead["score"],
        lead_tier=LeadTier(lead["tier"]),
        lead_score_type=lead["score_type"],
        lead_confidence=lead["confidence"],
        next_step_committed=lead["next_step_committed"],
        unresolved_objections=sum(not o["resolved"] for o in objections),
        overall_score=perf["overall_score"],
        communication_score=rollups.get("communication"),
        rapport_score=rollups.get("rapport"),
        enthusiasm_score=rollups.get("enthusiasm"),
        listening_score=rollups.get("listening"),
        objection_score=rollups.get("objection_handling"),
        report=r,
    )


def save_results(db: Session, call: Call, ctx: CallContext) -> None:
    db.execute(delete(TranscriptSegment).where(TranscriptSegment.call_id == call.id))
    db.add_all(
        TranscriptSegment(
            call_id=call.id,
            turn_idx=t.turn_idx,
            speaker=t.speaker,
            role=t.role,
            start_s=round(t.start, 2),
            end_s=round(t.end, 2),
            text=t.text,
            asr_confidence=t.confidence,
            sentiment=t.sentiment,
            sentiment_score=t.sentiment_score,
        )
        for t in ctx.turns
    )
    assert ctx.report is not None  # noqa: S101
    ctx.report.update(
        {
            "call_id": str(call.id),
            "salesperson": {"id": str(call.salesperson_id), "name": call.salesperson.full_name},
            "call_started_at": call.call_started_at.isoformat() if call.call_started_at else None,
        }
    )
    call_service.set_current_analysis(db, call.id, _analysis(call, ctx))
    call.channels = ctx.channels
    call.status, call.stage, call.progress = CallStatus.completed, "done", 1.0
    call.error_message = None


def process(call_id: uuid.UUID, from_stage: str | None = None) -> None:
    with session_factory()() as db:
        call = db.scalars(select(Call).where(Call.id == call_id)).unique().first()
        if call is None or call.status == CallStatus.deleted:
            logger.warning("Call %s not found or deleted; skipping", call_id)
            return
        work = get_settings().work_dir / str(call.id)
        work.mkdir(parents=True, exist_ok=True)
        call.status, call.error_message = CallStatus.processing, None
        db.commit()
        progress = _Progress(db, call)
        try:
            audio = work / f"input.{(call.audio_uri or 'x.wav').rsplit('.', 1)[-1]}"
            if call.audio_uri and not audio.exists():
                get_storage().download(call.audio_uri, audio)
            ctx = run_pipeline(audio, work, call.salesperson.full_name, from_stage, progress)
            save_results(db, call, ctx)
            db.commit()
        except Exception as exc:
            db.rollback()
            logger.exception("Processing failed for call %s", call_id)
            progress.fail(type(exc).__name__)
            call.status = CallStatus.failed
            # Exception text can contain file paths; keep the user-facing message generic.
            call.error_message = f"Processing failed at stage '{call.stage}' ({type(exc).__name__})"
            db.commit()
            raise


@celery_app.task(name="calls.process", acks_late=True)  # type: ignore[untyped-decorator]
def process_call(call_id: str, from_stage: str | None = None) -> None:
    process(uuid.UUID(call_id), from_stage)
