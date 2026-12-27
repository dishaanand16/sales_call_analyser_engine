"""Create the first admin, and optionally demo salespeople with synthetic analysed calls.

python -m app.scripts.seed            # admin from ADMIN_EMAIL / ADMIN_PASSWORD
python -m app.scripts.seed --demo     # plus 3 demo salespeople and about 60 calls
"""

from __future__ import annotations

import argparse
import os
import random
import uuid
from datetime import UTC, date, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.db.models import Call, CallStatus, SalespersonProfile, User, UserRole
from app.db.session import session_factory
from app.services.demo import synthetic_context
from app.workers.tasks import save_results

DEMO_PEOPLE = [
    ("Priya Nair", "priya.demo@example.com", "Enterprise", "West", 0.8),
    ("Rahul Mehta", "rahul.demo@example.com", "Enterprise", "West", 0.55),
    ("Arjun Rao", "arjun.demo@example.com", "SMB", "South", 0.3),
]
DEMO_PASSWORD_ENV = "DEMO_PASSWORD"  # noqa: S105 - a variable name


def ensure_admin(db: Session) -> User:
    email = os.environ.get("ADMIN_EMAIL")
    password = os.environ.get("ADMIN_PASSWORD")
    if not email or not password:
        raise SystemExit("Set ADMIN_EMAIL and ADMIN_PASSWORD (see .env)")
    user = db.scalars(select(User).where(User.email == email)).unique().first()
    if user:
        print(f"Admin {email} already exists")
        return user
    user = User(
        email=email,
        full_name="Administrator",
        role=UserRole.admin,
        password_hash=hash_password(password),
    )
    db.add(user)
    db.commit()
    print(f"Created admin {email}")
    return user


def seed_demo(db: Session, admin: User, calls_per_person: int = 20, seed: int = 7) -> None:
    rng = random.Random(seed)  # noqa: S311 - demo data
    password = os.environ.get(DEMO_PASSWORD_ENV) or os.environ["ADMIN_PASSWORD"]
    today = datetime.now(UTC)
    for name, email, team, region, skill in DEMO_PEOPLE:
        if db.scalars(select(User).where(User.email == email)).unique().first():
            print(f"{email} exists, skipping")
            continue
        user = User(
            email=email,
            full_name=name,
            role=UserRole.salesperson,
            password_hash=hash_password(password),
        )
        user.profile = SalespersonProfile(
            team=team, region=region, employee_code=f"DEMO-{name.split()[0].upper()}"
        )
        db.add(user)
        db.flush()
        for _ in range(calls_per_person):
            # Within the dashboards' default 30-day range, so the demo leaderboard has enough calls.
            started = today - timedelta(days=rng.randint(0, 29), hours=rng.randint(0, 9))
            ctx = synthetic_context(rng, name, skill)
            call = Call(
                id=uuid.uuid4(),
                salesperson_id=user.id,
                uploaded_by=admin.id,
                customer_ref=f"DEMO-LEAD-{rng.randint(10000, 99999)}",
                call_started_at=started,
                duration_s=round(ctx.duration_s, 2),
                consent_obtained=True,
                consent_method="ivr_notice",
                consent_notice_version="demo",
                status=CallStatus.processing,
                channels=2,
                audio_retention_until=date.today() + timedelta(days=90),
                transcript_retention_until=date.today() + timedelta(days=365),
                lead_source=rng.choice(["referral", "inbound", "outbound"]),
            )
            db.add(call)
            db.flush()
            db.refresh(call)
            save_results(db, call, ctx)
        db.commit()
        print(f"Created {name} with {calls_per_person} demo calls")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--demo", action="store_true", help="add demo salespeople and calls")
    args = p.parse_args()
    with session_factory()() as db:
        admin = ensure_admin(db)
        if args.demo:
            seed_demo(db, admin)


if __name__ == "__main__":
    main()
