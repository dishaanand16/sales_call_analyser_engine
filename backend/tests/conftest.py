"""Backend tests run against a real Postgres database named <POSTGRES_DB>_test."""

from __future__ import annotations

import os
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

# Without a repo .env (as in CI) the required settings must come from somewhere.
if not (Path(__file__).resolve().parents[2] / ".env").exists():
    os.environ.setdefault("POSTGRES_PASSWORD", "test")
    os.environ.setdefault("S3_ACCESS_KEY", "test")
    os.environ.setdefault("S3_SECRET_KEY", "test")
    os.environ.setdefault("JWT_SECRET", "test-secret-" + "x" * 32)

from app.core.config import get_settings  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

settings = get_settings()
TEST_DB = settings.postgres_db.removesuffix("_test") + "_test"
os.environ["POSTGRES_DB"] = TEST_DB
get_settings.cache_clear()

from api_helpers import make_user  # noqa: E402
from app.core.ratelimit import limiter  # noqa: E402
from app.db.models import User, UserRole  # noqa: E402
from app.db.session import get_engine, session_factory  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services import audio_check, queue  # noqa: E402
from app.services.storage import get_storage  # noqa: E402


def _create_database() -> None:
    admin_url = get_settings().database_url.set(database="postgres")
    engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with engine.connect() as conn:
        if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :d"), {"d": TEST_DB}):
            conn.execute(text(f'CREATE DATABASE "{TEST_DB}"'))
    engine.dispose()


@pytest.fixture(scope="session", autouse=True)
def database() -> Iterator[None]:
    from alembic import command
    from alembic.config import Config

    _create_database()
    cfg = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    cfg.attributes["configure_logger"] = False
    command.downgrade(cfg, "base")  # also proves the downgrade works
    command.upgrade(cfg, "head")
    yield
    get_engine().dispose()


@pytest.fixture(autouse=True)
def clean(database: None) -> Iterator[None]:
    yield
    with get_engine().begin() as conn:
        tables = conn.scalars(
            text(
                "SELECT tablename FROM pg_tables WHERE schemaname='public' "
                "AND tablename <> 'alembic_version'"
            )
        ).all()
        conn.execute(text(f"TRUNCATE {', '.join(tables)} CASCADE"))
    limiter.reset()


@pytest.fixture
def db() -> Iterator[Session]:
    with session_factory()() as session:
        yield session


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put_file(self, key: str, path: Path, content_type: str) -> None:
        self.objects[key] = path.read_bytes()

    def download(self, key: str, path: Path) -> None:
        path.write_bytes(self.objects[key])

    def stream(self, key: str) -> tuple[Iterator[bytes], int]:
        data = self.objects[key]
        return iter([data]), len(data)

    def delete(self, key: str) -> None:
        self.objects.pop(key, None)


@pytest.fixture
def storage() -> FakeStorage:
    return FakeStorage()


@pytest.fixture
def enqueued(monkeypatch: pytest.MonkeyPatch) -> list[tuple[uuid.UUID, str | None]]:
    jobs: list[tuple[uuid.UUID, str | None]] = []

    def fake(call_id: uuid.UUID, from_stage: str | None = None) -> str:
        jobs.append((call_id, from_stage))
        return f"job-{len(jobs)}"

    monkeypatch.setattr(queue, "enqueue_processing", fake)
    return jobs


@pytest.fixture(autouse=True)
def fake_probe(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Uploads report 120 s, 2 channels unless a test changes it."""
    result: dict[str, Any] = {"duration": 120.0, "channels": 2}
    monkeypatch.setattr(audio_check, "probe", lambda _p: (result["duration"], result["channels"]))
    return result


@pytest.fixture(autouse=True)
def work_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.setattr(get_settings(), "work_dir", tmp_path / "work")
    return tmp_path / "work"


@pytest.fixture
def client(storage: FakeStorage, enqueued: list[Any]) -> Iterator[TestClient]:
    app = create_app()
    app.dependency_overrides[get_storage] = lambda: storage
    with TestClient(app) as c:
        yield c


@pytest.fixture
def admin(db: Session) -> User:
    return make_user(db, "admin@example.com", UserRole.admin, "Admin")


@pytest.fixture
def alice(db: Session) -> User:
    return make_user(db, "alice@example.com", UserRole.salesperson, "Alice Rao", "Enterprise")


@pytest.fixture
def bob(db: Session) -> User:
    return make_user(db, "bob@example.com", UserRole.salesperson, "Bob Shah", "SMB")


@pytest.fixture(scope="session")
def has_ffprobe() -> bool:
    return shutil.which("ffprobe") is not None
