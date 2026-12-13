# Bí mật và quyền truy cập (Secrets & Access)

> Trạng thái: Draft · Ngày: 12/12/2026 · Liên quan: ADR-0005, ADR-0008, ADR-0007

## 1. Hiện trạng (từ code)
- `.env` + `config/dev.env`; `ADMIN_API_KEY` dùng chung; CI deploy dùng GitHub OIDC → AWS (tốt, giữ nguyên).
- Rủi ro: API key LLM trong `.env` của nhiều service; Postgres dùng user chung; **mật khẩu MinIO viết cứng trong `src/crawler/spiders/main.py`** (giá trị dev, nhưng mẫu xấu) — crawler Tiki sẽ bị gỡ theo ADR-0012 (nợ T7); nếu giữ lại thì đọc từ biến môi trường. Spark Thrift chạy `auth: NONE` và catalog Iceberg dùng mật khẩu mặc định trong compose → chỉ mạng nội bộ (nợ T5).

## 2. Quy tắc
| Loại bí mật | Local (Compose) | EC2 / cloud | Ai đọc |
|---|---|---|---|
| Khóa API LLM (Anthropic…) | `.env` chỉ cho `llm-gateway` | AWS Secrets Manager (Terraform đã có `secrets.tf`) | Chỉ llm-gateway |
| Virtual key LiteLLM | sinh khi khởi tạo, `.env` từng service | Secrets Manager | Service tương ứng |
| Mật khẩu DB theo service | `.env` | Secrets Manager | Service tương ứng |
| Client secret Keycloak | file realm import (giá trị dev) | Secrets Manager | identity, 3 app (BFF) |
| Khóa ký JWT | Keycloak giữ | Keycloak giữ | Không ai khác |

- `.env` không commit; `.env.example` chỉ chứa tên biến.
- `gitleaks` và `detect-private-key` **đã có** trong pre-commit; thêm bước gitleaks vào CI.
- Xoay vòng: virtual key LLM mỗi 90 ngày hoặc khi lộ.

## 3. Ma trận quyền (RBAC + scope)
| Vai trò | Storefront | Seller | Ops | Ghi chú |
|---|---|---|---|---|
| buyer | đọc/ghi dữ liệu của mình | — | — | |
| seller | như buyer | dữ liệu của `seller_id` mình | — | |
| ops | — | đọc | kiểm duyệt, thí nghiệm, data agent | |
| admin | — | — | toàn quyền | Tối đa 1–2 tài khoản |
| service account | — | — | — | Client credentials, scope theo service |
| agent (token ủy quyền) | scope theo `delegation` | scope theo `delegation` (seller) | đọc Gold (data agent) | Hạn ngắn (≤ 15 phút), làm mới qua identity |

## 4. Truy cập máy chủ
- EC2: chỉ SSM Session Manager, không mở SSH ra internet (giữ theo Terraform hiện tại). `scripts/deploy_ec2.sh` (SSH + copy `.env`) trái quy tắc này → xóa (design doc `repo-restructure`).
- Grafana, Kafka UI, Airflow, MLflow, Keycloak admin: chỉ qua Traefik với xác thực, không expose trực tiếp.
