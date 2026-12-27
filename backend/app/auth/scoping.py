"""The one place that decides which calls a user may see. Never filter in the frontend."""

from __future__ import annotations

import uuid

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.core.errors import not_found
from app.db.models import Call, CallStatus, User, UserRole


def scoped_calls(user: User) -> Select[Call]:
    query = select(Call).where(Call.status != CallStatus.deleted)
    if user.role != UserRole.admin:
        query = query.where(Call.salesperson_id == user.id)
    return query


def get_call_or_404(db: Session, user: User, call_id: uuid.UUID) -> Call:
    """404 (not 403) for other people's calls, so their existence is not revealed."""
    call = db.scalars(scoped_calls(user).where(Call.id == call_id)).unique().first()
    if call is None:
        raise not_found()
    return call
