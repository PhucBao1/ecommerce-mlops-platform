"""
Đường dẫn rule của policy_engine không phụ thuộc độ sâu thư mục.

Bug: mặc định tính `Path(__file__).parents[4]` lúc import → trong image
(`/app/src/agent_api/policy_engine.py`, chỉ 4 thư mục cha) ném IndexError,
agent-api không khởi động được trong Docker từ khi dời thư mục (GĐ2).
"""

import importlib.util
import shutil
import sys
from pathlib import Path

import pytest

yaml = pytest.importorskip("yaml")

SRC = Path(__file__).resolve().parents[1] / "src" / "agent_api" / "policy_engine.py"
REPO_RULES = Path(__file__).resolve().parents[3] / "configs" / "policies" / "input_rules.yaml"


def _load_copy(app_root: Path):
    """Chép module vào bố cục giống image: <app_root>/src/agent_api/policy_engine.py."""
    target = app_root / "src" / "agent_api"
    target.mkdir(parents=True)
    shutil.copy(SRC, target / "policy_engine.py")
    spec = importlib.util.spec_from_file_location("policy_engine_copy", target / "policy_engine.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.pop("policy_engine_copy", None)
    spec.loader.exec_module(module)  # trước đây ném IndexError ở đây
    module._load_rules.cache_clear()
    return module


def test_import_in_shallow_image_layout(tmp_path, monkeypatch):
    monkeypatch.delenv("POLICY_RULES_PATH", raising=False)
    module = _load_copy(tmp_path / "app")
    # Không có configs/ → không áp rule nào, không crash
    assert module.PolicyEngine().check("tìm áo thun").allowed


def test_finds_rules_next_to_app_root(tmp_path, monkeypatch):
    monkeypatch.delenv("POLICY_RULES_PATH", raising=False)
    rules_dir = tmp_path / "app" / "configs" / "policies"
    rules_dir.mkdir(parents=True)
    shutil.copy(REPO_RULES, rules_dir / "input_rules.yaml")
    module = _load_copy(tmp_path / "app")
    assert module.default_policy_path() == str(rules_dir / "input_rules.yaml")
    assert module.PolicyEngine()._rules, "phải nạp được rule từ /app/configs/policies"


def test_env_overrides_search(tmp_path, monkeypatch):
    custom = tmp_path / "rules.yaml"
    custom.write_text("rules: []\n", encoding="utf-8")
    monkeypatch.setenv("POLICY_RULES_PATH", str(custom))
    module = _load_copy(tmp_path / "app")
    assert module.default_policy_path() == str(custom)


def test_repo_layout_finds_repo_rules(monkeypatch):
    monkeypatch.delenv("POLICY_RULES_PATH", raising=False)
    from agent_api import policy_engine

    assert Path(policy_engine.default_policy_path()) == REPO_RULES
