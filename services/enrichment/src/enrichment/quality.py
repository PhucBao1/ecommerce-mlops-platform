"""Độ tin cậy = precision đã đo trên tập giữ riêng (`configs/taxonomy/precision.json`), không phải lời tự chấm của LLM.

Số đo gắn với dấu vân tay của prompt, khung và alias: đổi một trong ba mà chưa chấm lại thì không thuộc tính nào
được tự ghi (US-3.3 AC1).
"""

import json
import logging
from functools import lru_cache
from pathlib import Path

from enrichment.extract import fingerprint
from enrichment.settings import get_settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def _measured() -> dict:
    path = Path(get_settings().taxonomy_dir) / "precision.json"
    if not path.exists():
        return {}
    body = json.loads(path.read_text(encoding="utf-8"))
    if body["fingerprint"] != fingerprint():
        logger.warning("enrichment_precision_stale")
        return {}
    return body["branches"]


def confidence(branch: str, attribute: str) -> float | None:
    return _measured().get(branch, {}).get(attribute, {}).get("precision")


def may_auto_write(branch: str, attribute: str) -> bool:
    s, m = get_settings(), _measured().get(branch, {}).get(attribute)
    return bool(m and m["scored"] >= s.auto_write_min_scored and m["precision"] >= s.auto_write_min_precision)
