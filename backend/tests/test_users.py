from api_helpers import auth
from app.db.models import User
from fastapi.testclient import TestClient

NEW = {
    "full_name": "Rahul Mehta",
    "email": "rahul@example.com",
    "employee_code": "S-104",
    "team": "Enterprise",
    "region": "West",
    "temporary_password": "Change-me-123",
}


def test_admin_creates_lists_and_edits_salespeople(client: TestClient, admin: User) -> None:
    r = client.post("/api/v1/users/salespeople", headers=auth(admin), json=NEW)
    assert r.status_code == 201
    body = r.json()
    assert body["must_change_password"] is True
    assert not {"password", "password_hash", "temporary_password"} & set(body)
    dup = client.post("/api/v1/users/salespeople", headers=auth(admin), json=NEW)
    assert dup.status_code == 409

    listed = client.get("/api/v1/users/salespeople?team=Enterprise&q=rah", headers=auth(admin))
    assert listed.json()["total"] == 1 and listed.json()["items"][0]["calls_30d"] == 0

    r = client.patch(
        f"/api/v1/users/salespeople/{body['id']}",
        headers=auth(admin),
        json={"region": "North", "is_active": False},
    )
    assert r.json()["region"] == "North" and r.json()["is_active"] is False
    login = client.post(
        "/api/v1/auth/login", json={"email": NEW["email"], "password": NEW["temporary_password"]}
    )
    assert login.status_code == 401


def test_salesperson_cannot_use_admin_routes(client: TestClient, alice: User) -> None:
    for method, path in [
        ("get", "/api/v1/users/salespeople"),
        ("post", "/api/v1/users/salespeople"),
        ("get", "/api/v1/dashboard/admin"),
        ("get", "/api/v1/reviews"),
    ]:
        r = getattr(client, method)(
            path, headers=auth(alice), **({"json": NEW} if method == "post" else {})
        )
        assert r.status_code == 403, path


def test_weak_temporary_password_rejected(client: TestClient, admin: User) -> None:
    r = client.post(
        "/api/v1/users/salespeople", headers=auth(admin), json=NEW | {"temporary_password": "short"}
    )
    assert r.status_code == 422 and r.json()["error"]["code"] == "VALIDATION_ERROR"
