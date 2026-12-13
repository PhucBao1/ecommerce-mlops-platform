# Design doc: repo-restructure

Trạng thái: Draft · Ngày: 12/12/2026 · Lát cắt: 0 · Service: toàn repo
Liên quan: [PRD lát 0](../product/prd/slice-0.md), [REFACTOR_PLAN.md](../../REFACTOR_PLAN.md) (kế hoạch chi tiết), [ADR-0002](../architecture/adr/0002-backend-python-fastapi.md), [ADR-0003](../architecture/adr/0003-compose-first-k8s-later.md), [ARCHITECTURE_V2 mục 19](../architecture/ARCHITECTURE_V2.md)

> Tài liệu này **không lặp lại** REFACTOR_PLAN. Nó ghi (1) những gì thay đổi so với REFACTOR_PLAN sau khi có kiến trúc v2, (2) thứ tự ghép với các design doc khác của lát 0, (3) tiêu chí xong.

## 1. Bối cảnh và phạm vi
REFACTOR_PLAN (viết trước kiến trúc v2) đặt 6 giai đoạn GĐ0–GĐ5 cho code Python hiện có. Kiến trúc v2 thêm: service nghiệp vụ mới, `frontend/` (Next.js), `packages/ecom_events`, `deploy/idp`, `deploy/llm-gateway`. Cần một cấu trúc đích chung để các lát sau không phải dời thư mục lần nữa.

## 2. Mục tiêu / Không phải mục tiêu
- **Mục tiêu:** cấu trúc đích chứa được mọi service trong ROADMAP; GĐ0–GĐ2 của REFACTOR_PLAN xong; CI xanh; không đổi hành vi service cũ.
- **Không phải:** viết service mới (thuộc design doc khác); nâng Python (giữ 3.10 theo REFACTOR_PLAN quyết định #8).

## 3. Sản phẩm (lớp 1)
Không có thay đổi người dùng thấy. Metric nội bộ: thời gian từ clone tới chạy được lát hiện tại (mục tiêu ≤ 30 phút, đo bằng `getting-started`).

## 4. Kỹ thuật (lớp 2)

### 4.1 Cấu trúc đích (bổ sung vào REFACTOR_PLAN mục 3)
```
services/
  recsys/ agent/ nlp/                # code hiện có (GĐ2 REFACTOR_PLAN)
  identity/ catalog/ search/ cart_order/ payment_sim/ review/
  notification/ experiment/ tracking_ingest/   # lát 0–2, tạo dần
  enrichment/ forecast/ fraud/                 # lát 3–4
packages/
  ecom_common/      # GĐ1 REFACTOR_PLAN: config, logging, tracing, auth (xác minh JWT)
  ecom_events/      # mới: envelope, outbox, consumer idempotent (events-and-outbox)
frontend/           # pnpm workspace (ADR-0010)
pipelines/ ml/ monitoring/ tools/ configs/   # như REFACTOR_PLAN
deploy/
  compose/          # file compose (compose-and-gateway)
  idp/              # realm Keycloak (identity-and-auth)
  llm-gateway/      # config LiteLLM (llm-gateway)
  traefik/          # cấu hình tĩnh Traefik
  terraform/ k8s/   # như REFACTOR_PLAN
  nginx/            # tạm giữ; xóa khi LiteLLM thay nginx-vllm (llm-gateway mục 4)
scripts/check_docs.py
docs/
```
Tên thư mục Python dùng gạch dưới (`cart_order`), tên service/container dùng gạch ngang (`cart-order`) — theo GLOSSARY.

### 4.2 Thay đổi so với REFACTOR_PLAN
| # | REFACTOR_PLAN | Sau kiến trúc v2 | Lý do |
|---|---|---|---|
| 1 | Giữ 5 file compose trong `deploy/compose/` (quyết định #3) | GĐ2 chỉ **di chuyển**; gộp theo profile làm sau ở `compose-and-gateway` | Tách việc dời file (rủi ro path) khỏi việc đổi cấu trúc compose; mỗi PR một loại thay đổi |
| 2 | `deploy/nginx/` giữ nguyên | Đánh dấu sẽ xóa | LiteLLM load balance được nhiều deployment cùng tên model, thay được nginx-vllm |
| 3 | `scripts/deploy_ec2.sh` (SSH + scp `.env`) | **Xóa**, dùng workflow deploy SSM hiện có | Mâu thuẫn với SECRETS_AND_ACCESS (chỉ SSM, không SSH; không copy `.env`) |
| 4 | `packages/` chỉ có `ecom_common` | Thêm `ecom_events` | EVENT_GUIDELINES |
| 5 | Python 3.10 | Giữ; ghi rõ trong getting-started | Tránh đổi hai thứ cùng lúc |
| 6 | Không có `frontend/` | Thêm; CI riêng | ADR-0010 |
| 7 | `src/crawler/` (Scrapy Tiki), DAG `tiki_crawl`, `scripts/crawl_tiki_policies.py`, model dbt `stg_products`/`stg_comments` dựa trên Tiki | **Gỡ** — đã xóa crawler, `Dockerfile.crawler`, script crawl chính sách (13/12/2026, PR riêng trước GĐ2); khối crawl chết trong DAG gỡ ở GĐ0. **Còn:** model dbt `stg_products`/`stg_comments` (thay khi làm data-foundation), dữ liệu Tiki trong lakehouse | ADR-0012 bỏ Tiki; nợ T7 |
| 8 | `pipelines/` chưa có nguồn Amazon/ViSpamReviews | Thêm `pipelines/ingest/{amazon,rees46,vispam}`, `pipelines/translate/` | data-foundation |

### 4.3 Thứ tự PR trong lát 0
1. GĐ0 REFACTOR_PLAN (dọn dẹp, sửa 2 bug đường dẫn, Makefile tối thiểu)
2. GĐ1 `ecom_common` (thêm module `auth` xác minh JWT — rỗng logic tới khi identity xong)
3. Gỡ Tiki + xóa `deploy_ec2.sh` (PR riêng, đã làm 13/12/2026), rồi GĐ2 big move
4. `ecom_events` skeleton → design doc `events-and-outbox`
5. `compose-and-gateway` → `identity-and-auth` → `llm-gateway` → `frontend-foundation`
6. GĐ3–GĐ4 (tách file lớn, uv workspace) chạy song song với 5 khi không chạm cùng file

## 5. ML/AI (lớp 3)
Không đổi mô hình. Kiểm: artifact recsys và PhoBERT vẫn được nạp đúng sau khi dời (smoke test `/ready`).

## 6. Vận hành (lớp 4)
- Mỗi PR: `docker compose config` cho mọi file, pytest, `scripts/check_docs.py`.
- Rollback: mỗi giai đoạn là một nhánh/PR riêng, revert được (REFACTOR_PLAN mục 9).
- **Không push thẳng `main`** — `main` tự deploy lên EC2 qua `docker_build.yml`. PR từng việc vào `dev`; `dev` → `main` khi muốn deploy.

## 7. Bảo mật và quyền riêng tư
Xóa `deploy_ec2.sh` loại bỏ việc copy `.env` qua SSH. Pre-commit đã có `gitleaks` và `detect-private-key` — giữ.

## 8. Phương án đã cân nhắc
- Repo riêng cho frontend: loại vì chia sẻ OpenAPI → client TS khó hơn (ADR-0010).
- Gộp compose ngay trong GĐ2: loại (xem 4.2 #1).

## 9. Câu hỏi mở
- Có giữ `k8s/` cũ (recsys, nlp có HPA theo metric tùy chỉnh) hay viết lại khi tới lát 5? Đề xuất: giữ, coi là tham khảo.

## 10. Nguồn
Code đã đọc: `pyproject.toml`, `.pre-commit-config.yaml`, `docker-compose.app.yml`, `scripts/deploy_ec2.sh`, `nginx/*.conf`, `k8s/recsys-api/*`. [LiteLLM — Load balancing](https://docs.litellm.ai/docs/proxy/load_balancing) 📗.
