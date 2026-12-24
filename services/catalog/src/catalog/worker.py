"""Tiến trình nền của catalog: relay outbox và consumer cập nhật điểm sao."""

from ecom_events.consumer import HANDLERS
from ecom_events.runner import run_worker

from catalog import ratings  # noqa: F401  (đăng ký handler)
from catalog.db import db
from catalog.settings import get_settings


def main() -> None:
    run_worker("catalog", session_factory=db.factory, handlers=HANDLERS,
               auto_register=get_settings().schema_auto_register)


if __name__ == "__main__":
    main()
