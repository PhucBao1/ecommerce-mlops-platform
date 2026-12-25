"""Tạo bút toán cho thanh toán có từ trước lát 3 (design doc ledger-and-payout 4.7). Chạy lại không ghi đôi.

    python -m payment_sim.backfill_ledger
"""

from ecom_common.logging import setup_json_logging
from sqlalchemy import select

from payment_sim import ledger
from payment_sim.db import db
from payment_sim.models import LedgerTransaction, Payment, Refund


def backfill(batch: int = 500) -> int:
    done = 0
    charged = select(LedgerTransaction.id).where(LedgerTransaction.kind == "charge", LedgerTransaction.reference == Payment.id)
    while True:
        with db.factory() as session, session.begin():
            rows = session.scalars(select(Payment).where(Payment.status.in_(("SUCCEEDED", "REFUNDED")), ~charged.exists())
                                   .order_by(Payment.id).limit(batch).with_for_update(of=Payment)).all()
            for payment in rows:
                ledger.record_charge(session, payment)
                if payment.status == "REFUNDED":
                    refund_id = f"rfd_{payment.id.removeprefix('pay_')}"
                    session.add(Refund(id=refund_id, payment_id=payment.id, amount_cents=payment.amount_cents))
                    session.flush()
                    ledger.record_refund(session, payment, refund_id, payment.amount_cents)
        done += len(rows)
        if len(rows) < batch:
            return done


if __name__ == "__main__":
    setup_json_logging()
    print(f"backfill_ledger: {backfill()} thanh toán")
