# PRD — Lát cắt 3: Seller Center

> Trạng thái: Draft · Ngày: 12/12/2026 · Mốc phát hành: lát 3 · PR/FAQ: [seller](../PRFAQ_seller.md) · ROADMAP: [lát 3](../ROADMAP.md)

## Mục tiêu và metric thành công
- Người bán nhỏ tự vận hành shop với trợ lý đề xuất, mọi thay đổi do người bán duyệt.
- Metric (PRFAQ_seller): thời gian đăng một sản phẩm; tỉ lệ đề xuất được chấp nhận không sửa; tỉ lệ ngày hết hàng; sai số dự báo (WQL/MASE) so với seasonal naive.
- Khuyến mãi: doanh thu ròng/user của chính sách uplift so với phát ngẫu nhiên cùng ngân sách (A/B trong simulator).
- Tiền: 0 lần sổ cái lệch với cổng thanh toán; mọi yêu cầu trả có kết quả trong hạn.
- Guardrail: 0 thay đổi giá/tồn kho không qua duyệt; không lộ danh sách khách cho người bán.

## Bối cảnh
Persona P3 (Hùng) không có analyst, tự làm mọi việc. Ngành làm theo hướng trợ lý chủ động đề xuất nhưng chỉ hành động khi người bán duyệt (PRODUCT_RESEARCH 8.2).

## Giả định
- Một số store lớn trong dữ liệu Amazon được gán tài khoản demo; dữ liệu dự báo và uplift là mô phỏng — ghi rõ trên giao diện và báo cáo.
- Tiền giữ, phí sàn và tiền trả người bán đều là giả lập, không nối ngân hàng.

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

### US-3.12 Biết tiền của mọi đơn đang ở đâu · P5 · Bắt buộc · design: ledger-and-payout
**Là** chủ dự án, **tôi muốn** mọi dòng tiền có bút toán kép không sửa được, **để** truy được từng cent. Làm trước US-3.13 và US-3.14.
- AC1: Cho trước đơn đã trả tiền, Khi event thanh toán tới hai lần, Thì sổ cái chỉ có một giao dịch và tổng bút toán bằng 0.
- AC2: Cho trước một bút toán đã ghi, Khi có lệnh sửa hoặc xóa, Thì database từ chối.
- AC3: Cho trước số tiền ở cổng khác sổ cái, Khi chạy đối soát, Thì có cảnh báo kèm danh sách đơn lệch, không tự sửa.

### US-3.13 Nhận tiền bán hàng · P3 · Bắt buộc · design: ledger-and-payout, seller-center
**Là** Hùng, **tôi muốn** thấy tiền đang giữ, có thể rút và đã rút, **để** biết shop thực thu bao nhiêu.
- AC1: Cho trước đơn đã giao, Khi người mua bấm "Đã nhận được hàng" hoặc qua 4 ngày không có yêu cầu trả, Thì đơn `COMPLETED` và tiền trừ phí sàn chuyển sang "có thể rút".
- AC2: Cho trước đơn đã giao còn yêu cầu trả đang mở, Khi qua 4 ngày, Thì đơn chưa hoàn thành và tiền vẫn bị giữ.
- AC3: Cho trước số dư $95, Khi gửi hai lệnh rút $95 cùng lúc, Thì chỉ một lệnh thành công.
- AC4: Cho trước tài khoản của shop khác hoặc token của agent, Khi xem số dư hay rút tiền của shop, Thì bị từ chối.

### US-3.14 Yêu cầu trả hàng · P1 · Bắt buộc · design: returns, ledger-and-payout
**Là** Lan, **tôi muốn** trả một món trong đơn đã giao, **để** lấy lại tiền khi hàng không đúng.
- AC1: Cho trước đơn giao trong 15 ngày, Khi yêu cầu trả một món, Thì có yêu cầu `REQUESTED` với số tiền hoàn đúng giá đã trả của món đó.
- AC2: Cho trước đơn giao quá 15 ngày, Khi yêu cầu trả, Thì bị từ chối kèm lý do.
- AC3: Cho trước đơn có mã giảm giá, Khi trả lần lượt hết các món, Thì tổng tiền hoàn bằng đúng số đã trả.
- AC4: Cho trước đã mua 2 cái, Khi gửi cùng lúc hai yêu cầu trả 2 cái, Thì chỉ một yêu cầu được nhận.

### US-3.15 Xử lý hàng trả · P3 · Bắt buộc · design: returns, seller-center
**Là** Hùng, **tôi muốn** duyệt hoặc từ chối yêu cầu trả và ghi tình trạng hàng, **để** không mất tiền oan và kho đúng.
- AC1: Cho trước yêu cầu mới, Khi quá 2 ngày không trả lời, Thì yêu cầu tự được duyệt.
- AC2: Cho trước hàng trả còn bán được, Khi bấm đã nhận, Thì tồn kho tăng và người mua được hoàn tiền; hàng hỏng thì tồn kho giữ nguyên.
- AC3: Cho trước đơn đã hoàn thành và tiền đã rút, Khi hoàn tiền cho người mua, Thì số dư của shop bị trừ, có thể âm, và không rút được cho tới khi hết âm.

## Thiết kế tương tác
Các trang seller-center mục 3; `AgentPanel` + `ApprovalCard` dùng chung; biểu đồ dự báo có dải p10–p90.

## Câu hỏi còn mở
| Câu hỏi | Ai trả lời | Hạn |
|---|---|---|
| Dạng hàm phản ứng tổng hợp cho simulator | Chủ dự án | Trước US-3.11 |
| Mức phí sàn cho demo | Chủ dự án | Đã chốt 5% (25/12/2026) |
| Có dùng taxonomy Shopify làm khung? | Research khi làm US-3.1 | Đã chốt: mượn cấu trúc, giá trị lấy theo dữ liệu Amazon (25/12/2026) |

## Không làm
Nhiều nhân viên một shop; ngân hàng, thuế, hóa đơn thật; đổi hàng và phí ship trả hàng; giao diện ops cho tranh chấp trả hàng (lát 4); thuộc tính từ ảnh; gom sản phẩm trùng; giá động; combo/mua X tặng Y.
