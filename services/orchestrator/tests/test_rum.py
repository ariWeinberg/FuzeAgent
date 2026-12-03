import json
from unittest.mock import Mock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from rum import router
from telemetry_support import instrument_asgi


def _client():
    app = FastAPI()
    app.include_router(router)
    return TestClient(app)


def test_rum_accepts_and_redacts_events(monkeypatch):
    logger = Mock()
    monkeypatch.setattr("rum.get_request_logger", lambda **_: logger)
    response = _client().post(
        "/api/v1/rum",
        json={
            "v": 1,
            "service": "fuzeagent-ui",
            "release": "test",
            "session_id": "session-1",
            "events": [
                {
                    "type": "error",
                    "ts": 1,
                    "name": "error",
                    "message": "contact alice@example.com",
                    "attrs": {"authorization": "Bearer secret-value"},
                }
            ],
        },
    )
    assert response.status_code == 204
    fields, message = logger.info.call_args.args
    assert message == "browser rum event"
    assert "alice@example.com" not in json.dumps(fields)
    assert "secret-value" not in json.dumps(fields)


def test_rum_rejects_invalid_payload():
    assert _client().post("/api/v1/rum", json={"v": 2, "events": []}).status_code == 400


def test_rum_caps_event_batch(monkeypatch):
    logger = Mock()
    monkeypatch.setattr("rum.get_request_logger", lambda **_: logger)
    events = [{"type": "navigation", "ts": i, "name": "navigation"} for i in range(50)]
    response = _client().post("/api/v1/rum", json={"v": 1, "events": events})
    assert response.status_code == 204
    assert logger.info.call_count == 50


def test_instrumented_app_preserves_fastapi_state():
    app = FastAPI()
    app.state.test_value = "available"
    instrumented = instrument_asgi(app)
    assert instrumented.state.test_value == "available"
