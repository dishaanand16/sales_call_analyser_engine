import pytest
from app.services import health
from fastapi.testclient import TestClient


def _ok() -> None: ...


def _fail() -> None:
    raise ConnectionError("secret-host refused")


def test_health_returns_200(client: TestClient) -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_when_all_dependencies_respond(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health, "CHECKS", {"postgres": _ok, "redis": _ok})
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json() == {"postgres": "ok", "redis": "ok"}


def test_ready_returns_503_without_leaking_details(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(health, "CHECKS", {"postgres": _fail, "redis": _ok})
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json() == {"postgres": "unavailable", "redis": "ok"}
    assert "secret-host" not in response.text
