"""US-0.7 AC4: schema mới xoá một trường → CI fail."""

import copy
import importlib.util
import json
from pathlib import Path

import pytest

from ecom_events.registry import SCHEMAS_DIR, compose

pytest.importorskip("avro")

ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location("check_schemas", ROOT / "tools/check_schemas.py")
check_schemas = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(check_schemas)

TOPIC = "track.page.viewed.v1"


def _full(payload_fields, envelope=None):
    env = envelope or json.loads((SCHEMAS_DIR / "envelope.avsc").read_text())
    payload = {"type": "record", "name": "PageViewedPayload", "fields": payload_fields}
    return compose(env, payload, TOPIC)


BASE = [{"name": "page", "type": "string"}, {"name": "referrer", "type": ["null", "string"], "default": None}]


def test_us_0_7_ac4_removing_field_fails():
    errors = check_schemas.check_pair(_full(BASE), _full(BASE[:1]))
    assert errors == ["xoá trường 'payload.referrer'"]


def test_removing_envelope_field_fails():
    env = json.loads((SCHEMAS_DIR / "envelope.avsc").read_text())
    env_new = copy.deepcopy(env)
    env_new["fields"] = [f for f in env_new["fields"] if f["name"] != "session_id"]
    assert check_schemas.check_pair(_full(BASE, env), _full(BASE, env_new)) == ["xoá trường 'session_id'"]


def test_adding_field_with_default_passes():
    new = BASE + [{"name": "title", "type": ["null", "string"], "default": None}]
    assert check_schemas.check_pair(_full(BASE), _full(new)) == []


def test_adding_required_field_fails_backward():
    new = BASE + [{"name": "title", "type": "string"}]
    [err] = check_schemas.check_pair(_full(BASE), _full(new))
    assert err.startswith("không BACKWARD")


def test_changing_type_fails():
    new = [{"name": "page", "type": "int"}, BASE[1]]
    assert check_schemas.check_pair(_full(BASE), _full(new))


def test_current_schemas_pass_against_head():
    """Trên chính HEAD không có gì đổi → 0 lỗi."""
    import subprocess
    import sys

    r = subprocess.run([sys.executable, str(ROOT / "tools/check_schemas.py"), "--base", "HEAD"],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
