# Lộ trình (Roadmap)

> Trạng thái: Draft · Ngày: 12/12/2026
> Nguồn: ARCHITECTURE_V2 mục 22 (6 lát cắt), PRODUCT_RESEARCH mục lộ trình, REFACTOR_PLAN. Mỗi lát cắt kết thúc bằng `LAUNCH_CHECKLIST` và demo chạy được.

## Nguyên tắc
- Mỗi lát cắt đi từ giao diện tới dữ liệu và metric, không làm "hết backend rồi mới làm frontend".
- Lát cắt 0 là điều kiện cho mọi lát sau. Thứ tự 3 và 4 có thể đổi.

## Lát cắt 0 — Nền tảng
**PRD:** [slice-0](prd/slice-0.md)
Refactor theo REFACTOR_PLAN; `ecom_common`, `ecom_events`; Compose profile; Traefik; Keycloak + `identity`; LLM gateway; experiment service tối thiểu; khung Next.js monorepo; CI cho Python + frontend.
**Service:** identity, gateway (Traefik), llm-gateway. **Design doc:** `repo-restructure`, `compose-and-gateway`, `identity-and-auth`, `llm-gateway`, `frontend-foundation`, `events-and-outbox`.
**Xong khi:** đăng nhập được trên 3 app; một request đi qua Traefik → service → trace trên Jaeger.

## Lát cắt 1 — Mua hàng cơ bản
**PRD:** [slice-1](prd/slice-1.md)
Catalog (tập con tới 20.000 sản phẩm Amazon Reviews 2023, nội dung tiếng Anh, ADR-0012/0015; hành vi phiên REES46), search hybrid, giỏ, checkout saga, payment-sim, review, recsys đặt trên trang, tracking + experiment.
**Service:** catalog, search, cart-order, payment-sim, review, tracking-ingest, experiment, recommendation (thay recsys), nlp. **Design doc:** `data-foundation`, `catalog`, `search`, `checkout-saga`, `payment-sim`, `review`, `tracking-and-experiment`, `recsys-v2`, `storefront-ui`.
**Xong khi:** mua được một đơn từ tìm kiếm tới xác nhận; A/B ranker chạy có kiểm SRM.

## Lát cắt 2 — Agent mua sắm v2
**PRD:** [slice-2](prd/slice-2.md) · **Kết quả:** [slice-2](../operations/launches/slice-2.md)
Tool = API nghiệp vụ, token ủy quyền, 4 chế độ, mandate, thẻ duyệt; eval pass^k; stream protocol mới.
**Service:** agent (buyer), notification (đơn hàng, đề xuất chờ duyệt). **Design doc:** `agent-v2`, `delegation-and-mandates`, `agent-eval`, `notification`.
**Xong khi:** agent hoàn thành tác vụ mua có duyệt; pass^k được báo cáo.

## Lát cắt 3 — Seller Center
**PRD:** [slice-3](prd/slice-3.md)
Sổ cái tiền, trả tiền người bán, đổi trả; quản lý sản phẩm/tồn kho, enrichment, forecast + uplift (đề xuất khuyến mãi), agent người bán.
**Service:** enrichment, forecast, agent (seller); mở rộng payment-sim, cart-order. **Design doc:** `ledger-and-payout`, `returns`, `seller-center`, `catalog-enrichment`, `demand-forecast`, `promotion-uplift`.

## Lát cắt 4 — Ops Console
**PRD:** [slice-4](prd/slice-4.md)
Kiểm duyệt, fraud (review giả, đơn bất thường), trang thí nghiệm, data agent.
**Service:** fraud, agent (data). **Design doc:** `ops-console`, `fraud-detection`, `data-agent`.

## Lát cắt 5 — Mở rộng
**PRD:** [slice-5](prd/slice-5.md)
k3s, sandbox thanh toán, model nền tảng cho recsys, MCP/API cho agent bên ngoài theo giao thức agentic commerce (ACP/AP2/UCP).
**Design doc:** `k8s-migration`, `payment-sandbox`, `external-agent-api`.

## Bảng phủ service (dùng cho kiểm tra tự động)
| Service | Lát cắt | Design doc |
|---|---|---|
| identity | 0 | identity-and-auth |
| llm-gateway | 0 | llm-gateway |
| catalog | 1 | catalog |
| search | 1 | search |
| cart-order | 1 | checkout-saga |
| payment-sim | 1 | payment-sim |
| review | 1 | review |
| notification | 2 | notification |
| experiment | 1 (tối thiểu ở 0) | tracking-and-experiment |
| tracking-ingest | 1 | tracking-and-experiment |
| recommendation | 1 | recsys-v2 |
| nlp | 1 | review |
| agent | 2 | agent-v2 |
| enrichment | 3 | catalog-enrichment |
| forecast | 3 | demand-forecast |
| fraud | 4 | fraud-detection |
| mcp-gateway | 5 | external-agent-api |
