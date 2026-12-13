"""Đồ giả cho test: Schema Registry trong bộ nhớ, Kafka producer ghi lại message.

Fixture Testcontainers (Postgres) nằm ở `tests/conftest.py` của package.
"""

import itertools
from dataclasses import dataclass


@dataclass
class _Registered:
    schema_id: int


@dataclass
class _Schema:
    schema_str: str


class InMemorySchemaRegistry:
    """Đủ cho `SchemaIds` và `Decoder`: register_schema, lookup_schema, get_schema."""

    def __init__(self):
        self._ids = itertools.count(1)
        self._by_subject: dict[tuple[str, str], int] = {}
        self._by_id: dict[int, str] = {}

    def register_schema(self, subject_name, schema, normalize_schemas=False) -> int:
        k = (subject_name, schema.schema_str)
        if k not in self._by_subject:
            sid = next(self._ids)
            self._by_subject[k] = sid
            self._by_id[sid] = schema.schema_str
        return self._by_subject[k]

    def lookup_schema(self, subject_name, schema, **_):
        k = (subject_name, schema.schema_str)
        if k not in self._by_subject:
            raise LookupError(f"Schema chưa đăng ký cho {subject_name}")
        return _Registered(self._by_subject[k])

    def get_schema(self, schema_id, **_):
        return _Schema(self._by_id[schema_id])


@dataclass
class SentMessage:
    topic: str
    key: object
    value: bytes


class FakeKafkaProducer:
    """Ghi lại message; `fail=True` thì delivery report báo lỗi."""

    def __init__(self, fail: bool = False):
        self.fail = fail
        self.messages: list[SentMessage] = []
        self._pending: list = []

    def produce(self, topic, key=None, value=None, on_delivery=None):
        msg = SentMessage(topic, key, value)
        if not self.fail:
            self.messages.append(msg)
        self._pending.append((on_delivery, msg))

    def poll(self, timeout=0):
        return self.flush(timeout)

    def flush(self, timeout=None):
        for cb, msg in self._pending:
            if cb:
                cb("delivery failed" if self.fail else None, msg)
        self._pending.clear()
        return 0
