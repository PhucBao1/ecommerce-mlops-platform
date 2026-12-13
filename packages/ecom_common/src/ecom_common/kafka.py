"""Kafka producer dùng chung (confluent-kafka)."""

import atexit
import logging

from confluent_kafka import Producer

from ecom_common.config import get_settings

logger = logging.getLogger(__name__)


def build_producer(extra_conf: dict | None = None) -> Producer:
    """Producer với `bootstrap.servers` từ `KAFKA_BOOTSTRAP_SERVERS`; `extra_conf` ghi đè/bổ sung."""
    conf = {"bootstrap.servers": get_settings().kafka_bootstrap_servers}
    conf.update(extra_conf or {})
    return Producer(conf)


def flush_producer(producer: Producer, name: str = "kafka_producer", timeout: float = 10) -> int:
    """Gửi hết message còn trong hàng đợi; trả số message chưa gửi được."""
    remaining = producer.flush(timeout)
    if remaining > 0:
        logger.warning("%s_flush_incomplete remaining=%d", name, remaining)
    return remaining


def flush_on_exit(producer: Producer, name: str = "kafka_producer") -> None:
    """Đăng ký flush 1 lần lúc process tắt (không flush mỗi message — giữ batching)."""
    atexit.register(flush_producer, producer, name)
