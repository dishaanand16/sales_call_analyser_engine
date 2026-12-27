from __future__ import annotations

import ipaddress
import uuid

from fastapi import Request
from sqlalchemy.orm import Session

from app.db.models import AuditLog, User


def _ip(host: str) -> str | None:
    """The column is inet: keep only real addresses (test clients and sockets have none)."""
    try:
        return str(ipaddress.ip_address(host))
    except ValueError:
        return None


def record(
    db: Session,
    actor: User | None,
    action: str,
    target_type: str | None = None,
    target_id: uuid.UUID | None = None,
    request: Request | None = None,
) -> None:
    """Add an audit entry to the current transaction (the caller commits)."""
    ip = _ip(request.client.host) if request and request.client else None
    db.add(
        AuditLog(
            actor_id=actor.id if actor else None,
            action=action,
            target_type=target_type,
            target_id=target_id,
            ip=ip,
        )
    )
