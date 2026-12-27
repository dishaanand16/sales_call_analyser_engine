import pytest
from app.services import health
from fastapi.testclient import TestClient


def _ok() -> None: ...


def _fail() -> None:
    raise ConnectionError("secret-host refused")


def test_health_returns_200(client: TestClient) -> None:
    assert client.get("/health").json() == {"status": "ok"}


def test_ready_returns_503_without_leaking_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health, "CHECKS", {"postgres": _fail, "redis": _ok})
    r = client.get("/health/ready")
    assert r.status_code == 503
    assert r.json() == {"postgres": "unavailable", "redis": "ok"}
    assert "secret-host" not in r.text
