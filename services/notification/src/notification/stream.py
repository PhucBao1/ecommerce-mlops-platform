"""Đẩy thông báo mới tới trình duyệt (design doc notification 4.3).

Worker và API là hai tiến trình: worker `pg_notify`, một luồng ở đây `LISTEN` rồi đánh thức kết nối SSE của
đúng khách đó. Mỗi instance API tự nghe nên chạy nhiều instance không cần thêm Redis.
"""

import asyncio
import logging
import threading
from collections import defaultdict

import psycopg
from prometheus_client import Gauge

from notification.consumers import CHANNEL
from notification.settings import get_settings

logger = logging.getLogger(__name__)
STREAMS = Gauge("notification_streams", "Kết nối SSE đang mở")


class Hub:
    def __init__(self):
        self._waiters: dict[str, set[tuple[asyncio.AbstractEventLoop, asyncio.Event]]] = defaultdict(set)
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def subscribe(self, user_id: str) -> asyncio.Event | None:
        """None nếu khách đã mở quá nhiều kết nối."""
        event = asyncio.Event()
        with self._lock:
            if len(self._waiters[user_id]) >= get_settings().max_streams_per_user:
                return None
            self._waiters[user_id].add((asyncio.get_running_loop(), event))
        STREAMS.inc()
        return event

    def unsubscribe(self, user_id: str, event: asyncio.Event) -> None:
        with self._lock:
            self._waiters[user_id] = {w for w in self._waiters[user_id] if w[1] is not event}
            if not self._waiters[user_id]:
                del self._waiters[user_id]
        STREAMS.dec()

    def wake(self, user_id: str | None = None) -> None:
        with self._lock:
            groups = self._waiters.values() if user_id is None else [self._waiters.get(user_id, ())]
            targets = [w for group in groups for w in group]
        for loop, event in targets:
            loop.call_soon_threadsafe(event.set)

    def start(self) -> None:
        self._stop.clear()
        self._thread = threading.Thread(target=self._listen, name="notify-listener", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    def _listen(self) -> None:
        url = get_settings().notification_database_url.replace("postgresql+psycopg://", "postgresql://")
        while not self._stop.is_set():
            try:
                with psycopg.connect(url, autocommit=True) as conn:
                    conn.execute(f"LISTEN {CHANNEL}")
                    self.wake()  # bù thông báo tới trong lúc mất kết nối
                    while not self._stop.is_set():
                        for message in conn.notifies(timeout=1):
                            self.wake(message.payload)
            except psycopg.Error:
                logger.exception("notify_listener_error")
                self._stop.wait(2)


hub = Hub()
