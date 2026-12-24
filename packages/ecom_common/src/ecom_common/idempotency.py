"""`Idempotency-Key` cho POST chạm tiền/hàng (API_GUIDELINES mục 5).

Dòng khóa được chèn **trong cùng transaction** với thay đổi nghiệp vụ, nên không có trạng thái
"đã chiếm khóa nhưng chưa làm gì" bị kẹt khi process chết. Hai request cùng khóa chạy song song:
request sau chờ ở ràng buộc UNIQUE tới khi request đầu commit, rồi đọc kết quả của nó.

    claim = claim_key(session, key, scope=user_id, request={...})
    if claim.response: return replay(claim)       # đã có kết quả
    if claim.is_new: ...làm phần trong DB...      # cùng transaction
    save_response(session, claim, 201, body)
"""

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Annotated, Any

import sqlalchemy as sa
from fastapi import Header
from fastapi.responses import JSONResponse
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.orm import Session

from ecom_common.problems import ProblemError

RETENTION = timedelta(hours=24)

# Table thuần (không gắn vào Base nào): service tự tạo bằng create_idempotency_table trong migration
_table = sa.Table(
    "idempotency_keys", sa.MetaData(),
    sa.Column("scope", sa.String(100), primary_key=True),
    sa.Column("key", sa.String(64), primary_key=True),
    sa.Column("request_hash", sa.String(64), nullable=False),
    sa.Column("status_code", sa.Integer),
    sa.Column("response", JSONB),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
)


def create_idempotency_table(op) -> None:
    op.create_table("idempotency_keys", *(c._copy() for c in _table.columns))


def idempotency_key(value: Annotated[str | None, Header(alias="Idempotency-Key")] = None) -> str:
    """FastAPI dependency: bắt buộc có và là UUID (không cho nhét dữ liệu cá nhân vào khóa)."""
    if not value:
        raise ProblemError(400, "IDEMPOTENCY_KEY_REQUIRED", "Thiếu header Idempotency-Key")
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise ProblemError(400, "IDEMPOTENCY_KEY_INVALID", "Idempotency-Key phải là UUID") from None


@dataclass
class Claim:
    scope: str
    key: str
    is_new: bool
    status_code: int | None = None
    response: Any = None

    @property
    def done(self) -> bool:
        return self.status_code is not None

    def replay(self) -> JSONResponse:
        media = "application/problem+json" if self.status_code >= 400 else "application/json"
        return JSONResponse(self.response, status_code=self.status_code, media_type=media,
                            headers={"Idempotent-Replayed": "true"})


def _hash(request: Any) -> str:
    return hashlib.sha256(json.dumps(request, sort_keys=True, default=str).encode()).hexdigest()


def find_key(session: Session, key: str, *, scope: str, request: Any) -> Claim | None:
    row = session.execute(sa.select(_table).where(_table.c.scope == scope, _table.c.key == key)).one_or_none()
    if row is None:
        return None
    if row.request_hash != _hash(request):
        raise ProblemError(409, "IDEMPOTENCY_KEY_REUSED", "Idempotency-Key đã dùng cho yêu cầu khác")
    return Claim(scope, key, False, row.status_code, row.response)


def claim_key(session: Session, key: str, *, scope: str, request: Any) -> Claim:
    inserted = session.execute(insert(_table).values(scope=scope, key=key, request_hash=_hash(request))
                               .on_conflict_do_nothing().returning(_table.c.key)).scalar()
    if inserted:
        return Claim(scope, key, True)
    return find_key(session, key, scope=scope, request=request)


def save_response(session: Session, claim: Claim, status_code: int, response: Any) -> None:
    session.execute(sa.update(_table).where(_table.c.scope == claim.scope, _table.c.key == claim.key)
                    .values(status_code=status_code, response=response))


def cleanup_keys(session: Session) -> int:
    return session.execute(sa.delete(_table).where(
        _table.c.created_at < datetime.now(timezone.utc) - RETENTION)).rowcount
