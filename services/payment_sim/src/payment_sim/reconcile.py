"""Đối soát sổ cái với sổ riêng của cổng (design doc ledger-and-payout 4.6). Chỉ báo động, không tự sửa."""

import logging
from datetime import datetime, timedelta, timezone

from prometheus_client import Gauge
from sqlalchemy import case, func, or_, select

from payment_sim import ledger
from payment_sim.db import db
from payment_sim.models import GatewayRecord, LedgerAccount, LedgerEntry, LedgerTransaction, OrderSettlement, Payment, Payout

logger = logging.getLogger(__name__)
MISMATCH = Gauge("ledger_mismatch", "Chênh lệch khi đối soát sổ cái", ["check"])
BALANCE = Gauge("ledger_balance_cents", "Số dư (nợ trừ có) theo loại tài khoản", ["kind"])
LAST_RUN = Gauge("ledger_reconcile_timestamp_seconds", "Lần đối soát gần nhất chạy xong")
KINDS = ("gateway", "held", "seller", "fee")
# IPN có thể mất; job hết hạn đơn hỏi lại cổng trong 15 phút, sau đó mới coi là lệch
SETTLE_TIME = timedelta(minutes=30)
PAID = ("SUCCEEDED", "REFUNDED")


def unbalanced_transactions(session) -> list[int]:
    return list(session.scalars(select(LedgerEntry.transaction_id).group_by(LedgerEntry.transaction_id)
                                .having(func.sum(LedgerEntry.amount_cents) != 0).limit(100)))


def payment_mismatches(session) -> list[str]:
    """Mã đơn mà số tiền ròng ở cổng khác với bảng payments. Chỉ báo mã đơn, không có thông tin khách."""
    at_gateway = case((GatewayRecord.status.in_(PAID), GatewayRecord.amount_cents - GatewayRecord.refunded_cents), else_=0)
    in_payments = case((Payment.status.in_(PAID), Payment.amount_cents - Payment.refunded_cents), else_=0)
    settled = datetime.now(timezone.utc) - SETTLE_TIME
    return list(session.scalars(
        select(Payment.order_id).join(GatewayRecord, GatewayRecord.provider_ref == Payment.provider_ref, isouter=True)
        .where(func.coalesce(at_gateway, 0) != in_payments,
               or_(Payment.status != "CREATED", GatewayRecord.updated_at < settled)).limit(100)))


def ledger_mismatches(session) -> list[str]:
    """Mã đơn mà khoản thu trong sổ cái khác với bảng payments (thiếu bút toán hoặc ghi sai số)."""
    charged = (select(LedgerTransaction.reference, func.sum(LedgerEntry.amount_cents).label("cents"))
               .join(LedgerEntry, LedgerEntry.transaction_id == LedgerTransaction.id).join(LedgerAccount)
               .where(LedgerTransaction.kind == "charge", LedgerAccount.kind == "gateway")
               .group_by(LedgerTransaction.reference).subquery())
    expected = case((Payment.status.in_(PAID), Payment.amount_cents), else_=0)
    return list(session.scalars(select(Payment.order_id).join(charged, charged.c.reference == Payment.id, isouter=True)
                                .where(func.coalesce(charged.c.cents, 0) != expected).limit(100)))


def settlement_mismatches(session) -> list[str]:
    """Mã đơn mà tổng tiền hàng theo event đơn khác số tiền đã thu."""
    return list(session.scalars(
        select(Payment.order_id).join(OrderSettlement, OrderSettlement.order_id == Payment.order_id)
        .where(Payment.status.in_(PAID)).group_by(Payment.id)
        .having(func.sum(OrderSettlement.gross_cents) != Payment.amount_cents).limit(100)))


def payout_mismatches(session) -> list[str]:
    """Khoản rút mà cổng ghi số khác, hoặc không ghi."""
    return list(session.scalars(
        select(Payout.id).join(GatewayRecord, GatewayRecord.provider_ref == Payout.id, isouter=True)
        .where(func.coalesce(GatewayRecord.amount_cents, 0) != case((Payout.status == "SUCCEEDED", Payout.amount_cents), else_=0))
        .limit(100)))


def reconcile() -> dict[str, list]:
    with db.factory() as session:
        # Một ảnh chụp: đơn đổi trạng thái giữa hai câu truy vấn không bị báo lệch oan
        session.connection(execution_options={"isolation_level": "REPEATABLE READ"})
        balances = {kind: ledger.balance(session, kind) for kind in KINDS}
        in_payments = int(session.scalar(select(func.coalesce(func.sum(Payment.amount_cents - Payment.refunded_cents), 0))
                                         .where(Payment.status.in_(PAID))))
        paid_out = int(session.scalar(select(func.coalesce(func.sum(Payout.amount_cents), 0)).where(Payout.status == "SUCCEEDED")))
        left = in_payments - paid_out
        found = {
            "unbalanced": unbalanced_transactions(session),
            "gateway_vs_payments": payment_mismatches(session),
            "charge_vs_payments": ledger_mismatches(session),
            "order_vs_payments": settlement_mismatches(session),
            "gateway_vs_payouts": payout_mismatches(session),
            "gateway_balance": [] if balances["gateway"] == left else [balances["gateway"] - left],
        }
    for kind, value in balances.items():
        BALANCE.labels(kind).set(value)
    for check, rows in found.items():
        MISMATCH.labels(check).set(len(rows))
        if rows:
            logger.error("ledger_mismatch", extra={"check": check, "found": rows})
    LAST_RUN.set_to_current_time()
    return found
