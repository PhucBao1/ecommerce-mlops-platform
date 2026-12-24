"""Tiến trình nền của review: relay outbox."""

from ecom_events.runner import run_worker

from review.db import db
from review.settings import get_settings


def main() -> None:
    run_worker("review", session_factory=db.factory, auto_register=get_settings().schema_auto_register)


if __name__ == "__main__":
    main()
