# ADR-0008: Một Postgres instance, mỗi service một database

Trạng thái: **Proposed** · Ngày: 12/12/2026
Liên quan: ARCHITECTURE_V2 mục 5

## Bối cảnh
- Nguyên tắc: mỗi service sở hữu dữ liệu của mình (ARCHITECTURE_V2 mục 0).
- Hiện có 3–4 Postgres rời (Iceberg catalog, MLflow, Airflow, RDS); máy dev có hạn RAM.

## Các phương án
| Phương án | Ưu | Nhược |
|---|---|---|
| **Một instance "app", mỗi service một database + user riêng** | Ít tài nguyên; vẫn cách ly quyền | Chung tài nguyên, sự cố instance ảnh hưởng mọi service |
| Mỗi service một instance | Cách ly tối đa | Tốn RAM, vận hành nặng |
| Chung một database nhiều schema | Ít nhất | Dễ bị đọc chéo, khó tách sau |

## Quyết định (đề xuất)
Một Postgres "app" cho service mới: `identity_db`, `keycloak_db`, `catalog_db`, `search_db` (có pgvector), `order_db`, `payment_db`, `review_db`, `experiment_db`, `notification_db`, `agent_db`, `litellm_db`. Mỗi DB một user chỉ có quyền trên DB đó. Giữ riêng Postgres của Iceberg catalog, MLflow, Airflow.

## Hệ quả
- Không join chéo database; cần dữ liệu service khác thì gọi API hoặc dùng event.
- Khi lên k8s có thể tách `order_db` + `payment_db` ra instance riêng mà không đổi code (chỉ đổi biến môi trường).
