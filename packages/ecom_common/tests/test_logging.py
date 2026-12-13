import io
import json
import logging

import pytest

from ecom_common.logging import setup_json_logging


@pytest.fixture(autouse=True)
def _restore_root_logger():
    handlers, level = logging.root.handlers[:], logging.root.level
    yield
    logging.root.handlers, logging.root.level = handlers, level


def _capture() -> io.StringIO:
    buf = io.StringIO()
    logging.root.handlers[0].setStream(buf)
    return buf


def test_emits_json_with_extra_fields():
    setup_json_logging("INFO")
    buf = _capture()
    logging.getLogger("svc").info("request_completed", extra={"trace_id": "t-1"})
    record = json.loads(buf.getvalue())
    assert record["message"] == "request_completed"
    assert record["name"] == "svc"
    assert record["levelname"] == "INFO"
    assert record["trace_id"] == "t-1"
    assert "asctime" in record


def test_replaces_existing_handlers():
    logging.root.handlers = [logging.NullHandler(), logging.NullHandler()]
    setup_json_logging("INFO")
    assert len(logging.root.handlers) == 1


def test_level_from_env(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "warning")
    setup_json_logging()
    assert logging.root.level == logging.WARNING
