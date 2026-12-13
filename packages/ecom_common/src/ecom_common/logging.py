"""Log JSON có cấu trúc — gộp `_setup_logging()` trùng ở recsys_api và agent_api."""

import logging

from pythonjsonlogger import jsonlogger

from ecom_common.config import get_settings

LOG_FORMAT = "%(asctime)s %(name)s %(levelname)s %(message)s"


def setup_json_logging(level: str | None = None) -> None:
    """Thay toàn bộ handler của root logger bằng 1 handler JSON ra stderr.

    `level` mặc định lấy từ `LOG_LEVEL` (INFO).
    """
    handler = logging.StreamHandler()
    handler.setFormatter(jsonlogger.JsonFormatter(LOG_FORMAT))
    logging.root.handlers = [handler]
    logging.root.setLevel((level or get_settings().log_level).upper())
