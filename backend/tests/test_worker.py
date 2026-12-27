import random
import uuid
from pathlib import Path
from typing import Any

import pytest
from api_helpers import auth
from app.db.models import CallAnalysis, CallStatus, ProcessingJob, User
from app.services.demo import synthetic_context
from app.workers import tasks
from conftest import FakeStorage
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session
from test_calls import upload


@pytest.fixture
def uploaded(
    client: TestClient, alice: User, storage: FakeStorage, monkeypatch: pytest.MonkeyPatch
) -> uuid.UUID:
    monkeypatch.setattr(tasks, "get_storage", lambda: storage)
    return uuid.UUID(upload(client, alice).json()["call_id"])


def fake_pipeline(audio: Path, work: Path, name: str, from_stage: str | None, progress: Any) -> Any:
    assert audio.read_bytes()[:4] == b"RIFF"  # downloaded from storage
    for i, stage in enumerate(["normalize", "asr", "scoring"]):
        progress(stage, i / 3)
    progress("done", 1.0)
    return synthetic_context(random.Random(3), name, 0.7)


def test_process_saves_transcript_and_analysis(
    client: TestClient,
    db: Session,
    alice: User,
    uploaded: uuid.UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(tasks, "run_pipeline", fake_pipeline)
    tasks.process(uploaded)
    status = client.get(f"/api/v1/calls/{uploaded}/status", headers=auth(alice)).json()
    assert status == {"status": "completed", "stage": "done", "progress": 1.0, "error": None}
    jobs = db.scalars(select(ProcessingJob).where(ProcessingJob.call_id == uploaded)).all()
    assert [j.stage for j in jobs] == ["normalize", "asr", "scoring"]
    assert all(j.status == "completed" for j in jobs)
    summary = client.get(f"/api/v1/calls/{uploaded}", headers=auth(alice)).json()
    assert summary["lead_score"] is not None and summary["status"] == "completed"

    # Re-running replaces the analysis instead of adding a second current one.
    tasks.process(uploaded, "llm")
    rows = db.scalars(select(CallAnalysis).where(CallAnalysis.call_id == uploaded)).all()
    assert len(rows) == 2 and sum(r.is_current for r in rows) == 1


def test_failure_is_recorded_without_leaking_details(
    client: TestClient, alice: User, uploaded: uuid.UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    def boom(audio: Path, work: Path, name: str, from_stage: str | None, progress: Any) -> Any:
        progress("asr", 0.1)
        raise RuntimeError(r"C:\secret\path\model.bin missing")

    monkeypatch.setattr(tasks, "run_pipeline", boom)
    with pytest.raises(RuntimeError):
        tasks.process(uploaded)
    status = client.get(f"/api/v1/calls/{uploaded}/status", headers=auth(alice)).json()
    assert status["status"] == CallStatus.failed.value
    assert "asr" in status["error"] and "secret" not in status["error"]
