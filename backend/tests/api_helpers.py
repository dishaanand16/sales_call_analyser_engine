"""Factories shared by the backend tests."""

from __future__ import annotations

import uuid
from typing import Any

from app.core.security import create_token, hash_password
from app.db.models import SalespersonProfile, User, UserRole
from sqlalchemy.orm import Session

PASSWORD = "correct-horse-battery"


def make_user(
    db: Session,
    email: str,
    role: UserRole,
    name: str | None = None,
    team: str | None = None,
    active: bool = True,
) -> User:
    user = User(
        email=email,
        full_name=name or email.split("@")[0].title(),
        role=role,
        password_hash=hash_password(PASSWORD),
        is_active=active,
    )
    if role == UserRole.salesperson:
        user.profile = SalespersonProfile(team=team)
    db.add(user)
    db.commit()
    return user


def auth(user: User) -> dict[str, str]:
    token, _ = create_token(user.id, user.role.value, "access")
    return {"Authorization": f"Bearer {token}"}


def wav_bytes(seconds: float = 1.0) -> bytes:
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(8000)
        w.writeframes(b"\x00\x00" * int(8000 * seconds))
    return buf.getvalue()


def analysed_call(
    db: Session,
    salesperson: User,
    skill: float = 0.6,
    seed: int = 1,
    days_ago: int = 1,
    uploader: User | None = None,
) -> Any:
    """A completed call scored by the real sales_ml code on a synthetic transcript."""
    import random
    from datetime import UTC, date, datetime, timedelta

    from app.db.models import Call, CallStatus
    from app.services.demo import synthetic_context
    from app.workers.tasks import save_results

    ctx = synthetic_context(random.Random(seed), salesperson.full_name, skill)
    call = Call(
        id=uuid.uuid4(),
        salesperson_id=salesperson.id,
        uploaded_by=(uploader or salesperson).id,
        call_started_at=datetime.now(UTC) - timedelta(days=days_ago),
        duration_s=round(ctx.duration_s, 2),
        consent_obtained=True,
        consent_method="verbal",
        consent_notice_version="v1",
        status=CallStatus.processing,
        audio_uri=f"calls/{uuid.uuid4()}/audio.wav",
        audio_retention_until=date.today() + timedelta(days=90),
        transcript_retention_until=date.today() + timedelta(days=365),
    )
    db.add(call)
    db.flush()
    db.refresh(call)
    save_results(db, call, ctx)
    db.commit()
    return call
