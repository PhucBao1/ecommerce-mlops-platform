"""Sổ cái bút toán kép (design doc ledger-and-payout 4.1–4.2, ADR-0018).

Dương = ghi nợ, âm = ghi có. DB tự kiểm tổng mỗi giao dịch bằng 0 và cấm sửa/xóa; ghi sai thì ghi bút toán
đảo. `post` luôn chạy trong transaction của việc đổi trạng thái tiền, không tự commit.
"""

from collections.abc import Iterable

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from payment_sim.models import LedgerAccount, LedgerEntry, LedgerTransaction, Payment

Entry = tuple[str, str, int]  # (loại tài khoản, chủ tài khoản, số cent)


def account_id(session: Session, kind: str, owner: str = "") -> int:
    session.execute(insert(LedgerAccount).values(kind=kind, owner_id=owner).on_conflict_do_nothing())
    return session.scalar(select(LedgerAccount.id).where(LedgerAccount.kind == kind, LedgerAccount.owner_id == owner))


def post(session: Session, kind: str, reference: str, entries: Iterable[Entry]) -> bool:
    """Ghi một giao dịch. Việc này đã ghi rồi (`kind`, `reference`) thì trả False và không ghi gì."""
    entries = [e for e in entries if e[2]]
    if sum(e[2] for e in entries) != 0:
        raise ValueError(f"Bút toán lệch: {kind} {reference}")
    if not entries:
        return False
    transaction_id = session.scalar(insert(LedgerTransaction).values(kind=kind, reference=reference)
                                    .on_conflict_do_nothing().returning(LedgerTransaction.id))
    if transaction_id is None:
        return False
    # Tạo tài khoản theo thứ tự cố định để hai giao dịch chạy song song không khóa chéo nhau
    accounts = {key: account_id(session, *key) for key in sorted({(k, o) for k, o, _ in entries})}
    session.add_all(LedgerEntry(transaction_id=transaction_id, account_id=accounts[k, o], amount_cents=amount)
                    for k, o, amount in entries)
    session.flush()
    return True


def balance(session: Session, kind: str, owner: str | None = None) -> int:
    """Tổng nợ trừ có. `owner=None`: cộng mọi tài khoản cùng loại."""
    query = select(func.coalesce(func.sum(LedgerEntry.amount_cents), 0)).join(LedgerAccount).where(LedgerAccount.kind == kind)
    if owner is not None:
        query = query.where(LedgerAccount.owner_id == owner)
    return int(session.scalar(query))


def record_charge(session: Session, payment: Payment) -> bool:
    return post(session, "charge", payment.id, [("gateway", "", payment.amount_cents),
                                                ("held", payment.order_id, -payment.amount_cents)])


def record_refund(session: Session, payment: Payment, refund_id: str, amount: int) -> bool:
    return post(session, "refund", refund_id, [("held", payment.order_id, amount), ("gateway", "", -amount)])
