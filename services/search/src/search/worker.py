"""Tiến trình nền của search: consumer cập nhật chỉ mục."""

from ecom_events.consumer import HANDLERS
from ecom_events.runner import run_worker

from search import indexer  # noqa: F401  (đăng ký handler)
from search.db import db
from search.embedding import get_embedder


def main() -> None:
    get_embedder()  # model hỏng thì dừng ngay, không đẩy cả hàng đợi sang DLQ
    run_worker("search", session_factory=db.factory, relay=False, handlers=HANDLERS)


if __name__ == "__main__":
    main()
