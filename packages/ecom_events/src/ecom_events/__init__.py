"""Thư viện event dùng chung (design doc `events-and-outbox`, EVENT_GUIDELINES).

- `envelope`: model Envelope + `build_envelope`
- `registry`: tên topic → schema Avro (envelope + payload), encode/decode
- `outbox`: bảng `outbox` + `add_event` (gọi trong transaction nghiệp vụ)
- `relay`: polling publisher đẩy outbox lên Kafka
- `producer`: gửi thẳng cho service AI / tracking-ingest — không fallback JSON
- `consumer`: khử trùng (`processed_events` hoặc Redis) + retry + DLQ
- `testing`: Schema Registry và Kafka producer giả cho test
"""

__version__ = "0.1.0"
