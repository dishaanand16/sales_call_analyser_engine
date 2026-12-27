from __future__ import annotations

import uuid
from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query

from app.auth.deps import DB, AdminUser, CurrentUser, SalespersonUser
from app.core.errors import AppError, not_found
from app.db.models import User, UserRole
from app.services import dashboard_service as svc

router = APIRouter(tags=["dashboard"])
From = Annotated[date | None, Query(alias="from")]


@router.get("/dashboard/me")
def my_dashboard(
    user: SalespersonUser, db: DB, from_: From = None, to: date | None = None
) -> dict[str, Any]:
    return svc.personal(db, user, from_, to)


@router.get("/dashboard/salespeople/{user_id}")
def salesperson_dashboard(
    user_id: uuid.UUID, _: AdminUser, db: DB, from_: From = None, to: date | None = None
) -> dict[str, Any]:
    user = db.get(User, user_id)
    if user is None or user.role != UserRole.salesperson:
        raise not_found("Salesperson")
    return svc.personal(db, user, from_, to)


@router.get("/dashboard/admin")
def admin_dashboard(
    _: AdminUser, db: DB, from_: From = None, to: date | None = None, team: str | None = None
) -> dict[str, Any]:
    return svc.admin(db, from_, to, team)


@router.get("/dashboard/admin/compare")
def compare(
    _: AdminUser,
    db: DB,
    ids: Annotated[str, Query(description="comma-separated")],
    from_: From = None,
    to: date | None = None,
) -> dict[str, Any]:
    try:
        parsed = list(dict.fromkeys(uuid.UUID(i.strip()) for i in ids.split(",") if i.strip()))
    except ValueError as exc:
        raise AppError(422, "VALIDATION_ERROR", "ids must be comma-separated UUIDs") from exc
    if not 2 <= len(parsed) <= 4:
        raise AppError(422, "VALIDATION_ERROR", "Choose 2 to 4 salespeople to compare")
    return svc.compare(db, parsed, from_, to)


@router.get("/reports/history")
def history(
    user: CurrentUser,
    db: DB,
    salesperson_id: uuid.UUID | None = None,
    granularity: Literal["week", "month"] = "month",
    from_: From = None,
    to: date | None = None,
) -> dict[str, Any]:
    if user.role == UserRole.salesperson:
        if salesperson_id not in (None, user.id):
            raise not_found("Salesperson")
        salesperson_id = user.id
    return svc.history(db, salesperson_id, granularity, from_, to)
