"""Service experiment (design doc tracking-and-experiment 4.3–4.4): xem thí nghiệm, gán nhóm, kết quả.

Không có DB: khai báo nằm trong `configs/experiments`, kết quả do job `experiment_results` ghi ra file.
Service nóng (search, recommendation) tính nhóm tại chỗ bằng `ecom_common.experiments`, không gọi vào đây.
"""

import json
from functools import lru_cache
from pathlib import Path
from typing import Annotated, Any, Literal

import yaml
from ecom_common.experiments import Unit, assignments, load_experiments
from ecom_common.problems import not_found
from ecom_common.service import create_app
from fastapi import APIRouter, Query
from pydantic import BaseModel
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    experiments_dir: str = "configs/experiments"
    results_dir: str = "/app/results"


class Assignment(BaseModel):
    experiment_id: str
    variant: str


class AssignmentList(BaseModel):
    items: list[Assignment]


class ExperimentOut(BaseModel):
    id: str
    hypothesis: str
    status: Literal["running", "stopped"]
    unit: Unit
    allocation: dict[str, int]
    traffic_pct: float
    surfaces: list[str]
    metrics: dict[str, Any]
    min_duration_days: int


class ExperimentList(BaseModel):
    items: list[ExperimentOut]


class Effect(BaseModel):
    metric: str
    role: Literal["primary", "secondary", "guardrail"]
    variant: str
    control: float
    value: float
    relative_change: float | None
    ci_low: float | None
    ci_high: float | None
    p_value: float | None
    verdict: Literal["better", "worse", "inconclusive", "guardrail_ok", "guardrail_breached"]


class ExperimentResult(BaseModel):
    """`usable` và `warnings` đứng trước mọi con số (US-1.13 AC1)."""

    experiment_id: str
    usable: bool
    warnings: list[str]
    srm_p_value: float
    units: dict[str, int]
    unit: str
    days: int
    simulated: bool
    generated_at: str
    metrics: list[Effect]


@lru_cache(maxsize=1)
def experiments() -> list[ExperimentOut]:
    directory = Path(Settings().experiments_dir)
    running = {e.id: e for e in load_experiments(directory, include_stopped=True)}
    raw = [yaml.safe_load(p.read_text()) for p in sorted(directory.glob("*.yaml")) if not p.name.startswith("_")]
    return [ExperimentOut(metrics=r.get("metrics", {}), hypothesis=r["hypothesis"],
                          min_duration_days=r["min_duration_days"], **running[r["id"]].model_dump(
                              include={"id", "status", "unit", "allocation", "traffic_pct", "surfaces"})) for r in raw]


@lru_cache(maxsize=1)
def running():
    return load_experiments(Settings().experiments_dir)


router = APIRouter(prefix="/v1", tags=["experiments"])


@router.get("/assignments", response_model=AssignmentList)
def get_assignments(unit_id: Annotated[str, Query(min_length=1, max_length=64)], unit: Unit = "anonymous_id",
                    surface: Annotated[str | None, Query(max_length=64)] = None):
    """Nhóm của một đơn vị ở mọi thí nghiệm đang chạy. Xem nhóm **không** phải exposure."""
    return AssignmentList(items=[Assignment(experiment_id=e, variant=v)
                                 for e, v in assignments(running(), {unit: unit_id}, surface)])


@router.get("/experiments", response_model=ExperimentList)
def list_experiments():
    return ExperimentList(items=experiments())


@router.get("/experiments/{experiment_id}/results", response_model=ExperimentResult)
def get_results(experiment_id: str):
    if experiment_id not in {e.id for e in experiments()}:
        raise not_found("thí nghiệm")
    path = Path(Settings().results_dir) / f"{experiment_id}.json"
    if not path.exists():
        raise not_found("kết quả (job experiment_results chưa chạy)")
    return ExperimentResult(**json.loads(path.read_text()))


app = create_app("experiment", ready={"experiments": experiments})
app.include_router(router)
