# Kiến trúc tổng thể v2 — ecommerce-mlops-platform

> Ngày lập: 12/12/2026 · Trạng thái: **Bản nháp để duyệt** · Cập nhật đợt 1: thêm mục 21–24, đồng bộ tên event/service với EVENT_GUIDELINES, TRACKING_PLAN, ROADMAP
> Đi kèm: `REFACTOR_PLAN.md` (cấu trúc code), `PROBLEM_FRAMING.md`, `PRODUCT_RESEARCH.md`, `PRODUCT_RESEARCH_2.md` (sản phẩm).
> Tài liệu này là **bản đồ**: các mảng ghép với nhau thế nào, ranh giới service, chuẩn chung. Chi tiết từng tính năng nằm ở các design doc sau (`docs/design/*`).
> Mã `[A#]` bấm được, dẫn tới nguồn kỹ thuật đã đọc. Những đề xuất **không có mã nguồn** là ý kiến của tôi dựa trên hiểu biết chung, liệt kê lại ở mục 25.

---

## Mục lục
0. [Phạm vi và quyết định đã chốt](#0-phạm-vi-và-quyết-định-đã-chốt)
1. [Hiện trạng (đã đọc code)](#1-hiện-trạng-đã-đọc-code)
2. [Bản đồ sản phẩm × các mảng kỹ thuật](#2-bản-đồ-sản-phẩm--các-mảng-kỹ-thuật)
3. [Kiến trúc logic](#3-kiến-trúc-logic)
4. [Danh mục service](#4-danh-mục-service)
5. [Dữ liệu: ai sở hữu gì, lưu ở đâu](#5-dữ-liệu-ai-sở-hữu-gì-lưu-ở-đâu)
6. [Giao tiếp giữa service](#6-giao-tiếp-giữa-service)
7. [Luồng checkout (saga)](#7-luồng-checkout-saga)
8. [Agent trong kiến trúc mới](#8-agent-trong-kiến-trúc-mới)
9. [LLM gateway](#9-llm-gateway)
10. [Định danh, phân quyền, bảo mật](#10-định-danh-phân-quyền-bảo-mật)
11. [Tracking plan & product analytics](#11-tracking-plan--product-analytics)
12. [Experiment service](#12-experiment-service)
13. [Nền dữ liệu: dữ liệu thật thay giả lập](#13-nền-dữ-liệu-dữ-liệu-thật-thay-giả-lập)
14. [Frontend](#14-frontend)
15. [UI/UX](#15-uiux)
16. [Hạ tầng: Compose trước, k8s sau](#16-hạ-tầng-compose-trước-k8s-sau)
17. [Quan sát & vận hành (SRE)](#17-quan-sát--vận-hành-sre)
18. [Chiến lược kiểm thử](#18-chiến-lược-kiểm-thử)
19. [Cấu trúc repo (cập nhật REFACTOR_PLAN)](#19-cấu-trúc-repo-cập-nhật-refactor_plan)
20. [Lộ trình theo lát cắt dọc](#20-lộ-trình-theo-lát-cắt-dọc)
21. [Quyết định kiến trúc (ADR)](#21-quyết-định-kiến-trúc-adr)
22. [Sơ đồ C4](#22-sơ-đồ-c4)
23. [Yêu cầu chất lượng](#23-yêu-cầu-chất-lượng)
24. [Rủi ro và nợ kỹ thuật](#24-rủi-ro-và-nợ-kỹ-thuật)
25. [Giới hạn của tài liệu](#25-giới-hạn-của-tài-liệu)
26. [Nguồn](#26-nguồn)
---

## 0. Phạm vi và quyết định đã chốt

**Phạm vi:** web app thật cho cả 3 mặt tiền của sàn (người mua, người bán, vận hành), đủ các mảng: backend, frontend, UI/UX, ML/dữ liệu, hạ tầng, nghiệp vụ thương mại cốt lõi, bảo mật, kiểm thử, product analytics, tài liệu sản phẩm, vận hành.

| Quyết định | Lựa chọn |
|---|---|
| Frontend | **Next.js + TypeScript** |
| Service nghiệp vụ mới | **Python FastAPI** (đồng nhất với code hiện có) |
| Hạ tầng | **Docker Compose trước, thiết kế sẵn để chuyển k8s sau** |
| Thanh toán | **Giả lập trước** (cùng interface), cắm sandbox VNPay/MoMo sau |
| LLM | Gọi API để thử, chuyển sang model local khi đã có số đo (đã thống nhất trước đó) |

**Nguyên tắc kiến trúc**
1. **Ít service nhất có thể** cho một người làm: gộp những gì không có lý do tách (xem mục 4).
2. **Mỗi service sở hữu dữ liệu của mình**; service khác lấy qua API hoặc event, không đọc thẳng bảng của nhau.
3. **Mọi hành động có tác dụng thật đi qua cùng một API nghiệp vụ**, dù người bấm là người dùng, agent của sàn hay agent bên ngoài. Agent không có "cửa sau".
4. **Đo được từ ngày đầu:** tracking event, trace, metric được thiết kế cùng tính năng, không bổ sung sau.
5. **Chạy được một lệnh trên máy cá nhân**; cloud chỉ bật khi cần.

---

## 1. Hiện trạng (đã đọc code)

Tôi đã đọc các file chính của `agent_api`, `recsys_api`, `streaming`, các file compose, `.env.example`, Feast, dbt, Terraform, Streamlit. Những điểm ảnh hưởng tới kiến trúc mới:

| # | Hiện trạng | Bằng chứng trong code | Hệ quả cho v2 |
|---|---|---|---|
| 1 | **Không có xác thực người dùng.** `customer_id` do client gửi trong body; chỉ có `ADMIN_API_KEY` cho route admin và rate limit theo IP | `agent_api/main.py` (`ChatRequest.customer_id`), `agent_api/security.py` | Bắt buộc có identity service trước khi agent được hành động (mục 10) |
| 2 | **Catalog cho agent đọc từ file parquet** (`item_lookup.parquet`), không có nguồn dữ liệu sản phẩm chính thức | `agent_api/rag.py` (`_DEFAULT_DATA_PATH`) | Cần catalog service làm nguồn sự thật (mục 4) |
| 3 | **Chưa có giỏ hàng, đơn hàng, tồn kho, thanh toán** | không có service/route nào | Commerce core là phần mới lớn nhất |
| 4 | **Hành vi người dùng giả lập**: 2.000 sản phẩm, 5.000 user, 15.000 tương tác | `scripts/generate_fake_data.py` | Thay bằng REES46 (backfill + simulator, mục 13) |
| 5 | LLM có 3 backend (Anthropic, vLLM, Ollama) qua LangChain; `litellm` chỉ dùng để **tính chi phí**; giới hạn ngân sách tự viết | `agent_api/graph.py` (`_get_chat_model`), `agent_api/cost_guard.py` | Gom vào LLM gateway (mục 9) |
| 6 | **A/B cứng trong code**: md5(customer_id) % 100 < 10 → nhóm thí nghiệm | `recsys_api/main.py` (`_get_experiment_group`) | Thay bằng experiment service (mục 12) |
| 7 | Redis dùng chung, tách mục đích bằng **số db 0–3** (cache, Feast, memory, rate limit) | `memory.py` (db=2), `security.py` (db=3) | Giữ cho dev; ghi rõ bảng phân bổ; k8s sau nên tách instance (mục 5) |
| 8 | 3 topic Kafka có schema Avro: `new_reviews`, `recsys_predictions`, `agent_feedback` | `streaming/schemas/*.avsc` | Mở rộng thành chuẩn event chung (mục 6) |
| 9 | Có MCP server cho recsys | `recsys_api/mcp_server.py` | Nền cho API agent bên ngoài (mục 8) |
| 10 | **Xung đột cổng**: Metabase và Grafana đều map `3000:3000` | `docker-compose.infra.yml`, `docker-compose.monitor.yml` | Sửa khi gộp compose; Next.js dev cũng mặc định 3000 |
| 11 | Có 3–4 Postgres rời (catalog Iceberg, MLflow, Airflow, RDS) | các file compose, `terraform/phase1/rds.tf` | Quy hoạch lại (mục 5) |
| 12 | Frontend duy nhất là Streamlit 4 tab (shop, sentiment, agent, health) | `streamlit_app/app.py` | Giữ làm công cụ nội bộ, thay bằng Next.js (mục 14) |

---

## 2. Bản đồ sản phẩm × các mảng kỹ thuật

| Mặt tiền | Tính năng chính | Backend / service | ML / AI | Frontend app |
|---|---|---|---|---|
| **Người mua** | Duyệt, tìm kiếm, trang sản phẩm, gợi ý, giỏ hàng, checkout, đơn hàng, đổi trả, agent mua sắm | catalog, search, cart-order, payment-sim, review, identity | recsys, search ranking, agent, sentiment | `storefront` |
| **Người bán** | Quản lý sản phẩm, tồn kho, đơn hàng, dự báo, khuyến mãi, seller agent | catalog, inventory (trong cart-order), promotion | forecast, uplift, catalog enrichment, seller agent | `seller` |
| **Vận hành** | Kiểm duyệt review, hàng đợi gian lận, thí nghiệm, data agent, quản trị | review, experiment, identity | fraud, data agent, LLM-judge | `ops` |

Các mảng **xuyên suốt** (không thuộc riêng mặt tiền nào): LLM gateway, event bus, tracking, experiment, identity, observability, data platform.

---

## 3. Kiến trúc logic

```mermaid
flowchart TB
  subgraph FE["Frontend (Next.js monorepo)"]
    SF[storefront]
    SE[seller]
    OP[ops]
  end

  GW[Reverse proxy / API gateway<br/>routing, TLS, rate limit]
  IDP[Identity provider<br/>OIDC, roles]

  subgraph DOMAIN["Commerce core (FastAPI)"]
    CAT[catalog]
    SRCH[search]
    ORD[cart-order<br/>cart, order, inventory, saga]
    PAY[payment-sim]
    REV[review]
    NOTI[notification]
  end

  subgraph AI["Intelligence (FastAPI)"]
    REC[recsys]
    AGT[agent<br/>buyer / seller / data]
    NLP[nlp sentiment]
    FC[forecast & uplift]
    FR[fraud]
    ENR[catalog enrichment jobs]
  end

  subgraph PLAT["Platform"]
    LLMGW[LLM gateway]
    BUS[(Kafka + Schema Registry)]
    EXP[experiment]
    TRK[tracking-ingest]
    FS[(Feast + Redis)]
  end

  subgraph DATA["Data platform"]
    ICE[(Iceberg on MinIO/S3)]
    SPK[Spark]
    DBT[dbt]
    AF[Airflow]
    MLF[MLflow]
  end

  OBS[Observability<br/>OTel, Prometheus, Grafana, Jaeger]

  SF & SE & OP --> GW --> DOMAIN & AI
  FE -. login .-> IDP
  GW -. verify token .-> IDP
  AGT --> LLMGW
  AGT -->|tool calls với token được ủy quyền| DOMAIN
  AGT --> REC & SRCH
  DOMAIN -->|outbox → events| BUS
  TRK --> BUS
  BUS --> NLP & FR & REC & NOTI
  BUS --> ICE
  AF --> SPK & DBT --> ICE
  REC & FC & FR --> FS
  EXP --> REC & SRCH & AGT
  DOMAIN & AI & PLAT -.-> OBS
```

**Đọc sơ đồ:** frontend chỉ nói chuyện qua gateway; service nghiệp vụ là nguồn sự thật và phát event qua outbox; các service AI đọc event và feature, ghi kết quả về qua API hoặc feature store; agent không truy cập DB trực tiếp mà gọi API nghiệp vụ như một người dùng có ủy quyền.

---

## 4. Danh mục service

Gộp tối đa để một người vận hành được. **Phase** = lát cắt dọc ở mục 20.

| Service | Trách nhiệm | Sở hữu dữ liệu | Event phát ra | Phase | Ghi chú |
|---|---|---|---|---|---|
| **identity** | Đăng nhập, user, vai trò, token ủy quyền cho agent, mandate | users, roles, delegations, mandates | `identity.user.registered.v1`, `identity.user.deleted.v1` | 0 | Có thể là IdP có sẵn + service mỏng (mục 10) |
| **catalog** | Sản phẩm, biến thể, danh mục, thuộc tính, người bán | products, variants, categories, attributes, sellers | `catalog.product.upserted.v1` | 1 | Nạp từ tập con Amazon Reviews 2023 đã dịch ([ADR-0012](adr/0012-data-sources-amazon-rees46-vispam.md)); thay parquet của agent |
| **search** | Tìm kiếm hybrid, hiểu truy vấn | index (Postgres FTS + pgvector) | `search.query.served.v1` | 1 | Theo PRODUCT_RESEARCH mục 3 |
| **cart-order** | Giỏ hàng, đơn hàng, **tồn kho**, điều phối saga checkout, đổi trả | carts, orders, order_items, stock, reservations, outbox | `order.*`, `inventory.*` | 1 | Gộp tồn kho vào đây để saga đơn giản; tách sau nếu cần |
| **payment-sim** | Thanh toán giả lập, cùng interface với cổng thật | payments, outbox | `payment.*` | 1 | Interface `PaymentProvider` để cắm VNPay/MoMo sandbox |
| **review** | Review, rating, kiểm duyệt | reviews, moderation_queue | `review.review.submitted.v1`, `review.review.moderated.v1` | 1 | Thay producer hiện tại |
| **notification** | Email/push/in-app cho đơn hàng, đề xuất agent chờ duyệt | notifications | — | 2 | Dev: in-app + log thay email thật |
| **recommendation** | Gợi ý ở trang chủ, trang sản phẩm, giỏ | items, stock, activity; model artifacts | `recsys.recommendation.served.v1` | 1 | Thay `recsys` ([ADR-0017](adr/0017-recommendation-service.md)) |
| **recsys** | `/recommend` cũ cho Streamlit và agent cũ | model artifacts | — | 1 | Không sửa thêm; gỡ cuối lát 2 |
| **agent** | Agent người mua, người bán, data agent | conversations, pending_actions, memory | `agent.action.*`, `agent.feedback.given.v1` | 2–4 | Mục 8 |
| **nlp** | Sentiment PhoBERT cho review tiếng Việt (giữ), phân loại spam tiếng Việt (ViSpamReviews, lát 4); review tiếng Anh dùng mô hình riêng | — | — | — | Được consumer gọi |
| **enrichment** | Sinh mô tả, trích thuộc tính sản phẩm bằng LLM + kiểm tra chất lượng | enrichment_jobs, suggestions | — | 3 | Batch qua LLM gateway; người bán duyệt (PRFAQ_seller) |
| **forecast** | Dự báo nhu cầu, uplift | forecasts, uplift_models | — | 3 | Batch + API đọc — [demand-forecast](../design/demand-forecast.md), [promotion-uplift](../design/promotion-uplift.md) |
| **mcp-gateway** | MCP server (HTTP, OAuth) cho agent bên ngoài | — | — | 5 | Mở rộng `mcp_server.py` — [external-agent-api](../design/external-agent-api.md) |
| **fraud** | Chấm điểm rủi ro review/đơn | risk_scores | `fraud.risk.flagged.v1` | 4 | Đọc event review/order |
| **experiment** | Gán nhóm, log exposure, phân tích, SRM | experiments, assignments | `experiment.exposure.logged.v1` | 1 (tối thiểu ở 0) | Mục 12 |
| **tracking-ingest** | Nhận event từ frontend, kiểm schema, đẩy Kafka | — | `track.*` | 1 | Mục 11 |
| **LLM gateway** | Cổng chung tới mọi LLM | keys, spend | — | 0 | Mục 9 |

**Không tách thành service riêng (cố ý):** tồn kho (nằm trong cart-order), khuyến mãi (bắt đầu trong cart-order dưới dạng mã giảm giá đơn giản), BFF (dùng route handler của Next.js, mục 14).

---

## 5. Dữ liệu: ai sở hữu gì, lưu ở đâu

| Kho | Dùng cho | Quy ước |
|---|---|---|
| **Postgres (OLTP)** | Dữ liệu nghiệp vụ của từng service | Dev: **một instance, mỗi service một database riêng** (`catalog_db`, `order_db`…) và user riêng chỉ có quyền trên DB của mình. Production/k8s: có thể tách instance cho cart-order + payment |
| **pgvector** (trong Postgres của search) | Embedding sản phẩm cho tìm kiếm hybrid | Theo cách Instacart dùng tồn kho làm bộ lọc trước (PRODUCT_RESEARCH mục 3) |
| **Redis** | Cache, Feast online store, rate limit, phiên, memory agent | Giữ bảng phân bổ db hiện có (0 cache, 1 Feast, 2 memory, 3 rate limit), thêm tiền tố key theo service; khi lên k8s tách Feast ra instance riêng |
| **Kafka + Schema Registry** | Event giữa service, tracking | Mục 6 |
| **Iceberg (MinIO/S3)** | Kho phân tích, lịch sử, training | Giữ pipeline Bronze → Silver → Gold hiện có; thêm nguồn từ event nghiệp vụ |
| **Qdrant / FAISS** | Vector cho recsys và RAG | Giữ như hiện tại; RAG có thể chuyển sang pgvector để bớt một hệ, quyết định ở design doc agent |
| **MLflow** | Model registry, run | Giữ |

**Quy hoạch Postgres (sửa điểm #11 ở mục 1):** một Postgres "app" cho các service mới; giữ Postgres riêng cho Iceberg catalog, MLflow, Airflow vì vòng đời khác nhau. Trên AWS: RDS hiện có tiếp tục cho Iceberg catalog.

---

## 6. Giao tiếp giữa service

### 6.1 Đồng bộ (request/response)
- **REST + OpenAPI** cho mọi service FastAPI. File OpenAPI sinh tự động là **hợp đồng**: frontend sinh client TypeScript từ đây, contract test chạy trên đây (mục 18).
- Phiên bản trong đường dẫn: `/v1/...`.
- **Idempotency key** cho mọi `POST` tạo hoặc đổi thứ liên quan tới tiền/hàng (tạo đơn, thanh toán, hoàn tiền, trừ kho). Cách làm theo Stripe: client sinh khóa ngẫu nhiên (UUID v4), server lưu mã trạng thái và body của lần gọi đầu, lần gọi lại cùng khóa trả về đúng kết quả cũ; tham số khác với lần đầu thì báo lỗi; Stripe xóa khóa sau khoảng 24 giờ [A4](https://docs.stripe.com/api/idempotent_requests). Đặc biệt quan trọng khi **agent** tự retry.

### 6.2 Bất đồng bộ (event)
- **Kafka + Avro + Schema Registry** (đã có sẵn trong compose).
- Tên topic: `<domain>.<entity>.<event>.v<n>`, ví dụ `order.order.placed.v1`, `track.product.viewed.v1`.
- **Envelope chung** cho mọi event:

| Trường | Ý nghĩa |
|---|---|
| `event_id` | UUID, dùng để consumer khử trùng |
| `event_type`, `schema_version` | Tên và phiên bản |
| `occurred_at` | Thời điểm xảy ra (UTC) |
| `producer` | Service phát |
| `trace_id` | Nối với trace OpenTelemetry |
| `actor` | `{type: user/agent/system, id, on_behalf_of}` — phân biệt người bấm và agent bấm hộ |
| `user_id`, `session_id` | Khi có |
| `experiment_assignments` | Danh sách thí nghiệm user đang ở trong (mục 12) |
| `payload` | Nội dung theo schema của event |

- **Transactional outbox** cho cart-order, payment-sim, review, catalog: ghi event vào bảng outbox **trong cùng transaction** với thay đổi nghiệp vụ, một relay riêng đẩy lên Kafka. Event được gửi khi và chỉ khi transaction commit, nhưng relay có thể gửi trùng nên **consumer phải idempotent** (lưu `event_id` đã xử lý) [A2](https://microservices.io/patterns/data/transactional-outbox.html). Relay: bắt đầu bằng **polling publisher** (đơn giản); chuyển sang đọc transaction log (CDC) nếu cần [A2](https://microservices.io/patterns/data/transactional-outbox.html).
- **Ba topic hiện có** được chuyển dần sang envelope mới (giữ topic cũ trong giai đoạn chuyển tiếp).

---

## 7. Luồng checkout (saga)

Checkout chạm vào nhiều service (đơn, kho, thanh toán) nên không thể dùng một transaction ACID; dùng **saga**: chuỗi transaction cục bộ, bước nào thất bại thì chạy **transaction bù** để hoàn tác các bước đã xong, vì saga không tự rollback [A3](https://microservices.io/patterns/data/saga.html). Chọn **orchestration** (cart-order làm bộ điều phối) thay vì choreography vì dễ theo dõi và debug cho một người làm [A3](https://microservices.io/patterns/data/saga.html).

```mermaid
sequenceDiagram
  autonumber
  participant U as Người mua / Agent
  participant O as cart-order (orchestrator)
  participant I as inventory (trong cart-order)
  participant P as payment-sim
  U->>O: POST /v1/checkout (Idempotency-Key)
  O->>O: Tạo order PENDING + outbox(order.placed)
  O->>I: Giữ hàng (reservation, TTL 15 phút)
  alt Hết hàng
    I-->>O: fail
    O->>O: order REJECTED + outbox(order.rejected)
  else Giữ được
    O->>P: Tạo payment (Idempotency-Key)
    alt Thanh toán lỗi / bị từ chối
      P-->>O: failed
      O->>I: Bù: nhả hàng
      O->>O: order CANCELLED + outbox
    else Thành công
      P-->>O: succeeded (+ outbox payment.succeeded)
      O->>I: Xác nhận trừ kho
      O->>O: order CONFIRMED + outbox(order.confirmed)
    end
  end
  O-->>U: trạng thái đơn
```

**Lưu ý thiết kế (chi tiết ở design doc commerce core):**
- Saga thiếu tính cô lập: hai saga chạy song song có thể gây bất thường dữ liệu, cần biện pháp riêng [A3](https://microservices.io/patterns/data/saga.html) (ví dụ: reservation có TTL, trạng thái "đang xử lý", khóa lạc quan theo version).
- Payment-sim cho phép cấu hình tỉ lệ thất bại và độ trễ để test luồng bù.
- Thanh toán khi nhận hàng (COD) là một `PaymentProvider` khác, phù hợp thị trường Việt Nam (chi tiết để sau).

---

## 8. Agent trong kiến trúc mới

Tổng hợp từ PRODUCT_RESEARCH mục 8 và PRODUCT_RESEARCH_2 mục 9–11.

| Thành phần | Thiết kế |
|---|---|
| **Một agent service, nhiều "persona"** | Người mua, người bán, data agent dùng chung hạ tầng (graph runtime, LLM gateway, memory, tracing), khác nhau ở bộ tool + chính sách |
| **Tool = API nghiệp vụ** | Mọi tool ghi (thêm giỏ, tạo checkout, hủy đơn, đổi trả, giảm giá…) gọi API của service nghiệp vụ, không có đường riêng |
| **Token ủy quyền** | Agent đổi token của user lấy token **phạm vi hẹp** qua token exchange chuẩn của Keycloak (ví dụ `cart:write`, `order:read`, `checkout:request`), audience một service, hết hạn cùng token user; chế độ và hạn mức tra ở `identity`; API kiểm tra **ở phía server** — chi tiết [identity-and-auth](../design/identity-and-auth.md) |
| **4 chế độ ủy quyền** | Tư vấn → Thực hiện → Chọn hộ → Mua trong giới hạn (PRODUCT_RESEARCH_2 mục 11.1); chế độ là thuộc tính của delegation trong identity |
| **Bản ghi duyệt (mandate)** | Theo AP2 v0.2 (Checkout Mandate dạng mở/đóng): mandate **mở** = ràng buộc user duyệt trước (hạn mức, danh mục, hạn dùng, dùng một lần); mandate **đóng** = đúng giỏ + giá; mọi đơn do agent tạo gắn với một mandate đóng; lưu ở `identity`, có log kiểm toán — [delegation-and-mandates](../design/delegation-and-mandates.md) |
| **Duyệt trên giao diện** | Stream của AI SDK có sẵn loại part `tool-approval-request` / `tool-approval-response` [A5](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) → frontend hiện thẻ "Duyệt/Từ chối" trước khi tool ghi chạy |
| **Graph runtime** | Giữ LangGraph + Router hiện có, tách file theo REFACTOR_PLAN GĐ 3 |
| **Đánh giá** | Môi trường kiểu τ-bench trên chính commerce core (DB thật của dev, user giả lập), đo pass^k |
| **Agent bên ngoài** | Mở rộng `mcp_server.py` thành MCP server cho catalog/cart/checkout, dùng cùng token ủy quyền và mandate (lát cắt 5) |

---

## 9. LLM gateway

**Vấn đề hiện tại:** mỗi service tự chọn backend (Anthropic / vLLM / Ollama), tự tính chi phí, tự đặt ngân sách. Kế hoạch "API trước, local sau" cần **một chỗ** để đổi.

**Đề xuất: dùng LiteLLM Proxy làm gateway** (repo đã dùng thư viện `litellm`).
Theo trang tổng quan của LiteLLM [A1](https://docs.litellm.ai/docs/simple_proxy):
- Một endpoint tương thích OpenAI cho hơn 100 nhà cung cấp; client chỉ đổi base URL và key.
- Mỗi user/team/dự án có **virtual key** riêng với model, ngân sách, rate limit riêng; ghi chi phí từng request theo key/team/user/tag.
- Cân bằng tải, **fallback**, retry giữa các deployment khi một nhà cung cấp lỗi.
- Guardrail (lọc nội dung, che PII); log ra Langfuse, OpenTelemetry, Prometheus…
- Cần Postgres; giấy phép MIT, nhưng một số tính năng (SSO, audit log, quản lý nhiều team…) nằm trong gói Enterprise — trang không nói rõ tính năng nào miễn phí [A1](https://docs.litellm.ai/docs/simple_proxy).

**Cách dùng trong dự án:**
| Việc | Chi tiết |
|---|---|
| Virtual key theo service | `agent-buyer`, `agent-seller`, `data-agent`, `enrichment-jobs`, `eval` — mỗi key một ngân sách |
| Alias model | Code gọi tên logic (`chat-default`, `chat-cheap`, `judge`), gateway map sang model thật → đổi API ↔ local không sửa code |
| Fallback | `chat-default`: API → vLLM local → Ollama |
| Chi phí | Bỏ dần `cost_guard.py` tự viết, dùng ngân sách của gateway; giữ metric Prometheus |
| Cache | Giữ **semantic cache** ở agent (đã có); trang tổng quan không xác nhận gateway có cache ngữ nghĩa [A1](https://docs.litellm.ai/docs/simple_proxy) |
| Kiểm chứng trước | Đọc tài liệu cấu hình chi tiết (fallback, budget reset) và xác nhận tính năng cần dùng không thuộc gói Enterprise — **việc đầu tiên của design doc LLM gateway** |

---

## 10. Định danh, phân quyền, bảo mật

| Chủ đề | Đề xuất |
|---|---|
| **Identity provider** | Keycloak (đề xuất ở [ADR-0005](adr/0005-identity-provider-keycloak.md)); Next.js đăng nhập qua OIDC; FastAPI xác minh JWT bằng JWKS |
| **Vai trò** | `buyer`, `seller` (gắn `seller_id`), `ops`, `admin`; service account cho từng service |
| **Bỏ `customer_id` trong body** | Lấy user từ token. Đây là lỗ hổng lớn nhất hiện tại (mục 1, #1) |
| **Token cho agent** | Token phạm vi hẹp (token exchange) + bản ghi ủy quyền ở `identity` (chế độ, hạn mức, hạn dùng) — mục 8, [identity-and-auth](../design/identity-and-auth.md) |
| **Bảo mật LLM** | Guardrail regex hiện có chỉ là lớp đầu. Bổ sung: kiểm quyền tool ở server, mandate cho hành động ghi, giới hạn số tiền/số lần, log mọi tool call, không đưa secret/PII không cần thiết vào prompt |
| **Secret** | Dev: `.env` không commit; AWS: Secrets Manager (Terraform đã có `secrets.tf`) |
| **OWASP cơ bản** | Validate input bằng Pydantic, CORS chặt, CSRF cho form Next.js, rate limit ở gateway |
| **Dữ liệu cá nhân** | Tối thiểu hóa, cho người dùng xem/xóa memory của agent; theo Luật 91/2025/QH15 — xem [DATA_PRIVACY.md](../security/DATA_PRIVACY.md) |
| **Threat model** | [THREAT_MODEL_checkout.md](../security/THREAT_MODEL_checkout.md), [THREAT_MODEL_agent.md](../security/THREAT_MODEL_agent.md) |

---

## 11. Tracking plan & product analytics

Mọi metric ở PRODUCT_RESEARCH_2 phụ thuộc vào event được ghi đúng.

- **Nguồn event:** frontend (hành vi), service nghiệp vụ (nguồn sự thật: đơn, thanh toán), service AI (gợi ý được phục vụ, hành động agent).
- **Đường đi:** frontend → `tracking-ingest` (kiểm schema, gắn `session_id`, `experiment_assignments`) → Kafka `track.*` → Iceberg → dbt.
- **Bộ event tối thiểu (lát cắt 1):** danh mục đầy đủ, tên chuẩn và thuộc tính ở [TRACKING_PLAN.md](../product/TRACKING_PLAN.md) (nguồn sự thật). Tóm tắt:

| Nhóm | Event |
|---|---|
| Trang, tìm kiếm | `track.page.viewed.v1`, `track.search.submitted.v1`, `track.search_result.clicked.v1` |
| Gợi ý, sản phẩm | `track.recommendation.impressed.v1`, `track.recommendation.clicked.v1`, `track.product.viewed.v1` |
| Giỏ, checkout | `track.cart_item.added.v1`, `track.cart_item.removed.v1`, `track.checkout.started.v1` |
| Từ server (nguồn chính cho doanh thu) | `order.order.confirmed.v1` |
| Agent | `agent.action.proposed.v1`, `agent.action.approved.v1`, `agent.action.rejected.v1` |

- Tên event, thuộc tính, chủ sở hữu ghi ở `docs/product/TRACKING_PLAN.md`; schema Avro sinh từ đó.

---

## 12. Experiment service

Thay A/B cứng trong `recsys_api` (mục 1, #6). Thiết kế theo PRODUCT_RESEARCH_2 mục 6.

| Chức năng | Cách làm |
|---|---|
| Khai báo | File YAML/bảng: giả thuyết, đơn vị chia (user/session/khu vực-thời gian), tỉ lệ, metric theo vai trò, **quy tắc ship** |
| Gán nhóm | Hash có **salt riêng cho từng thí nghiệm** (tránh mọi thí nghiệm dùng chung một cách chia như md5 hiện tại) |
| Exposure | Log khi user thực sự thấy biến thể (`experiment.exposure.logged.v1`) |
| Phân tích | Job đọc Iceberg: SRM trước, rồi metric theo quy tắc; báo cáo tử số/mẫu số |
| Interleaving | Thư viện dùng chung cho search/recsys (mô phỏng trên REES46 trước) |
| Feature flag | Dùng chung cơ chế gán nhóm cho bật/tắt tính năng và rollout dần |

---

## 13. Nền dữ liệu: dữ liệu thật thay giả lập

| Nguồn | Vai trò | Cách nạp |
|---|---|---|
| **Amazon Reviews 2023** (3 danh mục: Electronics, Cell_Phones_and_Accessories, Home_and_Kitchen) | Tầng dữ liệu đầy đủ cho ML (review, tương tác, metadata); **tập con 20.000 sản phẩm** (nội dung tiếng Anh, ADR-0015) cho storefront/search/agent | Batch → Iceberg; tập con → catalog + review service |
| **ViSpamReviews** | Review tiếng Việt thật có nhãn spam | Batch → Iceberg; huấn luyện/đánh giá fraud và mô hình tiếng Việt |
| **REES46** (~285 triệu event) | Hành vi xem/giỏ/mua | Ánh xạ sang tập con 20.000 sản phẩm (theo danh mục + phân vị giá), rồi hai đường: **backfill** lịch sử thẳng vào Iceberg (không qua Kafka) và **simulator** gọi API thật với tốc độ cấu hình được → event sống đi qua tracking-ingest và saga — [data-foundation](../design/data-foundation.md) |

**Đã quyết (13/12/2026):** bỏ Tiki, dùng ba tầng dữ liệu — [ADR-0012](adr/0012-data-sources-amazon-rees46-vispam.md), chi tiết [data-foundation](../design/data-foundation.md). REES46 chỉ còn lo hành vi theo phiên, ánh xạ nhiều-một sang tập con (ghi rõ giới hạn).

---

## 14. Frontend

### 14.1 Cấu trúc
```txt
frontend/                     # pnpm workspace (+ Turborepo để build/test theo app)
├── apps/
│   ├── storefront/           # Next.js — người mua
│   ├── seller/               # Next.js — seller center
│   └── ops/                  # Next.js — vận hành / admin
└── packages/
    ├── ui/                   # design system: component, token màu/chữ
    ├── api-client/           # client TypeScript sinh từ OpenAPI của các service
    ├── tracking/             # SDK gửi event theo tracking plan
    ├── auth/                 # tích hợp OIDC dùng chung
    └── config/               # eslint, tsconfig, tailwind preset
```

### 14.2 Nguyên tắc
| Chủ đề | Đề xuất |
|---|---|
| Router | Next.js App Router; trang sản phẩm/danh mục render phía server (SEO) |
| BFF | **Route handler của chính app Next.js** làm lớp gộp API cho từng màn hình, giữ token phía server; không thêm service BFF riêng |
| Gọi API | Qua `api-client` sinh từ OpenAPI → đổi API backend là lỗi ở lúc build, không phải lúc chạy |
| Agent chat | AI SDK `useChat` nhận stream từ FastAPI theo **UI message stream protocol**: SSE `data: {json}`, header `x-vercel-ai-ui-message-stream: v1`, kết thúc `data: [DONE]`; có part cho text, tool input/output, **tool approval**, và `data-*` tự định nghĩa [A5](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) → dùng `data-*` để gửi thẻ sản phẩm, giỏ hàng đề xuất |
| Tracking | Mọi component tương tác gọi `packages/tracking`; event tên theo tracking plan |
| i18n | Tiếng Việt mặc định, chuẩn bị tiếng Anh |
| Kiểm thử | Unit (Vitest), E2E (Playwright) cho luồng chính (mục 18) |

**Endpoint `/chat/stream` hiện tại** cần đổi định dạng stream sang protocol trên (chi tiết ở design doc agent v2).

---

## 15. UI/UX

| Việc | Đầu ra |
|---|---|
| Chân dung người dùng & hành trình | `docs/product/PERSONAS.md`, hành trình người mua/người bán/vận hành |
| Design system | Token màu, chữ, khoảng cách; component cơ bản; trạng thái loading/rỗng/lỗi — làm thành mockup trực quan để duyệt trước khi code |
| Wireframe theo lát cắt | Lát 1: trang chủ, tìm kiếm, sản phẩm, giỏ, checkout, đơn hàng. Lát 2: khung agent với 4 chế độ, thẻ duyệt, màn hình quản lý ủy quyền & trí nhớ |
| Nguyên tắc UX cho agent (từ research) | Ghi rõ quảng cáo; giải thích vì sao gợi ý; mọi hành động ghi có tóm tắt + nút duyệt; hủy được sau khi mua; người dùng xem/sửa được trí nhớ |
| Mobile-first | Người dùng Việt mua chủ yếu trên điện thoại → thiết kế responsive từ màn hình nhỏ |

---

## 16. Hạ tầng: Compose trước, k8s sau

### 16.1 Compose (giai đoạn này)
- Gộp 5 file compose hiện có thành các **profile**: `core` (Postgres app, Redis, Kafka, schema registry, IdP, gateway), `commerce`, `ai`, `data` (Spark, Airflow, MinIO), `obs` (Prometheus, Grafana, Jaeger), `llm-local` (Ollama/vLLM), `frontend`.
- Một reverse proxy (Traefik — [ADR-0006](adr/0006-reverse-proxy-traefik.md)) định tuyến theo đường dẫn/host: `shop.localhost`, `seller.localhost`, `ops.localhost`, `api.localhost`.
- **Sửa xung đột cổng 3000** (Grafana, Metabase, Next.js) — chỉ expose qua proxy.
- `make up PROFILE=core,commerce,frontend` chạy được lát cắt 1 trên máy cá nhân.

### 16.2 Chuẩn bị sẵn cho k8s (áp dụng ngay, không tốn thêm công)
| Quy tắc | Lý do |
|---|---|
| Cấu hình chỉ qua biến môi trường | Map thẳng sang ConfigMap/Secret |
| Mỗi container một tiến trình, không ghi dữ liệu cục bộ quan trọng | Pod có thể bị thay bất kỳ lúc nào |
| Có `/health` (sống) và `/ready` (sẵn sàng) cho mọi service | Map sang liveness/readiness probe (recsys đã có cả hai) |
| Migration DB chạy như job riêng | Không chạy trong lúc service khởi động |
| Image không chứa dữ liệu/model lớn | Model tải từ MLflow/S3 lúc khởi động hoặc qua volume |

### 16.3 AWS
- Giữ Terraform phase1/phase2 (EC2, ECR, RDS, OIDC, GPU spot cho vLLM). Bật khi cần demo, tắt sau.
- **Dữ liệu ([ADR-0014](adr/0014-data-platform-on-aws.md)):** dữ liệu đầy đủ ở bucket S3 lakehouse, job nặng chạy trên EC2 spot cùng region, máy dev chạy mẫu trên MinIO. Bước 2 chuyển job Spark sang EMR Serverless khi pipeline đã ổn.
- Khi chuyển k8s: k3s trên EC2 trước (rẻ), EKS chỉ khi cần.

---

## 17. Quan sát & vận hành (SRE)

| Lớp | Hiện có | Bổ sung |
|---|---|---|
| Trace | OpenTelemetry → Jaeger cho recsys, agent | Mọi service mới + frontend; `trace_id` vào envelope event |
| Metric | Prometheus, Grafana (4 dashboard), DCGM | Dashboard cho commerce core (đơn/phút, tỉ lệ saga thất bại), LLM gateway (chi phí, lỗi, fallback) |
| Log | JSON log | Gắn `trace_id`, `user_id` (đã ẩn danh) |
| Cảnh báo | Alertmanager | Theo SLO |
| SLO khởi đầu | — | Nguồn sự thật: [SLO.md](../operations/slo/SLO.md) (checkout 99,5%, search < 300 ms, trang sản phẩm p95 < 1 s, token đầu của agent < 3 s) |
| Runbook | — | `docs/operations/RUNBOOKS.md`: Kafka lag, saga kẹt, LLM gateway hết ngân sách |

---

## 18. Chiến lược kiểm thử

| Tầng | Công cụ / cách làm | Áp dụng |
|---|---|---|
| Unit | pytest, Vitest | Mọi service, package frontend |
| Integration | pytest + Testcontainers (Postgres, Kafka, Redis thật) | Saga checkout, outbox relay, consumer idempotent |
| Contract | Kiểm tra từ OpenAPI (ví dụ schemathesis) + client TS sinh tự động | Giữa frontend ↔ service, agent ↔ service |
| E2E | Playwright | Tìm → thêm giỏ → checkout → xem đơn; agent đề xuất → duyệt → đơn được tạo |
| Eval AI | Bộ eval recsys/search offline; môi trường kiểu τ-bench cho agent (pass^k); LLM-judge đã hiệu chỉnh | Chạy trong CI theo đường dẫn thay đổi |
| Load | Locust (đã có `loadtest_*.py`) | Search, recsys, checkout, agent |
| Chaos nhẹ | Payment-sim lỗi/chậm có cấu hình | Kiểm tra luồng bù của saga |

---

## 19. Cấu trúc repo (cập nhật REFACTOR_PLAN)

Bổ sung vào cấu trúc đích ở `REFACTOR_PLAN.md` mục 3:

```txt
ecommerce-mlops-platform/
├── frontend/                  # MỚI — mục 14
├── services/
│   ├── identity/              # MỚI (mỏng, cạnh IdP)
│   ├── catalog/               # MỚI
│   ├── search/                # MỚI
│   ├── cart_order/            # MỚI (cart, order, inventory, saga, outbox relay)
│   ├── payment_sim/           # MỚI
│   ├── review/                # MỚI (thay stream_producer)
│   ├── notification/          # MỚI
│   ├── experiment/            # MỚI
│   ├── tracking_ingest/       # MỚI
│   ├── recsys_api/            # có sẵn
│   ├── agent_api/             # có sẵn → agent v2
│   ├── nlp_api/               # có sẵn
│   └── stream_consumer/       # có sẵn
├── packages/
│   ├── ecom_common/           # có trong REFACTOR_PLAN
│   └── ecom_events/           # MỚI: envelope, schema Avro, outbox, consumer idempotent
├── deploy/
│   ├── compose/               # gộp theo profile (mục 16)
│   ├── gateway/               # cấu hình reverse proxy
│   ├── llm-gateway/           # cấu hình LiteLLM
│   └── idp/                   # cấu hình IdP (realm, role)
└── docs/
    ├── product/  architecture/  design/  ui/  security/  quality/  operations/
```

**Thứ tự với REFACTOR_PLAN:** làm REFACTOR_PLAN GĐ 0–2 trước (dọn dẹp, `ecom_common`, di chuyển thư mục), rồi mới thêm service mới vào cấu trúc mới — tránh thêm code vào cấu trúc cũ rồi lại phải dời.

---

## 20. Lộ trình theo lát cắt dọc

Mỗi lát cắt chạy được từ frontend tới dữ liệu và có metric riêng.

| Lát | Nội dung | Kết quả nhìn thấy được |
|---|---|---|
| **0. Nền móng** | REFACTOR_PLAN GĐ 0–2; compose theo profile + proxy; IdP + identity; LLM gateway; `ecom_events` (envelope, outbox); experiment service tối thiểu; frontend monorepo + design system | Đăng nhập được trên `shop.localhost`; agent hiện tại chạy qua LLM gateway |
| **1. Mua hàng cơ bản** | catalog (tập con Amazon, nội dung tiếng Anh), search hybrid, recsys nối catalog, cart-order + saga, payment-sim, review, tracking-ingest, experiment, REES46 backfill + simulator | Tìm → xem → thêm giỏ → thanh toán giả lập → xem đơn; dashboard funnel từ event sống (simulator) và lịch sử (backfill) |
| **2. Agent mua sắm v2** | Tool = API nghiệp vụ, token ủy quyền, 4 chế độ, mandate, thẻ duyệt trong UI, môi trường eval kiểu τ-bench, notification | Agent tạo giỏ → người dùng duyệt → đơn được tạo; báo cáo pass^k |
| **3. Seller center** | Quản lý sản phẩm/tồn kho/đơn; catalog enrichment; forecast + uplift; seller agent | Người bán xem dự báo, duyệt đề xuất giảm giá của agent |
| **4. Vận hành** | Fraud/review moderation, dashboard thí nghiệm, data agent | Hàng đợi review nghi giả; hỏi dữ liệu bằng tiếng Việt |
| **5. Mở rộng** | MCP/API cho agent bên ngoài + mandate (ACP/AP2/UCP); sandbox VNPay/MoMo; k3s; model nền tảng cho recsys | Agent bên ngoài mua được qua API của sàn |

---

## 21. Quyết định kiến trúc (ADR)

Các câu hỏi mở ở bản trước đã được viết thành ADR — xem [sổ ADR](adr/README.md).

| # | Câu hỏi | ADR | Trạng thái |
|---|---|---|---|
| 1 | Identity provider | [ADR-0005](adr/0005-identity-provider-keycloak.md) Keycloak | Proposed — cần kiểm chứng token exchange cho agent |
| 2 | Reverse proxy | [ADR-0006](adr/0006-reverse-proxy-traefik.md) Traefik | Proposed |
| 3 | LLM gateway | [ADR-0007](adr/0007-llm-gateway-litellm.md) LiteLLM Proxy (chỉ tính năng không Enterprise) | Proposed |
| 4 | Postgres | [ADR-0008](adr/0008-postgres-single-instance-db-per-service.md) | Proposed |
| 5 | Checkout | [ADR-0009](adr/0009-checkout-saga-orchestration-outbox.md) saga điều phối + outbox | Proposed |
| 6 | Monorepo frontend | [ADR-0010](adr/0010-frontend-monorepo-pnpm-turborepo.md) | Proposed |
| 7 | RAG vector store | Quyết định trong design doc `agent-v2` | Mở |
| 8 | Nguồn dữ liệu và ánh xạ hành vi | [ADR-0012](adr/0012-data-sources-amazon-rees46-vispam.md) Amazon Reviews 2023 + REES46 + ViSpamReviews, bỏ Tiki; ánh xạ REES46 → tập con trong [data-foundation](../design/data-foundation.md) | Accepted |
| 9 | Đơn vị tiền | [ADR-0013](adr/0013-money-in-usd.md) giữ USD (cent), chỉ quy đổi VND ở cổng VNPay | Accepted |
| 10 | Nơi lưu và xử lý dữ liệu đầy đủ | [ADR-0014](adr/0014-data-platform-on-aws.md) S3 + EC2 spot trước, EMR Serverless sau | Accepted |

Quyết định đã chốt ở mục 0: [ADR-0001](adr/0001-frontend-nextjs-typescript.md), [ADR-0002](adr/0002-backend-python-fastapi.md), [ADR-0003](adr/0003-compose-first-k8s-later.md), [ADR-0004](adr/0004-payment-simulated-first.md).

---

## 22. Sơ đồ C4

### 22.1 Mức ngữ cảnh (System Context)
```mermaid
flowchart TB
  buyer([Người mua]) --> SYS
  seller([Người bán]) --> SYS
  ops([Vận hành]) --> SYS
  ext([Agent bên ngoài — lát 5]) -.-> SYS
  SYS[ecommerce-mlops-platform]
  SYS --> llm[(Nhà cung cấp LLM API)]
  SYS --> pay[(Cổng thanh toán sandbox — lát 5)]
  amz[(Amazon Reviews 2023 — catalog, review)] --> SYS
  vis[(ViSpamReviews — review tiếng Việt có nhãn)] --> SYS
  rees[(REES46 — hành vi mô phỏng)] --> SYS
```

### 22.2 Mức container
```mermaid
flowchart LR
  subgraph FE[Frontend — Next.js]
    SF[storefront]; SE[seller]; OP[ops]
  end
  TR[Traefik]
  subgraph CORE[Nghiệp vụ — FastAPI]
    ID[identity]; CA[catalog]; SR[search]; CO[cart-order]; PS[payment-sim]; RV[review]; NO[notification]; EX[experiment]; TI[tracking-ingest]
  end
  subgraph AI[Thông minh]
    RE[recsys]; AG[agent]; NL[nlp]; EN[enrichment]; FC[forecast]; FR[fraud]; GW[llm-gateway]
  end
  KC[Keycloak]; PG[(Postgres app)]; RD[(Redis)]; KF[(Kafka + Schema Registry)]; IC[(Iceberg / MinIO)]
  FE --> TR --> CORE & AI
  TR --> KC
  CORE --> PG
  CORE -- outbox --> KF
  AG --> GW
  EN --> GW
  KF --> IC
  KF --> AI
  RE --> RD
```
Mức component/code không vẽ: chi tiết nằm trong design doc từng service.

---

## 23. Yêu cầu chất lượng

| Thuộc tính | Kịch bản đo được | Ở đâu |
|---|---|---|
| Hiệu năng | Search < 300 ms ở 99% request; recommend < 150 ms | [SLO.md](../operations/slo/SLO.md) |
| Độ tin cậy | Checkout thành công 99,5%; không trừ tiền/kho hai lần khi gọi lại | SLO, [ADR-0009](adr/0009-checkout-saga-orchestration-outbox.md) |
| Bảo mật | Không hành động ghi nào của agent ngoài phạm vi ủy quyền | [THREAT_MODEL_agent.md](../security/THREAT_MODEL_agent.md) |
| Quyền riêng tư | Xóa tài khoản lan tới mọi service trong 30 ngày | [DATA_PRIVACY.md](../security/DATA_PRIVACY.md) |
| Chi phí | Chi LLM không vượt ngân sách mỗi virtual key | [COST.md](../operations/COST.md) |
| Đo lường | Mọi thí nghiệm kiểm SRM trước khi kết luận | mục 12, [TRACKING_PLAN.md](../product/TRACKING_PLAN.md) |
| Khả năng thay đổi | Đổi model LLM không sửa code service | [ADR-0007](adr/0007-llm-gateway-litellm.md) |
| Vận hành | Lên máy sạch chạy lát cắt 1 bằng một lệnh | [getting-started](../tutorials/getting-started.md) |

---

## 24. Rủi ro và nợ kỹ thuật

| # | Rủi ro / nợ | Ảnh hưởng | Xử lý |
|---|---|---|---|
| R1 | Phạm vi quá lớn cho một người | Không lát cắt nào xong | Làm đúng thứ tự lát cắt; mỗi lát có demo |
| R2 | RAM máy cá nhân không đủ chạy hết | Không demo được | Compose profile; `llm-local` tách riêng |
| R3 | Token exchange cho agent trên Keycloak phức tạp hơn dự kiến | Trễ lát 2 | Đã kiểm qua tài liệu: V2 làm được scope/audience hẹp nhưng không có claim `act` → nhận diện agent bằng `azp` ([identity-and-auth](../design/identity-and-auth.md)); còn spike chạy thật |
| R4 | Nội dung sản phẩm tiếng Anh trên giao diện tiếng Việt (ADR-0015); hành vi phiên REES46 ánh xạ nhiều-một; review Amazon không phải người mua Việt | Search/agent kém tự nhiên; kết luận hành vi không áp dụng cho thị trường VN | Đo chất lượng dịch; ghi rõ giới hạn trong báo cáo — [data-foundation](../design/data-foundation.md) mục 5 |
| R6 | Giấy phép dữ liệu/model chưa rõ (Amazon Reviews 2023 không ghi giấy phép) | Không demo công khai được | Kiểm trước khi public — data-foundation mục 7 |
| R5 | LLM local yếu tiếng Việt | Không chuyển local được | Eval tiếng Việt trước (`EVAL_PLAN.md`) |
| T1 | Nợ: `customer_id` trong body | Lỗ hổng | Lát 0 (mục 10) |
| T2 | Nợ: A/B cứng md5 % 100 | Kết quả thí nghiệm sai | Lát 1 (mục 12) |
| T3 | Nợ: lỗi đường dẫn compose/DAG trong REFACTOR_PLAN | Pipeline không chạy | GĐ 0 của REFACTOR_PLAN |
| T4 | Nợ: `cost_guard.py` tự viết | Trùng với gateway | Bỏ sau ADR-0007 |
| T5 | Nợ: Spark Thrift `auth: NONE`, mật khẩu catalog Iceberg mặc định `password` | Ai vào được mạng nội bộ là đọc/ghi được lakehouse | Không expose; data agent dùng bản sao Postgres chỉ đọc ([data-agent](../design/data-agent.md)) |
| T6 | Nợ: `dim_customer` (Gold) chứa `customer_name` thật từ Tiki | Lộ PII qua BI/data agent | Hết khi dựng lại Gold từ nguồn mới (ADR-0012); cho tới lúc đó bỏ cột ở dbt ([data-agent](../design/data-agent.md) 4.2) |
| T7 | Nợ: crawler Tiki (`src/crawler/`), DAG `tiki_crawl`, model dbt dựa trên Tiki không còn dùng | Mã chết, mật khẩu MinIO viết cứng | Crawler + script đã gỡ 13/12/2026; còn model dbt Tiki ([repo-restructure](../design/repo-restructure.md)) |

---

## 25. Giới hạn của tài liệu

- **Đã research và đọc nguồn:** LLM gateway (chỉ trang tổng quan của LiteLLM, chưa đọc tài liệu cấu hình chi tiết) [A1](https://docs.litellm.ai/docs/simple_proxy), outbox [A2](https://microservices.io/patterns/data/transactional-outbox.html), saga [A3](https://microservices.io/patterns/data/saga.html), idempotency [A4](https://docs.stripe.com/api/idempotent_requests), stream protocol của AI SDK [A5](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol). Phần agent dựa trên hai file research sản phẩm.
- **Đã research thêm ở đợt 1 (xem ADR):** so sánh IdP (ADR-0005), reverse proxy (ADR-0006), tính năng/ngân sách LiteLLM (ADR-0007), Luật 91/2025/QH15 (DATA_PRIVACY).
- **Chưa research, là đề xuất của tôi dựa trên hiểu biết chung:** pnpm/Turborepo, Vitest, Playwright, Testcontainers, schemathesis, k3s, các con số SLO khởi đầu. Mỗi mục sẽ được kiểm chứng ở design doc tương ứng trước khi chốt.
- **Code đã đọc:** các file chính của `agent_api`, `recsys_api`, streaming, compose, Feast, dbt, Terraform, Streamlit. **Chưa đọc kỹ:** code training trong `ml_models/`, `data_pipeline/jobs/`, các DAG Airflow ngoài DAG chính, Grafana dashboard. Không ảnh hưởng tới bản đồ tổng thể, sẽ đọc khi viết design doc liên quan.
- Tài liệu chưa có ước lượng công sức chi tiết; mỗi design doc sẽ có danh sách task riêng.

---

## 26. Nguồn

| Mã | Nguồn | Mức đọc |
|---|---|---|
| [A1](https://docs.litellm.ai/docs/simple_proxy) | LiteLLM — *AI Gateway (Proxy) overview*. <https://docs.litellm.ai/docs/simple_proxy> | 📗 trang tổng quan (chưa đọc trang cấu hình chi tiết) |
| [A2](https://microservices.io/patterns/data/transactional-outbox.html) | Chris Richardson, microservices.io — *Pattern: Transactional outbox*. <https://microservices.io/patterns/data/transactional-outbox.html> | 📗 |
| [A3](https://microservices.io/patterns/data/saga.html) | Chris Richardson, microservices.io — *Pattern: Saga*. <https://microservices.io/patterns/data/saga.html> | 📗 |
| [A4](https://docs.stripe.com/api/idempotent_requests) | Stripe API Reference — *Idempotent requests*. <https://docs.stripe.com/api/idempotent_requests> | 📗 |
| [A5](https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol) | Vercel AI SDK — *Stream Protocols* (AI SDK UI). <https://ai-sdk.dev/docs/ai-sdk-ui/stream-protocol> | 📗 |
