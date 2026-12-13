import json
import logging

from ecom_common.kafka import build_producer, flush_producer

from src.data_pipeline.streaming.producer.config import settings
from src.data_pipeline.streaming.producer.metrics import (
    DLQ_ERROR_COUNTER,
    KAFKA_STATUS_GAUGE,
)

logger = logging.getLogger(__name__)


class KafkaProducerManager:
    def __init__(self):
        # bootstrap lấy từ settings riêng của producer (đọc được cả file .env)
        self.producer = build_producer(
            {
                "bootstrap.servers": settings.KAFKA_BOOTSTRAP_SERVERS,
                "acks": "all",
                "enable.idempotence": True,
                "compression.type": "snappy",
                "linger.ms": 10,
                "batch.num.messages": 1000,
                "queue.buffering.max.messages": 100000,
            }
        )

    def _delivery_report(self, err, msg):
        if err:
            logger.error("Kafka delivery failed: %s", err)
            DLQ_ERROR_COUNTER.inc()
            KAFKA_STATUS_GAUGE.set(0)
        else:
            KAFKA_STATUS_GAUGE.set(1)
            logger.debug(
                "Message delivered topic=%s partition=%s offset=%s",
                msg.topic(),
                msg.partition(),
                msg.offset(),
            )

    def send(self, topic: str, key: str, value: dict):
        try:
            self.producer.produce(
                topic=topic,
                key=key,
                value=json.dumps(value, ensure_ascii=False),
                callback=self._delivery_report,
            )

            self.producer.poll(0)
        except Exception as e:
            logger.exception("Kafka produce error: %s", e)
            DLQ_ERROR_COUNTER.inc()
            raise

    def flush(self, timeout=10):
        flush_producer(self.producer, "review_producer", timeout)


kafka_producer = KafkaProducerManager()
