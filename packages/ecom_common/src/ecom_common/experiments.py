"""Gán nhóm thí nghiệm — tính cục bộ từ `configs/experiments/*.yaml`, không gọi mạng.

Design doc: docs/design/tracking-and-experiment.md mục 4.2–4.3 (US-0.9 AC2).
Mỗi thí nghiệm một `salt` riêng → phân nhóm của các thí nghiệm độc lập nhau
(thay cách `md5(customer_id) % 100` dùng chung của recsys cũ).
"""

import hashlib
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

BUCKETS = 10_000

Unit = Literal["user_id", "session_id"]


class Experiment(BaseModel):
    # YAML còn các trường cho phân tích (hypothesis, metrics, …) — ở đây chỉ cần phần gán nhóm
    model_config = ConfigDict(frozen=True, extra="ignore")

    id: str
    salt: str = Field(min_length=8)
    unit: Unit = "user_id"
    allocation: dict[str, int]
    traffic_pct: float = Field(default=100, gt=0, le=100)
    surfaces: list[str] = []

    @field_validator("allocation")
    @classmethod
    def _sums_to_100(cls, v: dict[str, int]) -> dict[str, int]:
        if len(v) < 2 or any(p <= 0 for p in v.values()) or sum(v.values()) != 100:
            raise ValueError("allocation cần ≥ 2 biến thể, mỗi biến thể > 0, tổng 100")
        return v


def bucket(salt: str, unit_id: str) -> int:
    """`int(sha256(salt + ":" + unit_id)[:8], 16) % 10000` (design doc 4.3)."""
    return int(hashlib.sha256(f"{salt}:{unit_id}".encode()).hexdigest()[:8], 16) % BUCKETS


def assign(experiment: Experiment, unit_id: str) -> str | None:
    """Biến thể của `unit_id`, hoặc None nếu nằm ngoài `traffic_pct`.

    Bucket vào thí nghiệm và bucket chọn biến thể băm riêng (salt `:variant`) → giảm
    `traffic_pct` không đổi tỉ lệ giữa các biến thể.
    """
    if bucket(experiment.salt, unit_id) >= experiment.traffic_pct * BUCKETS / 100:
        return None
    b = bucket(f"{experiment.salt}:variant", unit_id)
    upper = 0
    for variant, pct in experiment.allocation.items():
        upper += pct * BUCKETS // 100
        if b < upper:
            return variant
    raise AssertionError("allocation tổng 100 phải phủ đủ bucket")


def assignments(
    experiments: list[Experiment], units: dict[str, str | None], surface: str | None = None
) -> list[tuple[str, str]]:
    """(experiment_id, variant) cho mọi thí nghiệm có đơn vị trong `units` (và đúng `surface`)."""
    out = []
    for exp in experiments:
        unit_id = units.get(exp.unit)
        if not unit_id or (surface and exp.surfaces and surface not in exp.surfaces):
            continue
        variant = assign(exp, unit_id)
        if variant is not None:
            out.append((exp.id, variant))
    return out


def load_experiments(directory: str | Path) -> list[Experiment]:
    """Đọc `*.yaml` (bỏ file bắt đầu bằng `_`, ví dụ mẫu). Trùng id/salt → ValueError."""
    import yaml

    exps = [
        Experiment.model_validate(yaml.safe_load(p.read_text()))
        for p in sorted(Path(directory).glob("*.yaml"))
        if not p.name.startswith("_")
    ]
    for field in ("id", "salt"):
        values = [getattr(e, field) for e in exps]
        if len(values) != len(set(values)):
            raise ValueError(f"Trùng {field} giữa các thí nghiệm")
    return exps
