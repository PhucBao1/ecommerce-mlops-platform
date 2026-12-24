"""Tiến trình nền của recommendation: consumer catalog, tồn kho, hành vi; xóa hành vi cũ."""

from ecom_events.consumer import HANDLERS
from ecom_events.runner import run_worker

from recommendation.consumers import JOBS
from recommendation.db import db


def main() -> None:
    run_worker("recommendation", session_factory=db.factory, relay=False, handlers=HANDLERS, jobs=JOBS)


if __name__ == "__main__":
    main()
