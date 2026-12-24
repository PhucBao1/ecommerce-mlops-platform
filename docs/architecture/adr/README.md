# Sổ quyết định kiến trúc (ADR log)

> Quy trình theo [AWS Prescriptive Guidance](https://docs.aws.amazon.com/prescriptive-guidance/latest/architectural-decision-records/adr-process.html): Proposed → Accepted / Rejected → Superseded. ADR đã Accepted **không sửa**; muốn đổi thì viết ADR mới thay thế. Mẫu: `docs/templates/adr.md`.

| ADR | Quyết định | Trạng thái | Ngày |
|---|---|---|---|
| [0001](0001-frontend-nextjs-typescript.md) | Frontend dùng Next.js + TypeScript | Accepted | 12/12/2026 |
| [0002](0002-backend-python-fastapi.md) | Service nghiệp vụ mới dùng Python FastAPI | Accepted | 12/12/2026 |
| [0003](0003-compose-first-k8s-later.md) | Triển khai bằng Docker Compose trước, thiết kế sẵn cho k8s | Accepted | 12/12/2026 |
| [0004](0004-payment-simulated-first.md) | Thanh toán giả lập trước, sandbox VNPay/MoMo sau | Accepted | 12/12/2026 |
| [0005](0005-identity-provider-keycloak.md) | Identity provider: Keycloak | Accepted | 12/12/2026 |
| [0006](0006-reverse-proxy-traefik.md) | Reverse proxy: Traefik | Proposed | 12/12/2026 |
| [0007](0007-llm-gateway-litellm.md) | LLM gateway: LiteLLM Proxy | Accepted | 12/12/2026 |
| [0008](0008-postgres-single-instance-db-per-service.md) | Một Postgres instance, mỗi service một database | Proposed | 12/12/2026 |
| [0009](0009-checkout-saga-orchestration-outbox.md) | Checkout: saga điều phối + transactional outbox | Proposed | 12/12/2026 |
| [0010](0010-frontend-monorepo-pnpm-turborepo.md) | Frontend monorepo: pnpm workspace + Turborepo | Accepted | 12/12/2026 |
| [0011](0011-frontend-auth-library.md) | Thư viện đăng nhập Next.js: next-auth v4 sau lớp bọc `packages/auth` | Accepted | 12/12/2026 |
| [0012](0012-data-sources-amazon-rees46-vispam.md) | Nguồn dữ liệu: Amazon Reviews 2023 + REES46 + ViSpamReviews, bỏ Tiki | Accepted | 13/12/2026 |
| [0013](0013-money-in-usd.md) | Tiền trong hệ thống là cent USD; chỉ cổng VNPay quy đổi sang VND | Accepted | 13/12/2026 |
| [0014](0014-data-platform-on-aws.md) | Dữ liệu đầy đủ trên S3; xử lý trên EC2 spot trước, EMR Serverless sau | Accepted | 13/12/2026 |
| [0015](0015-english-product-content.md) | Nội dung sản phẩm giữ tiếng Anh gốc, không dịch máy (thay phần dịch của 0012) | Accepted | 24/12/2026 |
| [0016](0016-dev-sample-built-locally.md) | Tạo mẫu dev trực tiếp trên máy local khi chưa có AWS (bổ sung 0014) | Accepted | 24/12/2026 |
| [0017](0017-recommendation-service.md) | Service gợi ý mới `recommendation`, tách khỏi `recsys` cũ | Proposed | 24/12/2026 |
| [0018](0018-double-entry-ledger.md) | Sổ cái bút toán kép đặt trong `payment-sim` | Proposed | 24/12/2026 |

**Câu hỏi chưa thành ADR (quyết định trong design doc):** vector store cho RAG (giữ FAISS/Qdrant hay gộp pgvector) → `design/agent-v2`; ánh xạ REES46 → tập con catalog → `design/data-foundation`.
