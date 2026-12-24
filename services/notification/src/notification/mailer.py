"""Gửi email trong hàng đợi (design doc notification 4.2): tối đa 3 lần, không bao giờ log địa chỉ người nhận."""

import logging
import smtplib
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from functools import lru_cache

import httpx
from ecom_common.service_client import ServiceClient, ServiceToken
from prometheus_client import Counter
from sqlalchemy import select

from notification.db import db
from notification.models import EmailDelivery, Notification
from notification.settings import get_settings

logger = logging.getLogger(__name__)
EMAILS = Counter("notification_emails_total", "Email theo kết quả", ["type", "result"])
MAX_ATTEMPTS = 3
BACKOFF = (timedelta(seconds=10), timedelta(minutes=1))


@lru_cache(maxsize=1)
def identity() -> ServiceClient:
    s = get_settings()
    return ServiceClient(s.identity_url, ServiceToken(s.svc_client_id, s.svc_client_secret), timeout=5)


def recipient(user_id: str) -> str | None:
    """None: tài khoản không còn, chưa có hoặc chưa xác minh email."""
    response = identity().request("GET", f"/v1/internal/users/{user_id}/contact")
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json()["email"]


def send(to: str, n: Notification) -> None:
    s = get_settings()
    message = EmailMessage()
    message["From"], message["To"], message["Subject"] = s.email_from, to, n.title
    # Gửi lại sau khi tiến trình chết giữa chừng vẫn là cùng một Message-ID, hộp thư gộp được
    message["Message-ID"] = f"<{n.id}@shop.localhost>"
    message.set_content(f"{n.body}\n\nXem chi tiết: {s.storefront_url}{n.link}\n\nEcom Shop\n")
    with smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=10) as smtp:
        smtp.send_message(message)


def send_due(limit: int = 20) -> int:
    """Mỗi email một transaction; khóa dòng nên nhiều worker không gửi cùng một email."""
    done = 0
    while done < limit:
        with db.factory() as session, session.begin():
            row = session.scalar(select(EmailDelivery).where(
                EmailDelivery.status == "PENDING", EmailDelivery.next_attempt_at <= datetime.now(timezone.utc),
            ).order_by(EmailDelivery.next_attempt_at).limit(1).with_for_update(skip_locked=True))
            if row is None:
                return done
            _attempt(row, session.get(Notification, row.notification_id))
        done += 1
    return done


def _attempt(row: EmailDelivery, n: Notification) -> None:
    row.attempts += 1
    try:
        to = recipient(n.user_id)
        if to:
            send(to, n)
        row.status = "SENT" if to else "SKIPPED"
    except (OSError, smtplib.SMTPException, httpx.HTTPError) as exc:
        row.last_error = type(exc).__name__  # nội dung lỗi SMTP có thể chứa địa chỉ
        if row.attempts >= MAX_ATTEMPTS:
            row.status = "FAILED"
        else:
            row.next_attempt_at = datetime.now(timezone.utc) + BACKOFF[row.attempts - 1]
        logger.warning("email_failed", extra={"notification_id": n.id, "attempts": row.attempts, "error": row.last_error})
    EMAILS.labels(n.type, row.status.lower()).inc()
