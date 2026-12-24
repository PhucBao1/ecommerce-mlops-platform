"""API thông báo. Chỉ phiên của chính khách: token agent bị từ chối."""

import asyncio
import json
import time
from datetime import datetime, timezone
from typing import Literal

from ecom_common.auth import Principal, require_user_actor
from ecom_common.pagination import decode_token, encode_token
from ecom_common.problems import ProblemError, not_found
from fastapi import APIRouter, Depends, Path, Query, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict
from sqlalchemy import func, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from notification.content import KINDS, Channel
from notification.db import db
from notification.models import Notification, Preference
from notification.settings import get_settings
from notification.stream import hub

router = APIRouter(prefix="/v1/notifications", tags=["notifications"])
HEARTBEAT_SECONDS = 20


class NotificationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    type: str
    title: str
    body: str
    link: str
    order_id: str | None
    read_at: datetime | None
    created_at: datetime


class NotificationList(BaseModel):
    items: list[NotificationOut]
    unread: int
    next_page_token: str | None = None


class PreferenceItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    type: Literal[tuple(k for k, v in KINDS.items() if v.optional)]
    channel: Channel
    enabled: bool


class PreferenceList(BaseModel):
    """Chỉ có loại tắt được; "trợ lý đã đặt đơn" không nằm trong danh sách (US-2.7 AC3)."""

    items: list[PreferenceItem]


def _mine(user_id: str):
    return Notification.user_id == user_id, Notification.in_app


def _unread(session: Session, user_id: str) -> int:
    return session.scalar(select(func.count()).select_from(Notification).where(*_mine(user_id), Notification.read_at.is_(None)))


@router.get("", response_model=NotificationList)
def list_notifications(page_size: int = Query(default=20, ge=1, le=50), page_token: str | None = None,
                       principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session)):
    stmt = select(Notification).where(*_mine(principal.user_id))
    if (after := decode_token(page_token, 2)) is not None:
        try:
            position = (datetime.fromisoformat(after[0]), str(after[1]))
        except (TypeError, ValueError):
            raise ProblemError(400, "INVALID_PAGE_TOKEN", "page_token không hợp lệ") from None
        stmt = stmt.where(tuple_(Notification.created_at, Notification.id) < tuple_(*position))
    rows = session.scalars(stmt.order_by(Notification.created_at.desc(), Notification.id.desc()).limit(page_size + 1)).all()
    page = rows[:page_size]
    token = encode_token(page[-1].created_at.isoformat(), page[-1].id) if len(rows) > page_size else None
    return NotificationList(items=page, unread=_unread(session, principal.user_id), next_page_token=token)


@router.get("/preferences", response_model=PreferenceList)
def get_preferences(principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session)):
    saved = {(p.type, p.channel): p.enabled for p in session.scalars(select(Preference).where(Preference.user_id == principal.user_id))}
    return PreferenceList(items=[PreferenceItem(type=t, channel=c, enabled=saved.get((t, c), True))
                                 for t, kind in KINDS.items() for c in kind.optional])


@router.put("/preferences", response_model=PreferenceItem)
def set_preference(body: PreferenceItem, principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session)):
    if body.channel not in KINDS[body.type].optional:
        raise ProblemError(400, "NOT_OPTIONAL", "Không tắt được thông báo này ở kênh này",
                           errors=[{"field": "channel", "code": "NOT_OPTIONAL"}])
    values = {"user_id": principal.user_id, **body.model_dump()}
    session.execute(insert(Preference).values(**values).on_conflict_do_update(
        index_elements=["user_id", "type", "channel"], set_={"enabled": body.enabled}))
    session.commit()
    return body


@router.post(":read_all", status_code=204)
def read_all(principal: Principal = Depends(require_user_actor), session: Session = Depends(db.session)):
    session.execute(update(Notification).where(*_mine(principal.user_id), Notification.read_at.is_(None))
                    .values(read_at=datetime.now(timezone.utc)))
    session.commit()
    return Response(status_code=204)


@router.post("/{notification_id}:read", status_code=204)
def read(notification_id: str = Path(max_length=40), principal: Principal = Depends(require_user_actor),
         session: Session = Depends(db.session)):
    row = session.scalar(select(Notification).where(Notification.id == notification_id, *_mine(principal.user_id)))
    if row is None:
        raise not_found("thông báo")
    row.read_at = row.read_at or datetime.now(timezone.utc)
    session.commit()
    return Response(status_code=204)


def _latest(user_id: str) -> dict:
    with db.factory() as session:
        newest = session.scalar(select(Notification.id).where(*_mine(user_id))
                                .order_by(Notification.created_at.desc(), Notification.id.desc()).limit(1))
        return {"unread": _unread(session, user_id), "latest_id": newest}


@router.get("/stream", response_class=StreamingResponse, responses={200: {"content": {"text/event-stream": {}}}})
async def stream(request: Request, principal: Principal = Depends(require_user_actor)):
    """Event `unread` ngay khi nối và mỗi khi có thông báo mới; nội dung thì client đọc bằng `GET /v1/notifications`."""
    woken = hub.subscribe(principal.user_id)
    if woken is None:
        raise ProblemError(429, "TOO_MANY_STREAMS", "Bạn đang mở quá nhiều tab", headers={"Retry-After": "30"})

    async def events():
        deadline = time.monotonic() + get_settings().stream_seconds
        try:
            woken.set()
            while time.monotonic() < deadline and not await request.is_disconnected():
                if woken.is_set():
                    woken.clear()
                    yield f"event: unread\ndata: {json.dumps(await run_in_threadpool(_latest, principal.user_id))}\n\n"
                try:
                    await asyncio.wait_for(woken.wait(), min(HEARTBEAT_SECONDS, max(deadline - time.monotonic(), 0.01)))
                except asyncio.TimeoutError:
                    yield ": ping\n\n"
        finally:
            hub.unsubscribe(principal.user_id, woken)

    return StreamingResponse(events(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})
