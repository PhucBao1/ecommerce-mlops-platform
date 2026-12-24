"""Engine đang phục vụ: artifact cộng hàng mới và lượt mua thật, làm mới định kỳ từ recsys_db."""

import logging
import threading
import time
from datetime import datetime, timedelta, timezone
from functools import lru_cache

import numpy as np
from prometheus_client import Gauge
from sqlalchemy import func, select

from recommendation.db import db
from recommendation.engine import Engine, NewItem, get_engine
from recommendation.models import Item, Purchase
from recommendation.settings import get_settings

logger = logging.getLogger(__name__)
NEW_ITEMS = Gauge("recommendation_new_items", "Sản phẩm thêm sau lúc train đang được gợi ý")


class Live:
    def __init__(self, base: Engine):
        self._base = self._extended = self._engine = base
        self._stamp = None
        self._checked = float("-inf")
        self._lock = threading.Lock()

    def current(self) -> Engine:
        return self._engine

    def refresh_if_stale(self) -> None:
        """Gọi sau khi đã trả lời, nên không request nào phải chờ. Lỗi thì giữ bản đang có."""
        if time.monotonic() - self._checked < get_settings().live_refresh_seconds:
            return
        if not self._lock.acquire(blocking=False):
            return
        try:
            self.refresh()
        except Exception as exc:
            logger.warning("live_refresh_failed", extra={"error": type(exc).__name__})
        finally:
            self._checked = time.monotonic()
            self._lock.release()

    def refresh(self) -> None:
        settings = get_settings()
        since = datetime.now(timezone.utc) - timedelta(days=settings.trending_window_days)
        embedded = Item.embedding.is_not(None)
        with db.factory() as session:
            stamp = session.execute(select(func.count(), func.max(Item.embedded_at)).where(embedded)).one()
            if stamp != self._stamp:
                rows = session.execute(select(Item.product_id, Item.category_path, Item.embedding).where(embedded)).all()
                self._extended = self._base.with_new_items(
                    [NewItem(p, path, np.frombuffer(e, np.float32)) for p, path, e in rows])
                self._stamp = stamp
                NEW_ITEMS.set(len(self._extended.ids) - len(self._base.ids))
            # Đếm người chứ không đếm số lượng: một người mua 50 cái không thành hàng thịnh hành
            buyers = session.execute(
                select(Purchase.product_id, func.count(Purchase.user_id.distinct()))
                .where(Purchase.purchased_at >= since, ~Purchase.cancelled).group_by(Purchase.product_id)).all()
        self._engine = self._extended.with_buyers({p: n for p, n in buyers}, settings.trending_prior_buyers)


@lru_cache(maxsize=1)
def get_live() -> Live:
    return Live(get_engine())
