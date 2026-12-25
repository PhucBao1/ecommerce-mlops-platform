# Runbook

> Trạng thái: Draft · Ngày: 12/12/2026 · Mỗi cảnh báo trong `slo/SLO.md` phải trỏ tới một mục ở đây.
> Mẫu mỗi mục: Triệu chứng → Kiểm tra → Xử lý → Hậu kiểm.

## RB-01 Checkout lỗi tăng
- **Triệu chứng:** cảnh báo burn rate SLO checkout.
- **Kiểm tra:** Grafana dashboard checkout (tỉ lệ lỗi theo bước saga); Jaeger lọc `service=cart-order status=error`; `payment-sim` có đang cấu hình tỉ lệ lỗi cao không.
- **Xử lý:** đặt lại cấu hình payment-sim; nếu DB `order_db` chậm → kiểm kết nối/khóa; rollback image gần nhất qua workflow deploy.
- **Hậu kiểm:** đơn treo `PENDING` > 15 phút → chạy job đối soát (nhả hàng, hủy).

## RB-02 Outbox tồn đọng
- **Triệu chứng:** số dòng `outbox` chưa gửi tăng; độ trễ > 5 s.
- **Kiểm tra:** relay còn chạy không; Kafka broker sống; Schema Registry trả lỗi tương thích?
- **Xử lý:** khởi động lại relay; nếu lỗi schema → sửa schema, không xóa dòng outbox.

## RB-03 Consumer lag / DLQ tăng
- **Kiểm tra:** Kafka UI consumer group lag; đọc mẫu message trong `.dlq`.
- **Xử lý:** sửa lỗi, phát lại từ DLQ bằng `tools/replay_dlq.py` (cần viết).

## RB-04 Chi phí LLM vượt ngân sách
- **Triệu chứng:** LiteLLM trả 422 `budget_exceeded`; agent báo bận.
- **Kiểm tra:** chi tiêu theo virtual key trên LiteLLM UI (`http://llm.localhost/ui`) hoặc metric `litellm_*` trên Prometheus; agent: metric `agent_turns_total{outcome="budget"}` (trần tháng ở gateway) và `agent_guardrail_total{reason="global_budget"}` (trần ngày của agent). Thông điệp lỗi gateway nói rõ key nào (`Budget has been exceeded! Key=agent-buyer ...`).
- **Xử lý:** chuyển alias `chat-default` sang model local/rẻ (`order` trong `deploy/llm-gateway/config*.yaml`, restart `llm-gateway`); không nâng ngân sách nếu chưa rõ nguyên nhân (vòng lặp tool?). Nâng ngân sách: sửa `LLM_BUDGET_AGENT_BUYER_USD` rồi chạy lại `llm-gateway-init` (idempotent). Ngân sách theo từng user vẫn do `cost_guard.py` của agent giữ (Redis), dùng chi phí do gateway tính.

## RB-05 Search chậm
- **Kiểm tra:** độ trễ phần BM25 vs vector; kích thước index; cache hit.
- **Xử lý:** giảm `k` ứng viên vector; làm ấm cache; scale replica.

## RB-06 GPU spot vLLM bị thu hồi
- **Xử lý:** gateway tự đưa replica lỗi vào cooldown và chuyển sang deployment `order` kế tiếp hoặc fallback (ADR-0007, design doc `llm-gateway`); không còn sửa IP trong nginx. Bật lại bằng Terraform phase2, cập nhật biến `VLLM_A_URL`/`VLLM_B_URL` từ `terraform output` rồi restart `llm-gateway`.

## RB-08 Đăng nhập lỗi / JWKS không lấy được
- **Triệu chứng:** 401 `INVALID_TOKEN` hàng loạt (thường do `iss`/`aud` không khớp) hoặc 503 "Không lấy được JWKS" (`ecom_common.auth` không gọi được IdP).
- **Kiểm tra:**
  - Keycloak healthy: `docker compose ... ps keycloak`; `curl http://auth.localhost/realms/ecom/.well-known/openid-configuration`.
  - Từ trong container, `auth.localhost` phải trỏ tới Traefik (alias trong `core.yml`). Kiểm bằng Python, **không** bằng curl (curl tự trỏ `*.localhost` về 127.0.0.1): `docker run --rm --network ecom python:3.10-slim python -c "import socket;print(socket.gethostbyname('auth.localhost'))"`.
  - `iss` trong token (giải mã phần giữa JWT) trùng `OIDC_ISSUER` của service; `aud` chứa `OIDC_AUDIENCE` của service.
  - Đồng hồ container lệch quá 30 s (`OIDC_LEEWAY_SECONDS`)?
- **Xử lý:** sửa `KC_HOSTNAME` / alias DNS / `OIDC_ISSUER`; JWKS tự tải lại khi gặp `kid` lạ, nếu vẫn lỗi thì khởi động lại service. Secret client trong `.env` chỉ được đọc lúc import realm lần đầu: đổi secret thì đổi trong admin console (`auth.localhost/admin`).

## RB-07 Pipeline dbt trễ
- **Kiểm tra:** Airflow DAG run; Great Expectations báo lỗi gì.
- **Xử lý:** chạy lại task; dữ liệu nguồn lỗi → đánh dấu ngày bị ảnh hưởng, không ghi đè Gold.

## RB-09 Trợ lý làm sai ý khách
- **Triệu chứng:** khách báo giỏ hoặc đơn đổi mà họ không yêu cầu; `agent_actions_total{status="EXECUTED"}` tăng bất thường.
- **Xử lý ngay:** đặt `AGENT_WRITE_TOOLS_ENABLED=false`, tạo lại container `agent-api`. Trợ lý chỉ còn tư vấn, thẻ đang chờ không duyệt được nữa.
- **Kiểm tra:** bảng `pending_actions` trong `agent_db` theo `conversation_id`: `tool`, `args`, `status`, ai quyết và lúc nào; đối chiếu event `agent.action.*`.
- **Hậu kiểm:** thêm ca này vào bộ an toàn của agent-eval trước khi bật lại.

## RB-10 Khách không nhận được thông báo
Cảnh báo: `AgentOrderNotificationSLO` (trên 10 giây), `AgentOrderNotificationSlow` (trên 60 giây), `NotificationWorkerDown`, `NotificationEmailFailed`.
1. `docker logs notification-worker`. Không chạy: `docker compose ... up -d notification-worker`; event còn trong Kafka nên thông báo được tạo bù (trong vòng 24 giờ).
2. Worker chạy mà không có thông báo: xem `order_db.outbox` còn dòng `published_at IS NULL` không. Còn thì lỗi ở `cart-order-worker` hoặc Kafka.
3. Có thông báo mà không có email: `SELECT status, last_error, count(*) FROM email_deliveries GROUP BY 1, 2;`. `SKIPPED` là email chưa xác minh. Sửa xong thì đặt `FAILED` về `PENDING`, `attempts = 0`.
4. Chưa sửa được trong 30 phút: tắt `AGENT_WRITE_TOOLS_ENABLED` để trợ lý không đặt đơn khi khách không được báo.

## RB-11 Trợ lý trả lời chậm hoặc lỗi
Cảnh báo: `AgentFirstTextSlow`, `AgentTurnErrorRateHigh`, `AgentAPIDown`.
1. Mức bình thường: chữ đầu tiên p50 khoảng 2 giây; câu so sánh khoảng 3–4 giây vì phải mở chi tiết sản phẩm ([số đo](launches/slice-2.md)).
2. Mở trace của lượt chậm trên Jaeger. Một lời gọi model lâu hơn 2 giây là do nhà cung cấp. Nhiều lời gọi `search_products` liên tiếp là model tìm lại vì kết quả kém: xem câu tìm và kết quả search. Tool bình thường mất dưới 200 ms.
3. `agent_turns_total{outcome="error"}` tăng: `docker logs agent-api | grep turn_failed`, rồi `docker logs llm-gateway`. Hết ngân sách thì theo RB-04.
4. Vừa đổi prompt: `docker exec agent-api python -m agent_api.prompt_registry rollback`, có hiệu lực trong 30 giây.

## RB-12 Sổ cái lệch
Cảnh báo: `LedgerMismatch`, `LedgerReconcileStale`. **Không sửa hay xóa bút toán** (DB cũng từ chối); sai thì ghi bút toán đảo.
1. Lấy mã đơn: `docker logs payment-worker | grep ledger_mismatch`. Trường `check` cho biết loại lệch.
2. `gateway_vs_payments`: tiền ở cổng khác với bảng `payments`, thường do mất IPN. So `payments` với `simulated_gateway` theo `provider_ref`.
3. `charge_vs_payments`: thiếu bút toán thu. Payment có từ trước lát 3 thì chạy `docker exec payment-sim python -m payment_sim.backfill_ledger`. Đơn mới mà thiếu là lỗi code.
4. `unbalanced` hoặc chỉ `gateway_balance` lệch: có người ghi thẳng vào DB. Tìm giao dịch lạ trong `ledger_transactions` trước khi làm gì khác.
5. Đối soát không chạy: `docker logs payment-worker | grep periodic_job_error`.

## RB-13 Gợi ý thuộc tính chậm hoặc job dừng
**Dấu hiệu:** người bán báo không có gợi ý; `enrichment_queue_oldest_seconds` trên 120; job `STOPPED_BUDGET` hoặc `FAILED`.
1. `docker logs enrichment-worker`. `enrichment_retry` lặp lại là gateway lỗi: xem RB-04, RB-11.
2. `enrichment_llm_errors_total{reason="budget"}` tăng: khóa `enrichment-jobs` hết ngân sách tháng. Gợi ý của người bán tự chạy lại khi có ngân sách; người bán vẫn điền tay được.
3. Job `STOPPED_BUDGET`: tạo job mới khi có ngân sách, job làm tiếp phần chưa trích. `FAILED`: cả một lô đều lỗi, sửa nguyên nhân rồi tạo lại.
4. Ghi nhầm giá trị vào catalog: dừng tự ghi (`auto_write=false`), người bán hoàn tác trong Lịch sử thay đổi. Sửa prompt hoặc khung xong phải chạy lại `make enrichment-eval` trước khi bật lại.
