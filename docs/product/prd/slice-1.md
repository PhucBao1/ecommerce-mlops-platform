# PRD — Lát cắt 1: Mua hàng cơ bản

> Trạng thái: Draft · Ngày: 12/12/2026 · Mốc phát hành: lát 1 · PR/FAQ: [storefront](../PRFAQ_storefront.md) · ROADMAP: [lát 1](../ROADMAP.md)

## Mục tiêu và metric thành công
- Người mua đi trọn: tìm → xem → giỏ → thanh toán giả lập → xem đơn (ROADMAP).
- **OEC:** GMV/user trong cửa sổ thí nghiệm (TRACKING_PLAN).
- Metric dẫn dắt: tỉ lệ tìm kiếm thành công (click trong 30 s), CTR gợi ý, tỉ lệ thêm giỏ, chuyển đổi checkout.
- Guardrail: SLO search < 300 ms, trang sản phẩm p95 < 1 s, checkout thành công 99,5% (SLO.md); SRM trên mọi thí nghiệm.

## Bối cảnh
Hiện người dùng chỉ có chatbot và Streamlit; không có tìm kiếm, giỏ, đơn. Lát 1 dựng hành trình mua cơ bản trên catalog 20.000 sản phẩm từ Amazon Reviews 2023 đã dịch tiếng Việt (ADR-0012); tương tác Amazon thật cho gợi ý, hành vi phiên REES46 cho funnel và thí nghiệm.

## Giả định
- Bản dịch máy đủ tốt để search và trang sản phẩm dùng được — phải đo (data-foundation mục 4.7).
- Ánh xạ REES46 → tập con đủ hợp lý cho funnel và simulator — kiểm bằng bảng ở data-foundation mục 4.7.
- Thanh toán giả lập; dữ liệu mô phỏng — mọi số liệu báo cáo ghi rõ.

## User story

### US-1.1 Tìm kiếm bằng tiếng Việt có/không dấu · P1 · Bắt buộc · design: search
**Là** Lan, **tôi muốn** gõ "tai nghe chong on" hay "tai nghe chống ồn" đều ra kết quả đúng, **để** tìm nhanh trên điện thoại.
- AC1: Cho trước bộ 200 truy vấn có nhãn, Khi chạy ranker hybrid, Thì NDCG@10 cao hơn ranker chỉ từ khóa.
- AC2: Cho trước truy vấn không dấu, Khi tìm, Thì kết quả trùng ít nhất 80% top 10 với truy vấn có dấu tương ứng (*ngưỡng đề xuất, chỉnh sau khi đo*).
- AC3: Cho trước truy vấn có tên model chính xác ("iPhone 15 Pro Max 256GB"), Khi tìm, Thì sản phẩm đó nằm trong top 3 nếu có trong catalog.
- AC4: Cho trước 1.000 request, Khi đo độ trễ, Thì 99% < 300 ms.

### US-1.2 Hiểu ràng buộc giá · P1 · Bắt buộc · design: search
**Là** Lan, **tôi muốn** gõ "tai nghe dưới $80" hay "dưới 50 đô", **để** không phải mở bộ lọc.
- AC1: Cho trước truy vấn có "dưới $50", "dưới 50 đô", "under 50", "từ 20 đến 40 đô", Khi tìm, Thì mọi kết quả có giá ≤ ngưỡng đã hiểu và bộ lọc giá hiện đúng giá trị.

### US-1.3 Lọc, sắp xếp, gợi ý khi gõ · P1 · Bắt buộc · design: search, storefront-ui
**Là** Lan, **tôi muốn** lọc theo danh mục, brand, khoảng giá, còn hàng và thấy gợi ý khi gõ, **để** thu hẹp nhanh.
- AC1: Cho trước trang kết quả, Khi chọn bộ lọc, Thì URL cập nhật và bấm Back quay về đúng trạng thái trước.
- AC2: Cho trước truy vấn không có kết quả, Khi hiển thị, Thì trang gợi ý truy vấn gần nhất thay vì trang trống.
- AC3: Cho trước gõ 2 ký tự, Khi chờ, Thì hiện tối đa 8 gợi ý.

### US-1.4 Trang sản phẩm đầy đủ và nhanh · P1 · Bắt buộc · design: catalog, storefront-ui, review
**Là** Lan, **tôi muốn** thấy giá, thuộc tính, tình trạng hàng, điểm sao và review, **để** quyết định mua.
- AC1: Cho trước sản phẩm còn ≤ 5 cái, Khi xem, Thì hiện "sắp hết hàng"; hết hàng thì nút thêm giỏ bị vô hiệu.
- AC2: Cho trước review nạp từ Amazon, Khi hiển thị, Thì không hiện `user_id`, chỉ "Khách hàng #xxxx"; review đã dịch có nhãn "Bản dịch máy".
- AC4: Cho trước tiêu đề và tính năng tiếng Việt, Khi hiển thị, Thì có nhãn "Bản dịch máy" và nút xem bản gốc tiếng Anh.
- AC3: Cho trước trang sản phẩm, Khi đo, Thì p95 render phía server < 1 s.

### US-1.5 Gợi ý ở trang chủ, trang sản phẩm, giỏ · P1 · Bắt buộc · design: recsys-v2
**Là** Lan, **tôi muốn** thấy gợi ý hợp với mình kèm lý do ngắn, **để** khám phá thêm sản phẩm.
- AC1: Cho trước user có lịch sử, Khi mở trang chủ, Thì khối `home.for_you` có ≥ 8 sản phẩm còn hàng, chưa mua.
- AC2: Cho trước user mới hoặc đã tắt cá nhân hóa, Khi mở trang chủ, Thì khối hiển thị sản phẩm thịnh hành.
- AC3: Cho trước mô hình mới, Khi so offline, Thì chỉ được đưa vào A/B nếu Recall@20 cao hơn ≥ 2%.

### US-1.6 Duyệt và giỏ khi chưa đăng nhập · P1 · Nên có · design: storefront-ui, checkout-saga
**Là** khách, **tôi muốn** xem và thêm giỏ mà không cần đăng nhập, **để** không bị chặn sớm.
- AC1: Cho trước khách chưa đăng nhập đã thêm 2 món, Khi đăng nhập, Thì giỏ của tài khoản có đủ 2 món đó (gộp với giỏ cũ).

### US-1.7 Checkout một trang · P1 · Bắt buộc · design: checkout-saga, storefront-ui
**Là** Lan, **tôi muốn** nhập địa chỉ, chọn phương thức, xem lại tổng tiền trên một trang, **để** thanh toán nhanh.
- AC1: Cho trước giỏ hợp lệ, Khi bấm Đặt hàng và thanh toán thành công trên trang giả lập, Thì đơn `CONFIRMED`, tồn kho giảm đúng, thấy trang xác nhận.
- AC2: Cho trước nhập sai một trường, Khi gửi, Thì lỗi hiện ngay tại trường và các trường khác giữ nguyên dữ liệu.
- AC3: Cho trước giá thay đổi giữa lúc thêm giỏ và lúc đặt, Khi đặt, Thì đơn dùng giá server tính lại và trang xem lại hiển thị giá mới trước khi xác nhận.
- AC4: Cho trước chưa đăng nhập, Khi bấm Thanh toán, Thì được đưa tới đăng nhập/đăng ký rồi quay lại checkout.

### US-1.8 Không bán quá tồn kho · P1 · Bắt buộc · design: checkout-saga
**Là** Lan, **tôi muốn** đơn của mình không bị hủy vì sàn bán quá số hàng có, **để** tin vào xác nhận đơn.
- AC1: Cho trước sản phẩm còn 10 cái và 50 người cùng đặt mỗi người 1 cái, Khi xử lý xong, Thì đúng 10 đơn thành công, tồn kho không âm.
- AC2: Cho trước hết hàng lúc đặt, Khi đặt, Thì nhận lỗi rõ ràng, dòng sản phẩm được đánh dấu trong giỏ, đơn `REJECTED`, không tạo thanh toán.

### US-1.9 Không bị trừ tiền hai lần · P1 · Bắt buộc · design: checkout-saga, payment-sim
**Là** Lan, **tôi muốn** bấm Đặt hàng hai lần hay mạng chập chờn mà vẫn chỉ một đơn, **để** không mất tiền oan.
- AC1: Cho trước cùng phiên checkout, Khi gửi Đặt hàng hai lần, Thì chỉ có một đơn và một thanh toán.
- AC2: Cho trước cổng giả lập gửi IPN 2–3 lần, Khi xử lý, Thì đơn xác nhận đúng một lần.

### US-1.10 Thanh toán lỗi được xử lý gọn · P1 · Bắt buộc · design: checkout-saga, payment-sim
**Là** Lan, **tôi muốn** biết rõ khi thanh toán thất bại và thử lại được, **để** không mắc kẹt.
- AC1: Cho trước thanh toán thất bại, Khi quay về, Thì đơn `CANCELLED`, hàng được nhả, có nút "Thanh toán lại" khôi phục giỏ.
- AC2: Cho trước không có IPN trong 15 phút, Khi job hết hạn chạy, Thì hệ thống hỏi trạng thái cuối trước khi hủy; đơn đã trả tiền không bị hủy.
- AC3: Cho trước trang thanh toán giả lập, Khi hiển thị, Thì có dòng "Môi trường thử nghiệm — không trừ tiền thật".

### US-1.11 Xem và hủy đơn · P1 · Bắt buộc · design: checkout-saga
**Là** Lan, **tôi muốn** xem lịch sử đơn và hủy đơn chưa giao, **để** quản lý việc mua.
- AC1: Cho trước đơn của user khác, Khi gọi `GET /v1/orders/{id}`, Thì nhận 404.
- AC2: Cho trước đơn `CONFIRMED` chưa giao, Khi hủy, Thì đơn `CANCELLED`, hàng được nhả, có hoàn tiền giả lập.

### US-1.12 Viết đánh giá đã mua · P1 · Nên có · design: review
**Là** Lan, **tôi muốn** đánh giá sản phẩm sau khi nhận hàng, **để** giúp người khác.
- AC1: Cho trước đơn `DELIVERED`, Khi viết review, Thì review có nhãn "đã mua" và điểm sao sản phẩm cập nhật.
- AC2: Cho trước chưa mua sản phẩm, Khi gửi review gắn đơn khác, Thì bị từ chối.
- AC3: Cho trước review mới, Khi qua pipeline, Thì có `sentiment_score` trong ≤ 1 phút.

### US-1.13 Thí nghiệm đáng tin · P5 · Bắt buộc · design: tracking-and-experiment
**Là** chủ dự án, **tôi muốn** chạy A/B ranker search và recsys có kiểm SRM, **để** kết luận không sai.
- AC1: Cho trước thí nghiệm 50/50, Khi tỉ lệ user thực tế lệch với p < 0,0005, Thì báo cáo đánh dấu "không dùng được" trước mọi con số.
- AC2: Cho trước báo cáo kết quả, Khi đọc, Thì metric tính theo user (không theo lượt hiển thị) và có khoảng tin cậy 95%.
- AC3: Cho trước recsys, Khi kiểm code, Thì không còn chia nhóm bằng `md5 % 100`.

### US-1.14 Dữ liệu hành vi dày và sống · P5 · Bắt buộc · design: data-foundation
**Là** chủ dự án, **tôi muốn** catalog tiếng Việt từ dữ liệu thật, tương tác Amazon cho ML và hành vi phiên REES46 có lưu lượng sống, **để** gợi ý, phễu, thí nghiệm có dữ liệu.
- AC1: Cho trước backfill REES46 xong, Khi chạy báo cáo kiểm tra, Thì có đủ: tỉ lệ event giữ lại, phễu trước/sau, độ phủ catalog.
- AC4: Cho trước tập con 20.000 sản phẩm, Khi kiểm, Thì mọi sản phẩm có tiêu đề tiếng Việt, ≥ 3 tính năng tiếng Việt, giá > 0 (cent USD); ≥ 99% sản phẩm giữ nguyên mã model/số trong bản dịch.
- AC5: Cho trước mẫu 200 sản phẩm chấm tay, Khi so VinAI Translate với LLM, Thì có báo cáo điểm và lựa chọn model dịch được ghi vào data-foundation.
- AC2: Cho trước simulator chạy 5 phiên/phút, Khi xem dashboard phễu, Thì có event sống với `simulated=true` và đơn đi qua saga thật.
- AC3: Cho trước backfill, Khi kiểm Kafka, Thì không có event lịch sử nào bị phát lên topic nghiệp vụ.

## Thiết kế tương tác
Trang và component theo storefront-ui mục 3 và DESIGN_SYSTEM (`ProductCard`, `SearchBar`); checkout một trang tuyến tính theo nguyên tắc Baymard.

## Câu hỏi còn mở
| Câu hỏi | Ai trả lời | Hạn |
|---|---|---|
| ~~Guest checkout ở lát 1?~~ — **Đã quyết:** checkout bắt buộc đăng nhập; guest checkout vào backlog | Chủ dự án | 13/12/2026 |
| ~~Có crawl thêm danh mục Tiki?~~ — **Đã quyết:** bỏ Tiki, dùng Amazon Reviews 2023 (ADR-0012) | Chủ dự án | 13/12/2026 |
| ~~Tỉ giá `USD_VND_RATE`~~ — **Đã quyết:** giữ giá USD, không quy đổi catalog (ADR-0013); dữ liệu đầy đủ đặt trên AWS (ADR-0014) | Chủ dự án | 13/12/2026 |
| Kiểm giấy phép Amazon Reviews 2023, ViSpamReviews, VinAI Translate (AGPL) trước demo công khai | Chủ dự án | Trước demo công khai |
| Ngưỡng AC2 của US-1.1 | Đo bằng bộ truy vấn | Khi có bộ nhãn |

## Không làm
Guest checkout (backlog, ứng viên A/B); nhiều variant màu/cỡ; phí vận chuyển; mã giảm giá (lát 3); đổi trả.
