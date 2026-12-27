"""Enqueue background jobs. Kept separate so tests can replace it."""

from __future__ import annotations

import uuid


def enqueue_processing(call_id: uuid.UUID, from_stage: str | None = None) -> str:
    from app.workers.tasks import process_call

    result = process_call.delay(str(call_id), from_stage)
    return str(result.id)
