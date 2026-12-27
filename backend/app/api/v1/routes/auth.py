from __future__ import annotations

from datetime import UTC, datetime

import jwt
from fastapi import APIRouter, Request
from sqlalchemy import select

from app.auth.deps import DB, CurrentUser
from app.core.config import get_settings
from app.core.errors import AppError
from app.core.ratelimit import limiter
from app.core.security import create_token, decode_token, hash_password, verify_password
from app.db.models import User
from app.schemas.schemas import ChangePasswordIn, LoginIn, RefreshIn, TokenOut, UserOut

router = APIRouter(prefix="/auth", tags=["auth"])


def _tokens(user: User) -> TokenOut:
    access, expires = create_token(user.id, user.role.value, "access")
    refresh, _ = create_token(user.id, user.role.value, "refresh")
    return TokenOut(
        access_token=access,
        refresh_token=refresh,
        expires_in=expires,
        user=UserOut.model_validate(user),
    )


@router.post("/login")
@limiter.limit(get_settings().login_rate_limit)
def login(request: Request, body: LoginIn, db: DB) -> TokenOut:
    user = db.scalars(select(User).where(User.email == body.email)).unique().first()
    if not verify_password(body.password, user.password_hash if user else None) or not user:
        raise AppError(401, "INVALID_CREDENTIALS", "Email or password is incorrect")
    if not user.is_active:
        raise AppError(401, "INVALID_CREDENTIALS", "Email or password is incorrect")
    user.last_login_at = datetime.now(UTC)
    db.commit()
    return _tokens(user)


@router.post("/refresh")
def refresh(body: RefreshIn, db: DB) -> TokenOut:
    try:
        payload = decode_token(body.refresh_token, "refresh")
        user = db.get(User, payload["sub"])
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise AppError(401, "UNAUTHORIZED", "Refresh token is invalid or expired") from exc
    if user is None or not user.is_active:
        raise AppError(401, "UNAUTHORIZED", "Account not found or deactivated")
    return _tokens(user)


@router.get("/me")
def me(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.post("/change-password", status_code=204)
def change_password(body: ChangePasswordIn, user: CurrentUser, db: DB) -> None:
    if not verify_password(body.current_password, user.password_hash):
        raise AppError(400, "INVALID_CREDENTIALS", "Current password is incorrect")
    if body.new_password == body.current_password:
        raise AppError(400, "PASSWORD_UNCHANGED", "Choose a different password")
    user.password_hash = hash_password(body.new_password)
    user.must_change_password = False
    db.commit()
