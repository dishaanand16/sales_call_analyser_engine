from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Request
from sqlalchemy import func, select

from app.auth.deps import DB, AdminUser
from app.core.errors import AppError, not_found
from app.db.models import HumanReview, ReviewStatus
from app.schemas.schemas import Page, ReviewOut, ReviewResolve
from app.services import audit, call_service

router = APIRouter(prefix="/reviews", tags=["reviews"])


@router.get("")
def review_queue(
    _: AdminUser,
    db: DB,
    status: ReviewStatus | None = ReviewStatus.open,
    page: Annotated[int, Query(ge=1)] = 1,
    size: Annotated[int, Query(ge=1, le=100)] = 20,
) -> Page[ReviewOut]:
    q = select(HumanReview)
    if status:
        q = q.where(HumanReview.status == status)
    total = db.scalar(select(func.count()).select_from(q.subquery())) or 0
    rows = db.scalars(q.order_by(HumanReview.created_at).offset((page - 1) * size).limit(size))
    return Page(
        items=[ReviewOut.model_validate(r) for r in rows], total=total, page=page, size=size
    )


@router.patch("/{review_id}")
def resolve(
    review_id: uuid.UUID, body: ReviewResolve, admin: AdminUser, db: DB, request: Request
) -> ReviewOut:
    review = db.get(HumanReview, review_id)
    if review is None:
        raise not_found("Review")
    if review.status != ReviewStatus.open:
        raise AppError(409, "ALREADY_RESOLVED", "This review has already been resolved")
    review.status = body.status
    if body.status == ReviewStatus.accepted and body.human_value is not None:
        review.human_value = body.human_value
    review.resolution_comment = body.comment
    review.resolved_by, review.resolved_at = admin.id, call_service.now()
    audit.record(db, admin, "review.resolve", "review", review.id, request)
    db.commit()
    return ReviewOut.model_validate(review)
