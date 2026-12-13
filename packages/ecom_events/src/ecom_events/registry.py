"""Topic → schema Avro.

Mỗi event có một file payload `schemas/<domain>/<entity>.<event>.v<n>.avsc`;
schema đầy đủ = `schemas/envelope.avsc` với trường `payload` thay bằng record đó.
Subject trên Schema Registry: `<topic>-value`.
"""

import copy
import io
import json
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING, Any

import fastavro
from fastavro.validation import validate

if TYPE_CHECKING:
    from ecom_events.envelope import Envelope

SCHEMAS_DIR = Path(__file__).parent / "schemas"
DOMAINS = (
    "identity", "catalog", "search", "order", "inventory", "payment", "review",
    "recsys", "agent", "experiment", "fraud", "track", "promotion",
)
_TOPIC_RE = re.compile(rf"^({'|'.join(DOMAINS)})\.([a-z_]+)\.([a-z_]+)\.v(\d+)$")


@dataclass(frozen=True)
class Topic:
    domain: str
    entity: str
    event: str
    version: int

    @property
    def event_type(self) -> str:
        return f"{self.domain}.{self.entity}.{self.event}"

    @property
    def name(self) -> str:
        return f"{self.event_type}.v{self.version}"

    @property
    def payload_path(self) -> Path:
        return SCHEMAS_DIR / self.domain / f"{self.entity}.{self.event}.v{self.version}.avsc"


def parse_topic(topic: str) -> Topic:
    m = _TOPIC_RE.match(topic)
    if not m:
        raise ValueError(f"Tên topic sai chuẩn <domain>.<entity>.<event>.v<n>: {topic!r}")
    return Topic(m[1], m[2], m[3], int(m[4]))


def subject(topic: str) -> str:
    return f"{topic}-value"


def compose(envelope: dict, payload: dict, topic: str) -> dict:
    """Ghép envelope + payload thành record Avro, tên `ecom.events.<domain>.<Entity><Event>V<n>`."""
    t = parse_topic(topic)
    full = copy.deepcopy(envelope)
    full["name"] = "".join(p.title() for p in f"{t.entity}_{t.event}".split("_")) + f"V{t.version}"
    full["namespace"] = f"ecom.events.{t.domain}"
    for field in full["fields"]:
        if field["name"] == "payload":
            field["type"] = payload
            break
    else:
        raise ValueError("envelope.avsc thiếu trường payload")
    return full


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def schema_dict(topic: str) -> dict:
    """Schema đầy đủ (dict JSON) của topic; lỗi nếu chưa có file payload."""
    t = parse_topic(topic)
    if not t.payload_path.exists():
        raise KeyError(f"Chưa có schema cho {topic}: {t.payload_path.relative_to(SCHEMAS_DIR)}")
    return compose(load_json(SCHEMAS_DIR / "envelope.avsc"), load_json(t.payload_path), topic)


def schema_str(topic: str) -> str:
    return json.dumps(schema_dict(topic), separators=(",", ":"))


@lru_cache(maxsize=None)
def parsed_schema(topic: str):
    return fastavro.parse_schema(copy.deepcopy(schema_dict(topic)))


def known_topics() -> list[str]:
    out = []
    for path in sorted(SCHEMAS_DIR.glob("*/*.avsc")):
        out.append(f"{path.parent.name}.{path.stem}")
    return out


def to_record(envelope: "Envelope") -> dict[str, Any]:
    return envelope.model_dump()


def encode(envelope: "Envelope") -> bytes:
    """Avro nhị phân (không kèm schema id) — kiểm payload khớp schema, lỗi thì raise."""
    schema = parsed_schema(envelope.topic)
    record = to_record(envelope)
    validate(record, schema, raise_errors=True)
    buf = io.BytesIO()
    fastavro.schemaless_writer(buf, schema, record)
    return buf.getvalue()


def decode(topic: str, data: bytes, writer_schema: dict | None = None) -> dict[str, Any]:
    """Đọc Avro nhị phân; `writer_schema` là schema lúc ghi (lấy từ Registry) nếu khác bản local."""
    reader = parsed_schema(topic)
    writer = fastavro.parse_schema(copy.deepcopy(writer_schema)) if writer_schema else reader
    return fastavro.schemaless_reader(io.BytesIO(data), writer, reader)
