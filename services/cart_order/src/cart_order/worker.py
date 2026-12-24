"""Tiến trình nền của cart-order: relay outbox, consumer của saga, job hết hạn/hoàn tiền/đối soát."""

from ecom_events.consumer import HANDLERS
from ecom_events.runner import run_worker

from cart_order.db import db
from cart_order.saga import JOBS
from cart_order.settings import get_settings


def main() -> None:
    run_worker("cart-order", session_factory=db.factory, handlers=HANDLERS, jobs=JOBS,
               auto_register=get_settings().schema_auto_register)


if __name__ == "__main__":
    main()
