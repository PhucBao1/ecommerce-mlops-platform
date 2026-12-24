"""Tiến trình nền của catalog: relay outbox."""

from ecom_events.runner import run_worker

from catalog.db import db
from catalog.settings import get_settings


def main() -> None:
    run_worker("catalog", session_factory=db.factory, auto_register=get_settings().schema_auto_register)


if __name__ == "__main__":
    main()
