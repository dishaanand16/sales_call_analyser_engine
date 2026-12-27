from typing import Any

from api_helpers import analysed_call, auth, wav_bytes
from app.db.models import AuditLog, Call, CallStatus, User
from conftest import FakeStorage
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

FORM = {"consent_obtained": "true", "consent_method": "verbal", "customer_ref": "LEAD-1"}


def upload(client: TestClient, user: User, data: bytes | None = None, **form: str) -> Any:
    return client.post(
        "/api/v1/calls",
        headers=auth(user),
        data=FORM | form,
        files={"file": ("call.wav", data or wav_bytes(), "audio/wav")},
    )


def test_upload_stores_audio_and_queues_processing(
    client: TestClient, alice: User, storage: FakeStorage, enqueued: list[Any], db: Session
) -> None:
    r = upload(client, alice)
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == "queued" and body["job_id"] == "job-1"
    call = db.get(Call, body["call_id"])
    assert call is not None and call.salesperson_id == alice.id
    assert call.consent_notice_version == "v1" and call.duration_s == 120
    assert list(storage.objects) == [f"calls/{call.id}/audio.wav"]
    assert enqueued == [(call.id, None)]
    status = client.get(f"/api/v1/calls/{call.id}/status", headers=auth(alice)).json()
    assert status["status"] == "queued"


def test_upload_requires_consent(client: TestClient, alice: User, enqueued: list[Any]) -> None:
    r = upload(client, alice, consent_obtained="false")
    assert r.status_code == 422 and r.json()["error"]["code"] == "CONSENT_REQUIRED"
    assert enqueued == []


def test_upload_rejects_non_audio_by_content_not_name(client: TestClient, alice: User) -> None:
    r = upload(client, alice, data=b"%PDF-1.7 not really a call" * 10)
    assert r.status_code == 422 and r.json()["error"]["code"] == "INVALID_AUDIO"


def test_upload_rejects_too_short(
    client: TestClient, alice: User, fake_probe: dict[str, Any]
) -> None:
    fake_probe["duration"] = 12.0
    r = upload(client, alice)
    assert r.status_code == 422 and "seconds" in r.json()["error"]["message"]


def test_upload_rejects_oversize(client: TestClient, alice: User, monkeypatch: Any) -> None:
    from app.core.config import get_settings

    monkeypatch.setattr(get_settings(), "max_upload_mb", 0)
    assert upload(client, alice).status_code == 413


def test_admin_must_choose_salesperson(client: TestClient, admin: User, alice: User) -> None:
    assert upload(client, admin).status_code == 422
    r = upload(client, admin, salesperson_id=str(alice.id))
    assert r.status_code == 202


def test_salesperson_cannot_see_other_peoples_calls(
    client: TestClient, db: Session, alice: User, bob: User
) -> None:
    call = analysed_call(db, alice)
    for path in ["", "/status", "/analysis", "/transcript", "/audio"]:
        r = client.get(f"/api/v1/calls/{call.id}{path}", headers=auth(bob))
        assert r.status_code == 404, path  # 404, not 403: do not reveal that it exists
    assert client.get("/api/v1/calls", headers=auth(bob)).json()["total"] == 0
    assert client.get("/api/v1/calls", headers=auth(alice)).json()["total"] == 1


def test_analysis_report_and_audit_trail(
    client: TestClient, db: Session, alice: User, storage: FakeStorage
) -> None:
    call = analysed_call(db, alice)
    storage.objects[call.audio_uri] = b"RIFF....WAVE"
    report = client.get(f"/api/v1/calls/{call.id}/analysis", headers=auth(alice)).json()
    assert report["call_id"] == str(call.id)
    assert report["salesperson"]["name"] == "Alice Rao"
    assert report["customer_analysis"]["lead"]["tier"] in {"hot", "warm", "cold"}
    assert report["human_review"]["status"] == "not_reviewed"
    transcript = client.get(f"/api/v1/calls/{call.id}/transcript", headers=auth(alice)).json()
    assert transcript and {"agent", "customer"} <= {t["role"] for t in transcript}
    audio = client.get(f"/api/v1/calls/{call.id}/audio", headers=auth(alice))
    assert audio.content == b"RIFF....WAVE" and audio.headers["cache-control"] == "no-store"
    actions = set(db.scalars(select(AuditLog.action).where(AuditLog.target_id == call.id)))
    assert {"report.view", "audio.play"} <= actions


def test_list_filters_sort_and_paginate(
    client: TestClient, db: Session, admin: User, alice: User, bob: User
) -> None:
    calls = [
        analysed_call(db, alice, skill=s, seed=i, days_ago=i)
        for i, s in enumerate([0.9, 0.5, 0.2], start=1)
    ]
    analysed_call(db, bob, days_ago=40)
    h = auth(admin)
    assert client.get("/api/v1/calls", headers=h).json()["total"] == 4
    mine = client.get(f"/api/v1/calls?salesperson_id={alice.id}&size=2", headers=h).json()
    assert mine["total"] == 3 and len(mine["items"]) == 2
    assert mine["items"][0]["id"] == str(calls[0].id)  # newest first
    by_score = client.get("/api/v1/calls?sort=-lead_score", headers=h).json()["items"]
    scores = [c["lead_score"] for c in by_score]
    assert scores == sorted(scores, reverse=True)
    hot = client.get("/api/v1/calls?lead_tier=hot", headers=h).json()["items"]
    assert all(c["lead_tier"] == "hot" for c in hot)
    assert client.get("/api/v1/calls?sort=password", headers=h).status_code == 422


def test_delete_tombstones_and_removes_audio(
    client: TestClient, db: Session, admin: User, alice: User, storage: FakeStorage
) -> None:
    call = analysed_call(db, alice)
    storage.objects[call.audio_uri] = b"x"
    assert client.delete(f"/api/v1/calls/{call.id}", headers=auth(alice)).status_code == 403
    assert client.delete(f"/api/v1/calls/{call.id}", headers=auth(admin)).status_code == 204
    assert storage.objects == {}
    db.expire_all()
    gone = db.get(Call, call.id)
    assert gone is not None and gone.status == CallStatus.deleted and gone.audio_uri is None
    assert client.get(f"/api/v1/calls/{call.id}", headers=auth(admin)).status_code == 404


def test_reprocess_from_stage(
    client: TestClient, db: Session, admin: User, alice: User, enqueued: list[Any]
) -> None:
    call = analysed_call(db, alice)
    r = client.post(
        f"/api/v1/calls/{call.id}/process", headers=auth(admin), json={"from_stage": "llm"}
    )
    assert r.status_code == 202 and enqueued == [(call.id, "llm")]
    again = client.post(f"/api/v1/calls/{call.id}/process", headers=auth(admin), json={})
    assert again.status_code == 409
