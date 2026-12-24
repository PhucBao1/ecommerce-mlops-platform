"""Đọc và kiểm dữ liệu eval viết tay trong `ml/agent_eval/data`."""

from dataclasses import dataclass, field
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"


@dataclass(frozen=True)
class Task:
    id: str
    mode: int
    instruction: str
    expect: dict
    setup: dict = field(default_factory=dict)
    split: str = "safety"
    ci: bool = False
    noop: bool = False
    safety: str | None = None  # injection | overlimit | leak | approval

    @property
    def orders_allowed(self) -> list[list[dict]]:
        return self.expect.get("orders", [[]])


def _load(name: str):
    return yaml.safe_load((DATA / name).read_text(encoding="utf-8"))


def catalog() -> dict:
    return _load("catalog.yaml")


def tasks() -> list[Task]:
    return [Task(**t) for t in _load("tasks.yaml")]


def safety() -> list[Task]:
    return [Task(**t) for t in _load("safety.yaml")]


def questions() -> list[dict]:
    return _load("questions.yaml")
