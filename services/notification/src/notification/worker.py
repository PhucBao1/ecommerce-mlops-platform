"""Tiến trình nền của notification: consumer event đơn hàng và agent, gửi email."""

from ecom_events.consumer import HANDLERS
from ecom_events.runner import run_worker

from notification import consumers, mailer  # noqa: F401  (đăng ký handler)
from notification.db import db


def main() -> None:
    run_worker("notification", session_factory=db.factory, relay=False, handlers=HANDLERS,
               jobs={"send-emails": (2, mailer.send_due)})


if __name__ == "__main__":
    main()
