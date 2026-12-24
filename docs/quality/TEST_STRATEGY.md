# Chiến lược kiểm thử (Test Strategy)

> Trạng thái: Draft · Ngày: 12/12/2026 · Hiện trạng: pytest + `conftest.py`; deps theo uv workspace (mỗi member một môi trường, `scripts/test_package.sh <member>`), CI `ci_python.yml` chạy matrix theo member bị ảnh hưởng.

## 1. Kim tự tháp
| Tầng | Công cụ | Phạm vi | Chạy khi |
|---|---|---|---|
| Unit | pytest, Vitest | Logic thuần: tính giá, máy trạng thái đơn, policy engine, hashing thí nghiệm | Mỗi commit |
| Contract | OpenAPI diff (`oasdiff`), Schema Registry compatibility check | Không phá API/event | Mỗi PR |
| Integration | pytest + Testcontainers (Postgres, Kafka, Redis) | Repository, outbox relay, consumer idempotent, saga các nhánh lỗi | Mỗi PR |
| E2E | Playwright | Luồng: tìm → giỏ → checkout; agent đề xuất → duyệt → giỏ | Trước merge vào main, hằng đêm |
| Load | k6 (`make loadtest`) | search, recommend, trang sản phẩm, checkout theo SLO | Trước khi chốt mỗi lát cắt |
| ML / data | Great Expectations, kiểm định offline (NDCG, Recall), eval agent | Dữ liệu và mô hình | Pipeline + `EVAL_PLAN.md` |
| Security | test từ THREAT_MODEL, gitleaks, `pip-audit`, `pnpm audit`; quét Trivy (IaC, Dockerfile, image) **đã có** trong `docker_build.yml` — mở rộng sang image mới | | Mỗi PR |

## 2. Các ca bắt buộc cho checkout (ADR-0009)
1. Thành công: đơn `CONFIRMED`, kho trừ, 1 event mỗi loại.
2. Hết hàng: `REJECTED`, không tạo thanh toán.
3. Thanh toán lỗi (payment-sim cấu hình lỗi 100%): kho được nhả, `CANCELLED`.
4. Gửi lại cùng `Idempotency-Key`: cùng kết quả, không tạo đơn thứ 2.
5. Event trùng: consumer xử lý 1 lần.
6. Relay chết giữa chừng rồi sống lại: event vẫn được gửi.
7. IPN thanh toán gửi trùng 2–3 lần (`SIM_DUPLICATE_IPN_RATE`): đơn xác nhận đúng một lần.
8. IPN bị mất (`SIM_DROP_IPN_RATE`): job hết hạn hỏi trạng thái cuối, đơn đã trả tiền không bị hủy.
9. 50 người cùng mua sản phẩm còn 10 cái: đúng 10 đơn `CONFIRMED`, tồn kho không âm.

## 3. Security tests
Mỗi mục C1–C10 (`THREAT_MODEL_checkout.md`) và A1–A11 (`THREAT_MODEL_agent.md`) có ít nhất một test; bảng ánh xạ test ↔ mã đe dọa đặt cuối file test.

## 4. Dữ liệu test
- Fixture nhỏ cố định (20 sản phẩm, 5 user) cho unit/integration.
- Dataset REES46 mẫu (1 ngày) cho E2E và load.

## 5. Ngưỡng
- Coverage dòng ≥ 70% cho service nghiệp vụ mới (không áp cho notebook/pipeline).
- E2E flaky > 2% → sửa hoặc cách ly trong 1 tuần.
