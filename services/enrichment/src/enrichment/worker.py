"""Tiến trình nền của enrichment: consumer sản phẩm, trích cho người bán, job chạy lô."""

from ecom_events.consumer import HANDLERS
from ecom_events.runner import run_worker

from enrichment import consumers, pipeline  # noqa: F401  (đăng ký handler)
from enrichment.db import db


def main() -> None:
    run_worker("enrichment", session_factory=db.factory, relay=False, handlers=HANDLERS,
               jobs={"seller-queue": (1, pipeline.drain_queue), "batch-jobs": (5, pipeline.run_jobs)})


if __name__ == "__main__":
    main()
