# PRD — Lát cắt 0: Nền tảng

> Trạng thái: Draft · Ngày: 12/12/2026 · Mốc phát hành: lát 0 · PR/FAQ: — (nền tảng nội bộ) · ROADMAP: [lát 0](../ROADMAP.md)

## Mục tiêu và metric thành công
- Một lệnh dựng được môi trường của lát đang làm; đăng nhập được trên 3 app; một request đi xuyên Traefik → service → trace trên Jaeger (tiêu chí "Xong khi" của ROADMAP).
- Metric nội bộ: thời gian từ clone tới chạy được ≤ 30 phút; 0 service nhận danh tính người gọi từ body.
- Guardrail: hành vi recsys/nlp/agent hiện có không đổi sau refactor (smoke test `/ready`, bộ eval 100 câu không giảm).

## Bối cảnh
Code hiện tại chạy được nhưng không có xác thực người dùng, mỗi service tự gọi LLM, compose xung đột cổng, không có thư viện event chung. Lát 0 dựng nền để mọi lát sau dùng chung (ARCHITECTURE_V2 mục 22).

## Giả định
- Một người phát triển; máy dev ≥ 16 GB RAM cho profile `core,commerce`.
- Keycloak làm được token cho agent bằng token exchange chuẩn — đã kiểm bằng spike US-0.5 (13/12/2026, ADR-0005 Accepted).

## User story

### US-0.1 Dựng môi trường một lệnh · P5 · Bắt buộc · design: compose-and-gateway, repo-restructure
**Là** chủ dự án, **tôi muốn** bật đúng nhóm dịch vụ mình cần bằng một lệnh, **để** không phải nhớ 5 file compose và tạo network bằng tay.
- AC1: Cho trước máy sạch đã có Docker, Khi chạy `make up PROFILES="core"`, Thì mọi container `core` ở trạng thái healthy trong ≤ 5 phút (không tính tải image).
- AC2: Cho trước profile `core` và `obs` cùng chạy, Khi liệt kê cổng publish ra host, Thì chỉ có cổng của Traefik.
- AC3: Cho trước repo vừa clone, Khi làm theo `getting-started.md`, Thì không cần bước tạo network hay sửa file nào ngoài `.env`.

### US-0.2 Truy cập theo tên miền · P5 · Bắt buộc · design: compose-and-gateway
**Là** chủ dự án, **tôi muốn** mở `shop.localhost`, `seller.localhost`, `ops.localhost`, `api.localhost/<service>`, **để** không xung đột cổng 3000 như hiện tại.
- AC1: Cho trước Grafana, Metabase và 3 app Next.js cùng chạy, Khi mở từng host, Thì mỗi host ra đúng ứng dụng.
- AC2: Cho trước một công cụ quản trị (Grafana, Kafka UI, Keycloak admin), Khi truy cập không đăng nhập, Thì bị yêu cầu xác thực.

### US-0.3 Đăng nhập trên 3 app · P1 · Bắt buộc · design: identity-and-auth, frontend-foundation
**Là** người mua, **tôi muốn** đăng ký và đăng nhập một lần, **để** dùng được storefront.
- AC1: Cho trước tài khoản chưa có, Khi đăng ký bằng email + mật khẩu trên trang Keycloak, Thì quay về storefront ở trạng thái đã đăng nhập.
- AC2: Cho trước đã đăng nhập, Khi mở công cụ trình duyệt, Thì không có access token trong localStorage hay cookie đọc được bằng JavaScript.
- AC3: Cho trước tài khoản vai trò `buyer`, Khi mở `seller.localhost`, Thì thấy trang 403 có hướng dẫn, không thấy dữ liệu người bán.
- AC4: Cho trước access token hết hạn (5 phút), Khi tiếp tục thao tác, Thì BFF tự làm mới token, người dùng không bị đăng xuất.

### US-0.4 Service không tin danh tính từ client · P5 · Bắt buộc · design: identity-and-auth
**Là** chủ dự án, **tôi muốn** mọi service lấy danh tính từ JWT, **để** đóng lỗ hổng `customer_id` trong body.
- AC1: Cho trước request tới agent không có `Authorization`, Khi gọi endpoint cần danh tính, Thì nhận 401.
- AC2: Cho trước token của user A, Khi gửi body có `customer_id` của user B, Thì service dùng `sub` của A (hoặc từ chối), không bao giờ dùng B.
- AC3: Cho trước JWT có chữ ký sai hoặc `aud` sai, Khi gọi bất kỳ service nào, Thì nhận 401.

### US-0.5 Spike token cho agent · P5 · Bắt buộc · design: identity-and-auth
**Là** chủ dự án, **tôi muốn** kiểm chứng token exchange của Keycloak trước khi chốt ADR-0005, **để** không phát hiện vấn đề ở lát 2.
- AC1: Cho trước token user có `agent-buyer` trong audience, Khi client `agent-buyer` đổi token với `audience=cart-order` và `scope=cart:write`, Thì token mới có `sub` = user, `azp=agent-buyer`, chỉ scope đã xin.
- AC2: Cho trước token đã đổi, Khi gọi một service khác `cart-order`, Thì bị từ chối vì sai audience.
- AC3: Cho trước kết quả spike, Khi viết lại ADR-0005, Thì ADR chuyển Accepted hoặc có ADR mới thay thế.

### US-0.6 Đổi model không sửa code · P5 · Bắt buộc · design: llm-gateway
**Là** chủ dự án, **tôi muốn** mọi lời gọi LLM qua gateway bằng alias, **để** chuyển API ↔ local chỉ bằng cấu hình.
- AC1: Cho trước agent dùng alias `chat-default`, Khi đổi `order` trong `config.yaml` sang vLLM và khởi động lại gateway, Thì agent dùng vLLM mà không sửa code agent.
- AC2: Cho trước nhà cung cấp API trả lỗi 429, Khi agent gọi, Thì gateway chuyển sang deployment kế tiếp và agent vẫn trả lời.
- AC3: Cho trước virtual key `agent-buyer` đã hết ngân sách, Khi agent gọi, Thì người dùng thấy câu "đang bận, thử lại sau" và metric `llm_budget_exceeded_total` tăng.
- AC4: Cho trước gateway chạy, Khi kiểm env của agent-api, Thì không còn `ANTHROPIC_API_KEY`.

### US-0.7 Event không mất, không trùng · P5 · Bắt buộc · design: events-and-outbox
**Là** chủ dự án, **tôi muốn** một thư viện event chung có outbox và consumer idempotent, **để** các lát sau phát event an toàn.
- AC1: Cho trước transaction nghiệp vụ bị rollback, Khi relay chạy, Thì không có event nào được gửi.
- AC2: Cho trước relay bị dừng sau khi gửi Kafka nhưng trước khi đánh dấu, Khi chạy lại, Thì consumer chỉ xử lý event đó một lần.
- AC3: Cho trước Schema Registry không truy cập được, Khi producer gửi event nghiệp vụ, Thì **không** gửi JSON thay thế; event nằm lại outbox.
- AC4: Cho trước schema mới xóa một trường, Khi chạy CI, Thì CI fail vì phá tương thích BACKWARD.

### US-0.8 Theo dõi một request xuyên suốt · P5 · Nên có · design: compose-and-gateway, frontend-foundation
**Là** chủ dự án, **tôi muốn** thấy một request từ trình duyệt tới service trên Jaeger, **để** debug được hệ thống nhiều service.
- AC1: Cho trước trang storefront gọi `GET /v1/users/me`, Khi mở Jaeger theo `X-Trace-ID` trả về, Thì thấy span của BFF và của identity cùng một trace.

### US-0.9 Tracking và gán nhóm thí nghiệm tối thiểu · P5 · Nên có · design: tracking-and-experiment, frontend-foundation
**Là** chủ dự án, **tôi muốn** event `track.page.viewed.v1` vào Kafka và có gán nhóm ổn định, **để** lát 1 đo được ngay.
- AC1: Cho trước người dùng mở trang chủ, Khi kiểm topic, Thì có `track.page.viewed.v1` với `session_id` và envelope đủ trường.
- AC2: Cho trước cùng `user_id` và cùng thí nghiệm, Khi gán nhóm nhiều lần, Thì luôn ra cùng biến thể; hai thí nghiệm khác salt cho phân nhóm độc lập.

### US-0.10 Refactor không đổi hành vi · P5 · Bắt buộc · design: repo-restructure
**Là** chủ dự án, **tôi muốn** dời code theo REFACTOR_PLAN mà không làm hỏng gì, **để** có cấu trúc chứa được mọi service mới.
- AC1: Cho trước GĐ2 xong, Khi gọi `/ready` của recsys, nlp, agent, Thì đều 200 với artifact được nạp. *Kiểm bằng artifact giả (`tools/scripts/make_fake_artifacts.py`) vì model cũ không còn: chỉ chứng minh đường nạp, không chứng minh chất lượng; model thật có lại khi train trên dữ liệu Amazon (lát 1).*
- AC2: Cho trước GĐ2 xong, Khi chạy bộ eval 100 câu, Thì điểm không thấp hơn trước refactor. ***Hoãn sang lát 2:** không có điểm ghi lại trước refactor để so, và bộ 100 câu phải viết lại theo dữ liệu mới (ADR-0012). Điểm đo ở lát 2 là mốc gốc, không phải bằng chứng refactor không làm giảm chất lượng.*
- AC3: Cho trước `scripts/deploy_ec2.sh`, Khi GĐ2 xong, Thì file đã bị xóa và deploy chỉ qua SSM.

## Thiết kế tương tác
Header chung 3 app (DESIGN_SYSTEM), trang 403 theo vai trò, trang đăng nhập Keycloak theme mặc định.

## Câu hỏi còn mở
| Câu hỏi | Ai trả lời | Hạn |
|---|---|---|
| `*.localhost` có tự phân giải trên máy dev không | Chủ dự án (thử) | Đầu lát 0 |
| Phiên bản Compose trên EC2 có hỗ trợ `include` | Chủ dự án (thử) | Trước khi deploy |

## Không làm
k8s; TLS trên EC2; đăng nhập mạng xã hội; MFA; trang nghiệp vụ nào của storefront.
