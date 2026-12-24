"""Tiến trình nền của payment-sim: relay outbox, dọn khóa idempotency."""

from ecom_common.idempotency import cleanup_keys
from ecom_events.runner import run_worker

from payment_sim.db import db
from payment_sim.settings import get_settings


def _cleanup() -> None:
    with db.factory() as session, session.begin():
        cleanup_keys(session)


def main() -> None:
    run_worker("payment-sim", session_factory=db.factory, auto_register=get_settings().schema_auto_register,
               jobs={"cleanup-idempotency": (3600, _cleanup)})


if __name__ == "__main__":
    main()
