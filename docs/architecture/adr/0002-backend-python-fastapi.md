# ADR-0002: Service nghiệp vụ mới dùng Python FastAPI

Trạng thái: **Accepted** · Ngày chấp nhận: 12/12/2026 · Phiên bản: 1
Liên quan: ARCHITECTURE_V2 mục 4; REFACTOR_PLAN

## Bối cảnh
- Cần thêm catalog, search, cart-order, payment-sim, review, notification, experiment, tracking-ingest, identity.
- Code hiện có (recsys, agent, nlp, producer) đều là Python FastAPI; một người phát triển và vận hành.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| **Python FastAPI** | Đồng nhất với code hiện có; dùng chung `ecom_common`, `ecom_events`; OpenAPI tự sinh; Pydantic validate | Hiệu năng thấp hơn Go/Java (chấp nhận được ở quy mô dự án) |
| Go | Hiệu năng cao, binary nhỏ | Thêm một ngôn ngữ, không dùng chung thư viện |
| Java/Spring Boot | Giống nhiều sàn lớn | Nặng, tốn công nhất |

## Quyết định
Dùng **Python FastAPI** cho mọi service mới; async I/O với SQLAlchemy 2 (async) + Alembic cho migration.

## Hệ quả
- Một bộ công cụ: uv workspace, ruff, mypy, pytest (REFACTOR_PLAN GĐ 4).
- Phần nóng về hiệu năng (search, checkout) đo bằng load test; nếu không đạt SLO mới cân nhắc tối ưu hoặc ADR mới.
