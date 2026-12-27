from typing import Any

from api_helpers import analysed_call, auth
from app.db.models import User
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def test_personal_dashboard_only_counts_own_calls(
    client: TestClient, db: Session, alice: User, bob: User
) -> None:
    for i in range(3):
        analysed_call(db, alice, seed=i, days_ago=i + 1)
    analysed_call(db, bob)
    d = client.get("/api/v1/dashboard/me", headers=auth(alice)).json()
    assert d["totals"]["calls_analysed"] == d["totals"]["calls_uploaded"] == 3
    assert sum(d["lead_distribution"].values()) == 3
    assert len(d["recent_calls"]) == 3 and d["sample_size_note"] == "Based on 3 analysed calls"
    assert isinstance(d["recommendations"], list)
    bobs = client.get("/api/v1/dashboard/me", headers=auth(bob)).json()
    assert bobs["totals"]["calls_analysed"] == 1


def test_admin_dashboard_ranks_only_with_enough_calls(
    client: TestClient, db: Session, admin: User, alice: User, bob: User, monkeypatch: Any
) -> None:
    from app.core.config import get_settings

    for i in range(2):
        analysed_call(db, alice, skill=0.9, seed=i)
    analysed_call(db, bob, skill=0.2)
    d = client.get("/api/v1/dashboard/admin", headers=auth(admin)).json()
    assert d["org_totals"] == {
        "salespeople": 2,
        "calls_analysed": 3,
        "avg_overall_score": d["org_totals"]["avg_overall_score"],
    }
    assert d["leaderboard"] == [] and len(d["insufficient_data"]) == 2  # fewer than 20 calls

    monkeypatch.setattr(get_settings(), "min_calls_for_ranking", 2)
    d = client.get("/api/v1/dashboard/admin", headers=auth(admin)).json()
    assert [p["name"] for p in d["leaderboard"]] == ["Alice Rao"]
    team = client.get("/api/v1/dashboard/admin?team=SMB", headers=auth(admin)).json()
    assert team["org_totals"]["calls_analysed"] == 1


def test_compare_and_history(
    client: TestClient, db: Session, admin: User, alice: User, bob: User
) -> None:
    analysed_call(db, alice)
    analysed_call(db, bob)
    cmp = client.get(
        f"/api/v1/dashboard/admin/compare?ids={alice.id},{bob.id}", headers=auth(admin)
    )
    assert cmp.status_code == 200 and len(cmp.json()["people"]) == 2
    one = client.get(f"/api/v1/dashboard/admin/compare?ids={alice.id}", headers=auth(admin))
    assert one.status_code == 422
    own = client.get("/api/v1/reports/history", headers=auth(alice)).json()
    assert sum(p["calls"] for p in own["series"]) == 1
    other = client.get(f"/api/v1/reports/history?salesperson_id={bob.id}", headers=auth(alice))
    assert other.status_code == 404


def test_dispute_and_resolve(
    client: TestClient, db: Session, admin: User, alice: User, bob: User
) -> None:
    call = analysed_call(db, alice)
    url = f"/api/v1/calls/{call.id}/reviews"
    body = {"field": "lead_tier", "human_value": "hot", "comment": "They booked a demo"}
    assert client.post(url, headers=auth(bob), json=body).status_code == 404
    r = client.post(url, headers=auth(alice), json=body)
    assert r.status_code == 201 and r.json()["status"] == "open"
    assert r.json()["ai_value"] in {"hot", "warm", "cold"}
    report = client.get(f"/api/v1/calls/{call.id}/analysis", headers=auth(alice)).json()
    assert report["human_review"]["status"] == "disputed"

    queue = client.get("/api/v1/reviews", headers=auth(admin)).json()
    assert queue["total"] == 1
    rid = queue["items"][0]["id"]
    done = client.patch(
        f"/api/v1/reviews/{rid}",
        headers=auth(admin),
        json={"status": "accepted", "comment": "Agreed"},
    )
    assert done.status_code == 200 and done.json()["status"] == "accepted"
    assert (
        client.patch(
            f"/api/v1/reviews/{rid}", headers=auth(admin), json={"status": "rejected"}
        ).status_code
        == 409
    )
    report = client.get(f"/api/v1/calls/{call.id}/analysis", headers=auth(alice)).json()
    assert report["human_review"]["status"] == "reviewed"
