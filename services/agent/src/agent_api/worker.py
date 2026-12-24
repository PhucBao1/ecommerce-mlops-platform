"""Tiến trình nền của agent: gửi outbox, hủy hành động quá hạn, xóa hội thoại hết hạn giữ."""

from datetime import datetime, timezone

from ecom_events.runner import run_worker
from sqlalchemy import select

from agent_api import actions
from agent_api.db import db, get_checkpointer
from agent_api.models import Conversation
from agent_api.settings import get_settings


def delete_old_conversations(checkpointer=None) -> int:
    """DATA_PRIVACY mục 4: 24 giờ, hoặc 30 ngày khi khách đồng ý `agent_memory`."""
    checkpointer = checkpointer or get_checkpointer()
    with db.factory() as session, session.begin():
        rows = session.scalars(select(Conversation).where(Conversation.retain_until < datetime.now(timezone.utc))
                               .limit(500).with_for_update(skip_locked=True)).all()
        for row in rows:
            checkpointer.delete_thread(row.id)
            session.delete(row)
    return len(rows)


def main() -> None:
    run_worker("agent", session_factory=db.factory, auto_register=get_settings().schema_auto_register,
               jobs={"expire-actions": (15, actions.expire), "delete-conversations": (600, delete_old_conversations)})


if __name__ == "__main__":
    main()
