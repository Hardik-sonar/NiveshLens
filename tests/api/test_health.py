import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.exc import OperationalError
from sqlalchemy.pool import StaticPool

from app.db.session import get_engine
from app.main import app


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health_returns_ok_payload(client):
    response = client.get("/health")
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "ok"
    assert body["service"] == "NiveshLens API"
    assert body["environment"] == "test"
    assert "version" in body and "timestamp" in body


def test_health_generates_request_id(client):
    response = client.get("/health")
    assert len(response.headers["X-Request-ID"]) == 32


def test_health_echoes_valid_request_id(client):
    response = client.get("/health", headers={"X-Request-ID": "abc-123"})
    assert response.headers["X-Request-ID"] == "abc-123"


def test_health_replaces_unsafe_request_id(client):
    response = client.get("/health", headers={"X-Request-ID": "bad id\twith spaces!"})
    assert response.headers["X-Request-ID"] != "bad id\twith spaces!"
    assert len(response.headers["X-Request-ID"]) == 32


def test_unknown_route_uses_error_contract(client):
    response = client.get("/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_readiness_ok_when_database_reachable(client):
    engine = create_engine("sqlite://", poolclass=StaticPool)
    app.dependency_overrides[get_engine] = lambda: engine
    response = client.get("/health/ready")
    assert response.status_code == 200
    assert response.json()["database"] == "ok"


def test_readiness_503_without_leaking_details(client):
    class BrokenEngine:
        def connect(self):
            raise OperationalError("SELECT 1", {}, Exception("password=hunter2 host=db"))

    app.dependency_overrides[get_engine] = lambda: BrokenEngine()
    response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "service_unavailable"
    assert "hunter2" not in response.text
