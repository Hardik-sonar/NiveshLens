import json
import logging

from app.core.logging import JsonFormatter, request_id_ctx


def _record(message="hello", **extra):
    record = logging.LogRecord("t", logging.INFO, __file__, 1, message, (), None)
    for key, value in extra.items():
        setattr(record, key, value)
    return record


def test_formatter_emits_json_with_request_id_and_extras():
    token = request_id_ctx.set("req-1")
    try:
        output = JsonFormatter().format(_record(path="/health"))
    finally:
        request_id_ctx.reset(token)
    payload = json.loads(output)
    assert payload["message"] == "hello"
    assert payload["level"] == "INFO"
    assert payload["request_id"] == "req-1"
    assert payload["path"] == "/health"


def test_formatter_request_id_is_null_outside_request():
    payload = json.loads(JsonFormatter().format(_record()))
    assert payload["request_id"] is None
