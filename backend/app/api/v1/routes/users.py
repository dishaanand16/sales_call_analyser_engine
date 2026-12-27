from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError

from app.auth.deps import DB, AdminUser
from app.core.errors import AppError, not_found
from app.core.security import hash_password
from app.db.models import Call, CallAnalysis, SalespersonProfile, User, UserRole
from app.schemas.schemas import Page, SalespersonCreate, SalespersonOut, SalespersonUpdate
from app.services import audit

router = APIRouter(prefix="/users/salespeople", tags=["salespeople"])
PROFILE_FIELDS = ("employee_code", "team", "region", "phone", "joined_on")


def _out(user: User, calls: int = 0, avg: float | None = None) -> SalespersonOut:
    p = user.profile
    return SalespersonOut(
        id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=user.role,
        is_active=user.is_active,
        must_change_password=user.must_change_password,
        **{f: getattr(p, f) if p else None for f in PROFILE_FIELDS},
        calls_30d=calls,
        avg_overall_score_30d=round(avg, 1) if avg is not None else None,
    )


def _get(db: DB, user_id: uuid.UUID) -> User:
    user = db.get(User, user_id)
    if user is None or user.role != UserRole.salesperson:
        raise not_found("Salesperson")
    return user


@router.post("", status_code=201)
def create(body: SalespersonCreate, admin: AdminUser, db: DB, request: Request) -> SalespersonOut:
    user = User(
        email=str(body.email),
        full_name=body.full_name,
        role=UserRole.salesperson,
        password_hash=hash_password(body.temporary_password),
        must_change_password=True,
    )
    user.profile = SalespersonProfile(**body.model_dump(include=set(PROFILE_FIELDS)))
    db.add(user)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "ALREADY_EXISTS", "Email or employee code is already in use") from exc
    audit.record(db, admin, "user.create", "user", user.id, request)
    db.commit()
    return _out(user)


@router.get("")
def list_salespeople(
    _: AdminUser,
    db: DB,
    q: Annotated[str | None, Query(max_length=100)] = None,
    team: str | None = None,
    active: bool | None = None,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[SalespersonOut]:
    query = select(User).outerjoin(User.profile).where(User.role == UserRole.salesperson)
    if q:
        like = f"%{q}%"
        query = query.where(
            or_(
                User.full_name.ilike(like),
                User.email.ilike(like),
                SalespersonProfile.employee_code.ilike(like),
            )
        )
    if team:
        query = query.where(SalespersonProfile.team == team)
    if active is not None:
        query = query.where(User.is_active == active)
    total = db.scalar(select(func.count()).select_from(query.subquery())) or 0
    users = (
        db.scalars(query.order_by(User.full_name).offset((page - 1) * size).limit(size))
        .unique()
        .all()
    )
    since = datetime.now(UTC) - timedelta(days=30)
    stats = {
        row.salesperson_id: (row.n, row.avg)
        for row in db.execute(
            select(
                Call.salesperson_id,
                func.count(CallAnalysis.id).label("n"),
                func.avg(CallAnalysis.overall_score).label("avg"),
            )
            .join(CallAnalysis, (CallAnalysis.call_id == Call.id) & CallAnalysis.is_current)
            .where(
                Call.salesperson_id.in_([u.id for u in users]),
                func.coalesce(Call.call_started_at, Call.created_at) >= since,
            )
            .group_by(Call.salesperson_id)
        )
    }
    items = [_out(u, *(stats.get(u.id, (0, None)))) for u in users]
    return Page(items=items, total=total, page=page, size=size)


@router.get("/{user_id}")
def get_salesperson(user_id: uuid.UUID, _: AdminUser, db: DB) -> SalespersonOut:
    return _out(_get(db, user_id))


@router.patch("/{user_id}")
def update(
    user_id: uuid.UUID, body: SalespersonUpdate, admin: AdminUser, db: DB, request: Request
) -> SalespersonOut:
    user = _get(db, user_id)
    data = body.model_dump(exclude_unset=True)
    if "full_name" in data:
        user.full_name = data.pop("full_name")
    if "is_active" in data:
        user.is_active = data.pop("is_active")
    if data:
        user.profile = user.profile or SalespersonProfile(user_id=user.id)
        for key, value in data.items():
            setattr(user.profile, key, value)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise AppError(409, "ALREADY_EXISTS", "Employee code is already in use") from exc
    audit.record(db, admin, "user.update", "user", user.id, request)
    db.commit()
    return _out(user)
