from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import register_exception_handlers


def test_unhandled_errors_do_not_leak_details():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/boom")
    def boom():
        raise RuntimeError("secret-token-123")

    client = TestClient(app, raise_server_exceptions=False)
    response = client.get("/boom")
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "secret-token-123" not in response.text
    assert "Traceback" not in response.text


def test_validation_errors_do_not_echo_submitted_values():
    app = FastAPI()
    register_exception_handlers(app)

    @app.get("/items")
    def items(limit: int):
        return {"limit": limit}

    client = TestClient(app)
    response = client.get("/items", params={"limit": "not-a-number-xyz"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "not-a-number-xyz" not in response.text
