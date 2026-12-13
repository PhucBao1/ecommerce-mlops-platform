"""Gửi event thẳng lên Kafka (service AI, tracking-ingest) và đóng khung Confluent wire format.

Không có fallback JSON: Schema Registry lỗi thì raise (design doc mục 1, US-0.7 AC3).
"""

import logging
import struct
from typing import Callable

from confluent_kafka import Producer
from confluent_kafka.schema_registry import Schema, SchemaRegistryClient

from ecom_common.config import get_settings
from ecom_common.kafka import build_producer
from ecom_events import registry
from ecom_events.envelope import Envelope

logger = logging.getLogger(__name__)

MAGIC_BYTE = 0
HEADER = struct.Struct(">bI")  # magic byte + schema id 4 byte big-endian

# Cấu hình producer giữ như avro_producer.py cũ
PRODUCER_CONF = {"acks": "all", "enable.idempotence": True, "compression.type": "snappy"}


class SchemaIds:
    """Tra schema id theo topic, cache trong process.

    Production: chỉ `lookup` — schema đăng ký ở bước deploy (design doc 4.4).
    Dev/test: `auto_register=True` để đăng ký lúc chạy.
    """

    def __init__(self, client: SchemaRegistryClient, auto_register: bool = False):
        self.client = client
        self.auto_register = auto_register
        self._ids: dict[str, int] = {}

    def get(self, topic: str) -> int:
        if topic not in self._ids:
            schema = Schema(registry.schema_str(topic), "AVRO")
            subj = registry.subject(topic)
            if self.auto_register:
                self._ids[topic] = self.client.register_schema(subj, schema)
            else:
                self._ids[topic] = self.client.lookup_schema(subj, schema).schema_id
        return self._ids[topic]

    def frame(self, topic: str, avro_bytes: bytes) -> bytes:
        return HEADER.pack(MAGIC_BYTE, self.get(topic)) + avro_bytes


def unframe(value: bytes) -> tuple[int, bytes]:
    """Tách (schema id, Avro nhị phân) từ message Kafka."""
    if len(value) < HEADER.size:
        raise ValueError("message ngắn hơn header Confluent")
    magic, schema_id = HEADER.unpack_from(value)
    if magic != MAGIC_BYTE:
        raise ValueError(f"magic byte sai: {magic}")
    return schema_id, value[HEADER.size:]


class EventProducer:
    def __init__(self, producer: Producer, schema_ids: SchemaIds):
        self.producer = producer
        self.schema_ids = schema_ids

    def send(self, envelope: Envelope, key: str, on_delivery: Callable | None = None) -> None:
        value = self.schema_ids.frame(envelope.topic, registry.encode(envelope))
        self.producer.produce(envelope.topic, key=key, value=value, on_delivery=on_delivery)
        self.producer.poll(0)


def build_schema_ids(auto_register: bool = False, url: str | None = None) -> SchemaIds:
    return SchemaIds(SchemaRegistryClient({"url": url or get_settings().schema_registry_url}), auto_register)


def build_event_producer(auto_register: bool = False) -> EventProducer:
    return EventProducer(build_producer(PRODUCER_CONF), build_schema_ids(auto_register))
