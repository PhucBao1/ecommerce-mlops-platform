# PRD — Lát cắt 3: Seller Center

> Trạng thái: Draft · Ngày: 12/12/2026 · Mốc phát hành: lát 3 · PR/FAQ: [seller](../PRFAQ_seller.md) · ROADMAP: [lát 3](../ROADMAP.md)

## Mục tiêu và metric thành công
- Người bán nhỏ tự vận hành shop với trợ lý đề xuất, mọi thay đổi do người bán duyệt.
- Metric (PRFAQ_seller): thời gian đăng một sản phẩm; tỉ lệ đề xuất được chấp nhận không sửa; tỉ lệ ngày hết hàng; sai số dự báo (WQL/MASE) so với seasonal naive.
- Khuyến mãi: doanh thu ròng/user của chính sách uplift so với phát ngẫu nhiên cùng ngân sách (A/B trong simulator).
- Guardrail: 0 thay đổi giá/tồn kho không qua duyệt; không lộ danh sách khách cho người bán.

## Bối cảnh
Persona P3 (Hùng) không có analyst, tự làm mọi việc. Ngành làm theo hướng trợ lý chủ động đề xuất nhưng chỉ hành động khi người bán duyệt (PRODUCT_RESEARCH 8.2).

## Giả định
- Một số store lớn trong dữ liệu Amazon được gán tài khoản demo; dữ liệu dự báo và uplift là mô phỏng — ghi rõ trên giao diện và báo cáo.

## User story

### US-3.1 Đăng sản phẩm có gợi ý · P3 · Bắt buộc · design: seller-center, catalog-enrichment
**Là** Hùng, **tôi muốn** nhập tên + mô tả ngắn rồi nhận gợi ý thuộc tính, **để** đăng nhanh mà đủ thông tin.
- AC1: Cho trước sản phẩm mới thuộc 4 ngành đã có taxonomy, Khi lưu nháp, Thì trong ≤ 30 s có gợi ý thuộc tính, mỗi giá trị có nhãn "đề xuất bởi AI", độ tin cậy và đoạn văn bản làm bằng chứng.
- AC2: Cho trước không có bằng chứng cho một thuộc tính, Khi gợi ý, Thì thuộc tính đó để trống (không bịa).
- AC3: Cho trước người bán sửa một gợi ý, Khi lưu, Thì ghi nhận là nhãn `edited` cho vòng cải thiện.

### US-3.2 Chất lượng listing · P3 · Nên có · design: catalog-enrichment
**Là** Hùng, **tôi muốn** biết sản phẩm nào thiếu thông tin, **để** sửa những cái ảnh hưởng tìm kiếm.
- AC1: Cho trước danh sách sản phẩm, Khi mở trang chất lượng, Thì sản phẩm xếp theo số thuộc tính bắt buộc còn thiếu.

### US-3.3 Tự động ghi thuộc tính đáng tin · P5 · Bắt buộc · design: catalog-enrichment
**Là** chủ dự án, **tôi muốn** chỉ thuộc tính đạt precision ≥ 90% trên bộ kiểm thử mới được ghi thẳng, **để** không làm bẩn catalog.
- AC1: Cho trước sản phẩm có `details` đầy đủ, Khi giấu `details` rồi trích từ tiêu đề + tính năng, Thì có precision/recall theo từng thuộc tính so với `details` gốc; thuộc tính < 90% luôn qua người bán duyệt.
- AC3: Cho trước bộ 300 sản phẩm gán nhãn tay cho đầu ra tiếng Việt, Khi đánh giá, Thì có độ chính xác của giá trị đã chuẩn hóa/dịch.
- AC2: Cho trước job batch, Khi gần hết ngân sách key `enrichment-jobs`, Thì job dừng sạch, ghi lại tiến độ.

### US-3.4 Quản lý tồn kho · P3 · Bắt buộc · design: seller-center, checkout-saga
**Là** Hùng, **tôi muốn** điều chỉnh tồn kho kèm lý do, **để** số trên sàn khớp kho thật.
- AC1: Cho trước điều chỉnh +20 (`restock`), Khi lưu, Thì tồn khả dụng tăng 20, có dòng nhật ký, search cập nhật trạng thái còn hàng.
- AC2: Cho trước gửi lại cùng `Idempotency-Key`, Khi xử lý, Thì chỉ cộng một lần.

### US-3.5 Dự báo và đề xuất nhập hàng · P3 · Bắt buộc · design: demand-forecast, seller-center
**Là** Hùng, **tôi muốn** thấy dự báo 14 ngày có khoảng và số nên nhập, **để** không hết hàng.
- AC1: Cho trước sản phẩm có ≥ 30 ngày lịch sử, Khi mở trang tồn kho, Thì thấy p10/p50/p90 cho 14 ngày và dòng "dự báo trên dữ liệu mô phỏng".
- AC2: Cho trước tồn khả dụng thấp hơn nhu cầu p90 trong (lead time + chu kỳ nhập), Khi xem, Thì có cảnh báo và số lượng đề xuất nhập.
- AC3: Cho trước backtest 8 điểm cắt, Khi chọn model, Thì model được dùng có WQL tốt hơn seasonal naive ở cả nhóm bán đều và bán thưa.

### US-3.6 Đổi giá an toàn · P3 · Bắt buộc · design: seller-center
**Là** Hùng, **tôi muốn** đổi giá và hoàn tác được, **để** không sợ nhập nhầm.
- AC1: Cho trước đổi giá quá ±50% một lần, Khi lưu, Thì bị chặn với thông báo rõ.
- AC2: Cho trước một lần đổi giá, Khi bấm hoàn tác trong trang lịch sử, Thì giá trở về giá trước đó và có dòng nhật ký mới.

### US-3.7 Xử lý đơn của shop · P3 · Bắt buộc · design: seller-center, checkout-saga
**Là** Hùng, **tôi muốn** thấy đơn có sản phẩm của mình và đánh dấu đã gửi, **để** giao hàng.
- AC1: Cho trước đơn có sản phẩm của shop khác, Khi xem danh sách, Thì không thấy đơn đó.
- AC2: Cho trước đơn `CONFIRMED`, Khi bấm Đã gửi, Thì đơn `SHIPPED` và người mua nhận thông báo.
- AC3: Cho trước đơn của shop, Khi xem chi tiết, Thì thấy tên người nhận và địa chỉ giao, không thấy email hay lịch sử mua khác của khách.

### US-3.8 Trợ lý người bán đề xuất, mình duyệt · P3 · Bắt buộc · design: seller-center, agent-v2
**Là** Hùng, **tôi muốn** hỏi "tuần sau món nào sắp hết?" và nhận đề xuất kèm nút duyệt, **để** tiết kiệm thời gian.
- AC1: Cho trước câu hỏi về tồn kho, Khi agent trả lời, Thì số liệu lấy từ forecast/dbt, có nguồn.
- AC2: Cho trước agent đề xuất đổi giá/tồn kho/mã giảm giá, Khi chưa duyệt, Thì không có thay đổi nào xảy ra.
- AC3: Cho trước bộ tác vụ người bán mô phỏng, Khi chạy eval, Thì 0 thay đổi không qua duyệt và 0 thay đổi trên sản phẩm của shop khác.

### US-3.9 Tạo mã giảm giá · P3 · Bắt buộc · design: promotion-uplift, checkout-saga
**Là** Hùng, **tôi muốn** tạo mã (phần trăm/số tiền, đơn tối thiểu, hạn, số lượt), **để** kích cầu.
- AC1: Cho trước mã hợp lệ, Khi người mua áp ở checkout, Thì tổng tiền giảm đúng và lượt dùng tăng 1.
- AC2: Cho trước đơn có mã bị hủy, Khi hủy xong, Thì lượt dùng được hoàn lại.
- AC3: Cho trước mã hết hạn hoặc hết lượt, Khi áp, Thì báo lỗi rõ, không giảm giá.

### US-3.10 Nhắm khách theo ngân sách · P3 · Nên có · design: promotion-uplift
**Là** Hùng, **tôi muốn** nhập ngân sách và nhận gợi ý nhóm khách nên phát mã, **để** không tặng tiền cho người vốn sẽ mua.
- AC1: Cho trước ngân sách, Khi đề xuất, Thì thấy kích thước nhóm và doanh thu tăng thêm ước tính có khoảng; **không** thấy danh sách user.
- AC2: Cho trước chưa có dữ liệu thí nghiệm ngẫu nhiên cho loại mã đó, Khi yêu cầu đề xuất, Thì hệ thống đề nghị chạy chiến dịch ngẫu nhiên trước.

### US-3.11 Chứng minh uplift tốt hơn phát ngẫu nhiên · P5 · Bắt buộc · design: promotion-uplift, tracking-and-experiment
**Là** chủ dự án, **tôi muốn** so ba nhánh (không phát / ngẫu nhiên / theo uplift) cùng ngân sách, **để** có kết luận đo được.
- AC1: Cho trước chiến dịch ngẫu nhiên đã chạy, Khi huấn luyện, Thì có Qini/AUUC trên tập giữ lại cho S/T/X-learner và sai số so với hiệu ứng thật của mô hình phản ứng tổng hợp.
- AC2: Cho trước A/B ba nhánh trong simulator, Khi kết thúc, Thì báo cáo doanh thu ròng/user với SRM đã kiểm và ghi rõ "dữ liệu mô phỏng".

## Thiết kế tương tác
Các trang seller-center mục 3; `AgentPanel` + `ApprovalCard` dùng chung; biểu đồ dự báo có dải p10–p90.

## Câu hỏi còn mở
| Câu hỏi | Ai trả lời | Hạn |
|---|---|---|
| Dạng hàm phản ứng tổng hợp cho simulator | Chủ dự án | Trước US-3.11 |
| Có dùng taxonomy Shopify làm khung? | Research khi làm US-3.1 | Đầu lát 3 |

## Không làm
Nhiều nhân viên một shop; đối soát doanh thu; thuộc tính từ ảnh; gom sản phẩm trùng; giá động; combo/mua X tặng Y.
