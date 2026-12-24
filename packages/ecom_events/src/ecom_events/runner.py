"""Tiến trình nền của service: relay outbox và consumer (design doc 4.2, 4.3).

Cùng image với service, lệnh khác:

    python -m catalog.worker          # gọi run_worker(...) bên dưới
"""

import logging
import os
import signal
import threading
import time
from typing import Callable, Iterable

from confluent_kafka import Consumer, Producer
from confluent_kafka.schema_registry import SchemaRegistryClient

from ecom_common.config import get_settings
from ecom_common.kafka import build_producer
from ecom_common.logging import setup_json_logging
from ecom_common.tracing import setup_tracing, shutdown_tracing
from ecom_events.consumer import Decoder, EventProcessor, Handler, consumer_conf, run
from ecom_events.producer import PRODUCER_CONF, build_schema_ids
from ecom_events.relay import OutboxRelay

logger = logging.getLogger(__name__)

# Topic chưa tồn tại lúc consumer khởi động: tự tạo, và nhận ra sớm thay vì chờ 5 phút mặc định
CONSUMER_EXTRA = {"allow.auto.create.topics": True, "topic.metadata.refresh.interval.ms": 10_000}


def _periodic(name: str, every: float, func: Callable[[], object], stop: threading.Event) -> None:
    while not stop.wait(every):
        try:
            func()
        except Exception:
            logger.exception("periodic_job_error", extra={"job": name})


def _consume(handler: Handler, session_factory, dedup, dlq: Producer, stop: threading.Event) -> None:
    """Consumer chết vì lỗi hạ tầng (Kafka, Registry) thì dựng lại; offset chưa commit nên không mất."""
    while not stop.is_set():
        consumer = Consumer(consumer_conf(handler.group, CONSUMER_EXTRA))
        try:
            decoder = Decoder(SchemaRegistryClient({"url": get_settings().schema_registry_url}))
            run(consumer, EventProcessor(handler, decoder, dlq, session_factory=session_factory,
                                         dedup=dedup), stop)
        except Exception:
            logger.exception("consumer_crashed", extra={"topic": handler.topic, "group": handler.group})
            stop.wait(5)
        finally:
            consumer.close()


def run_worker(
    service: str,
    *,
    session_factory=None,
    dedup=None,
    relay: bool = True,
    handlers: Iterable[Handler] = (),
    jobs: dict[str, tuple[float, Callable[[], object]]] | None = None,
    auto_register: bool = False,
    stop: threading.Event | None = None,
) -> None:
    """Chạy relay, mỗi handler một luồng, và job định kỳ `{tên: (giây, hàm)}` tới khi SIGTERM."""
    setup_json_logging()
    setup_tracing(f"{service}-worker")
    if stop is None:
        stop = threading.Event()
        for sig in (signal.SIGTERM, signal.SIGINT):
            signal.signal(sig, lambda *_: stop.set())
    if port := os.getenv("WORKER_METRICS_PORT"):
        # Đơn được xác nhận ở đây chứ không ở API, nên worker cũng phải có /metrics
        from prometheus_client import start_http_server

        start_http_server(int(port))
    threads = []
    if relay:
        outbox = OutboxRelay(session_factory, build_producer(PRODUCER_CONF), build_schema_ids(auto_register))
        threads.append(threading.Thread(target=outbox.run_forever, args=(stop,), name="relay"))
    handlers = list(handlers)
    if handlers:
        dlq = build_producer(PRODUCER_CONF)
        threads += [threading.Thread(target=_consume, args=(h, session_factory, dedup, dlq, stop),
                                     name=f"{h.group}:{h.topic}") for h in handlers]
    threads += [threading.Thread(target=_periodic, args=(name, every, func, stop), name=name)
                for name, (every, func) in (jobs or {}).items()]
    for thread in threads:
        thread.start()
    logger.info("worker_started", extra={"service": service, "threads": [t.name for t in threads]})
    while any(t.is_alive() for t in threads):
        # Luồng con chết bất ngờ → dừng cả tiến trình để Docker khởi động lại
        if not stop.is_set() and not all(t.is_alive() for t in threads):
            logger.error("worker_thread_died")
            stop.set()
        time.sleep(0.5)
    shutdown_tracing()
