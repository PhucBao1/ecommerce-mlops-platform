# PRD — Lát cắt 5: Mở rộng

> Trạng thái: Draft · Ngày: 12/12/2026 · Mốc phát hành: lát 5 · PR/FAQ: — · ROADMAP: [lát 5](../ROADMAP.md)

## Mục tiêu và metric thành công
- Chạy lớp ứng dụng trên k3s; thanh toán qua VNPay sandbox thật; agent bên ngoài mua được qua MCP có OAuth (ROADMAP: "Agent bên ngoài mua được qua API của sàn").
- Metric: deploy không gián đoạn (0 request lỗi 5xx trong rolling update khi chạy load test); đơn VNPay sandbox thành công đầu-cuối; tỉ lệ tác vụ agent-eval chạy qua MCP so với agent nội bộ.
- Guardrail: SLO không xấu đi sau khi chuyển k3s; agent ngoài không bao giờ tự duyệt mandate.

## Bối cảnh
Lát 0–4 chạy trên Compose với thanh toán giả lập và chỉ agent nội bộ. Lát 5 chứng minh vận hành trên k8s, tích hợp cổng thanh toán thật (sandbox) và mở sàn cho agentic commerce.

## Giả định
- Có domain + HTTPS công khai lúc demo (VNPay yêu cầu SSL cho IPN; OAuth cần redirect URL ổn định).
- Cụm chỉ bật khi demo (COST.md).

## User story

### US-5.1 Dựng và hạ cụm nhanh · P5 · Bắt buộc · design: k8s-migration
**Là** chủ dự án, **tôi muốn** dựng/hạ cụm k3s bằng script, **để** chỉ tốn tiền khi demo.
- AC1: Cho trước Terraform + script, Khi dựng từ đầu, Thì lớp ứng dụng chạy healthy trong < 15 phút.
- AC2: Cho trước demo xong, Khi hạ, Thì không còn tài nguyên tính phí nào có tag `project=ecom-mlops` (trừ lưu trữ được giữ có chủ đích).

### US-5.2 Deploy không gián đoạn và rollback · P5 · Bắt buộc · design: k8s-migration
**Là** chủ dự án, **tôi muốn** rolling update và rollback một lệnh, **để** deploy an toàn.
- AC1: Cho trước load test đang chạy, Khi deploy phiên bản mới của search, Thì không có lỗi 5xx do deploy.
- AC2: Cho trước phiên bản lỗi, Khi `kubectl rollout undo`, Thì quay về phiên bản trước trong < 2 phút.
- AC3: Cho trước manifest trong repo, Khi tìm, Thì không có secret (kể cả base64) và image không dùng tag `latest`.

### US-5.3 Chỉ đi đúng đường mạng · P5 · Nên có · design: k8s-migration
**Là** chủ dự án, **tôi muốn** NetworkPolicy chặn mặc định, **để** một pod bị chiếm không đi được khắp nơi.
- AC1: Cho trước pod `catalog`, Khi gọi thẳng `payment-sim`, Thì bị chặn (không nằm trong bảng gọi nội bộ).

### US-5.4 Thanh toán qua VNPay sandbox · P1 · Bắt buộc · design: payment-sandbox, checkout-saga
**Là** Lan, **tôi muốn** chọn VNPay khi thanh toán, **để** trải nghiệm giống thật.
- AC1: Cho trước cờ bật, Khi chọn VNPay và thanh toán bằng thẻ test, Thì quay về trang kết quả và đơn `CONFIRMED` (trạng thái lấy từ server, không từ tham số URL).
- AC2: Cho trước người dùng sửa tham số trên Return URL, Khi quay về, Thì trạng thái đơn không đổi.
- AC3: Cho trước `vnp_TxnRef`, Khi kiểm, Thì bằng `payment_id` và `vnp_Amount` = số VND đã quy đổi và lưu trong payment × 100.
- AC4: Cho trước giỏ $159.00, Khi đến bước chuyển sang VNPay, Thì trang hiện cả tổng USD và số VND sẽ trừ theo `VNPAY_USD_VND_RATE`; hoàn tiền dùng đúng tỉ giá đã lưu lúc tạo payment.

### US-5.5 IPN đúng giao thức VNPay · P5 · Bắt buộc · design: payment-sandbox
**Là** chủ dự án, **tôi muốn** endpoint IPN trả đúng mã của VNPay, **để** VNPay không gửi lại vô hạn và không xử lý trùng.
- AC1: Cho trước chữ ký sai, Khi nhận IPN, Thì trả `RspCode 97`, không đổi trạng thái.
- AC2: Cho trước số tiền lệch, Khi nhận IPN, Thì trả `04`.
- AC3: Cho trước đơn đã xác nhận, Khi nhận IPN lần nữa, Thì trả `02` và không phát event mới.
- AC4: Cho trước IPN hợp lệ đầu tiên, Khi xử lý, Thì cập nhật + outbox trong một transaction và trả `00`.

### US-5.6 Kết nối agent bên ngoài · P1 · Bắt buộc · design: external-agent-api
**Là** Lan, **tôi muốn** cho trợ lý AI riêng của mình kết nối vào tài khoản sàn với quyền giới hạn, **để** nó tìm và chuẩn bị đơn giúp.
- AC1: Cho trước agent ngoài gọi MCP không token, Khi gọi, Thì nhận 401 có `WWW-Authenticate` trỏ tới `/.well-known/oauth-protected-resource`.
- AC2: Cho trước Lan đồng ý phạm vi trên trang Keycloak, Khi agent gọi `search_products`, `add_to_cart`, Thì thành công trong phạm vi; gọi tool ngoài phạm vi thì 403.
- AC3: Cho trước tool MCP, Khi kiểm tham số, Thì không còn `customer_id`.

### US-5.7 Agent bên ngoài không tự mua · P1 · Bắt buộc · design: external-agent-api, delegation-and-mandates
**Là** Lan, **tôi muốn** mọi đơn qua agent ngoài phải được mình duyệt trên sàn, **để** agent ngoài không tiêu tiền tùy ý.
- AC1: Cho trước agent ngoài gọi `request_cart_approval`, Khi xử lý, Thì nhận link storefront; chỉ khi Lan duyệt ở storefront mới thanh toán được.
- AC2: Cho trước agent ngoài gọi endpoint duyệt mandate bằng token của nó, Khi xử lý, Thì bị từ chối.

### US-5.8 Quản lý ứng dụng đã kết nối · P1 · Nên có · design: external-agent-api
**Là** Lan, **tôi muốn** xem và thu hồi các agent đã kết nối, **để** kiểm soát quyền.
- AC1: Cho trước thu hồi một agent, Khi agent gọi MCP lần tiếp theo (sau khi token hết hạn hoặc bị thu hồi), Thì bị từ chối và mandate liên quan bị hủy.

### US-5.9 Kiểm thử đầu-cuối bằng agent ngoài · P5 · Nên có · design: external-agent-api, agent-eval
**Là** chủ dự án, **tôi muốn** chạy bộ tác vụ agent-eval qua MCP, **để** so với agent nội bộ.
- AC1: Cho trước `tools/external_buyer_agent`, Khi chạy bộ tác vụ, Thì có pass^k và tỉ lệ vi phạm như agent nội bộ, ghi MLflow.

## Thiết kế tương tác
Trang "Ứng dụng đã kết nối" trong tài khoản; lựa chọn VNPay ở checkout (khi bật cờ).

## Câu hỏi còn mở
| Câu hỏi | Ai trả lời | Hạn |
|---|---|---|
| Domain/HTTPS công khai lúc demo (tunnel?) | Research | Đầu lát 5 |
| Dynamic Client Registration trên Keycloak | Research | Trước US-5.6 |
| Model nền tảng cho recsys — cần design doc riêng | Chủ dự án | Nếu làm trong lát 5 |

## Không làm
Đa node HA, EKS; MoMo; tích hợp thật với ChatGPT/Gemini; chữ ký AP2 đầy đủ; agent mua định kỳ khi user vắng mặt (backlog, chưa có design doc).
