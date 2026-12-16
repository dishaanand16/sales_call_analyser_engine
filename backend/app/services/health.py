import logging
from collections.abc import Callable

import redis
from sqlalchemy import text

from app.core.config import get_settings
from app.db.session import get_engine
from app.services.storage import ensure_bucket

logger = logging.getLogger(__name__)


def _check_postgres() -> None:
    with get_engine().connect() as conn:
        conn.execute(text("SELECT 1"))


def _check_redis() -> None:
    with redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=3) as client:
        client.ping()


CHECKS: dict[str, Callable[[], None]] = {
    "postgres": _check_postgres,
    "redis": _check_redis,
    "storage": ensure_bucket,
}


def check_dependencies() -> dict[str, str]:
    results = {}
    for name, check in CHECKS.items():
        try:
            check()
            results[name] = "ok"
        except Exception:
            # Details go to the log only: driver errors can contain hostnames and usernames.
            logger.exception("Readiness check failed: %s", name)
            results[name] = "unavailable"
    return results
