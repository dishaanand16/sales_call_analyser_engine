from datetime import UTC, datetime, timedelta

import jwt
from api_helpers import PASSWORD, auth, make_user
from app.core.config import get_settings
from app.db.models import User, UserRole
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session


def login(client: TestClient, email: str, password: str = PASSWORD):  # type: ignore[no-untyped-def]
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_login_success_returns_tokens_without_password(client: TestClient, alice: User) -> None:
    r = login(client, "ALICE@example.com")  # email is case-insensitive
    assert r.status_code == 200
    body = r.json()
    assert body["expires_in"] == 900 and body["user"]["role"] == "salesperson"
    assert not {"password", "password_hash"} & set(body["user"])
    assert "argon2" not in r.text
    me = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json()["email"] == "alice@example.com"


def test_wrong_password_and_unknown_email_look_the_same(client: TestClient, alice: User) -> None:
    a, b = login(client, "alice@example.com", "nope"), login(client, "who@example.com")
    assert a.status_code == b.status_code == 401
    assert (
        a.json()
        == b.json()
        == {"error": {"code": "INVALID_CREDENTIALS", "message": "Email or password is incorrect"}}
    )


def test_deactivated_user_cannot_log_in_or_use_old_token(client: TestClient, db: Session) -> None:
    user = make_user(db, "gone@example.com", UserRole.salesperson, active=False)
    assert login(client, "gone@example.com").status_code == 401
    assert client.get("/api/v1/auth/me", headers=auth(user)).status_code == 401


def test_expired_and_refresh_tokens_are_rejected_as_access(client: TestClient, alice: User) -> None:
    s = get_settings()
    expired = jwt.encode(
        {
            "sub": str(alice.id),
            "typ": "access",
            "role": "salesperson",
            "exp": datetime.now(UTC) - timedelta(seconds=1),
        },
        s.jwt_secret.get_secret_value(),
        algorithm="HS256",
    )
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {expired}"})
    assert r.status_code == 401
    refresh = login(client, "alice@example.com").json()["refresh_token"]
    r = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {refresh}"})
    assert r.status_code == 401


def test_refresh_issues_new_access_token(client: TestClient, alice: User) -> None:
    refresh = login(client, "alice@example.com").json()["refresh_token"]
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": refresh})
    assert r.status_code == 200 and r.json()["access_token"]
    bad = client.post("/api/v1/auth/refresh", json={"refresh_token": "garbage"})
    assert bad.status_code == 401


def test_login_is_rate_limited(client: TestClient, alice: User) -> None:
    codes = [login(client, "alice@example.com", "wrong").status_code for _ in range(6)]
    assert codes[:5] == [401] * 5 and codes[5] == 429


def test_change_password_clears_flag(client: TestClient, db: Session, alice: User) -> None:
    alice.must_change_password = True
    db.commit()
    r = client.post(
        "/api/v1/auth/change-password",
        headers=auth(alice),
        json={"current_password": PASSWORD, "new_password": "a-new-long-password"},
    )
    assert r.status_code == 204
    assert (
        login(client, "alice@example.com", "a-new-long-password").json()["user"][
            "must_change_password"
        ]
        is False
    )


def test_no_token_is_401(client: TestClient) -> None:
    assert client.get("/api/v1/calls").status_code == 401
