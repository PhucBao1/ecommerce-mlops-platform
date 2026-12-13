# PRD — Lát cắt 4: Ops Console

> Trạng thái: Draft · Ngày: 12/12/2026 · Mốc phát hành: lát 4 · PR/FAQ: [ops](../PRFAQ_ops.md) · ROADMAP: [lát 4](../ROADMAP.md)

## Mục tiêu và metric thành công
- Ops xử lý ca rủi ro nhanh, đọc kết quả thí nghiệm không sai, hỏi dữ liệu không cần SQL.
- Metric (PRFAQ_ops): thời gian xử lý mỗi ca; precision@50 hàng đợi fraud ≥ 0,5; data agent đúng ≥ 80% trên ~50 câu.
- Guardrail: review rủi ro cao không vào sentiment/gợi ý; data agent không ghi được dữ liệu, không lộ PII; mọi quyết định của ops có nhật ký.

## Bối cảnh
Review là đầu vào của gợi ý, nên review giả làm hỏng gợi ý. Ops hiện chỉ có Grafana/Metabase/Streamlit, không có nơi xử lý ca hay đọc thí nghiệm an toàn.

## Giả định
- Nhãn spam nội dung tiếng Việt có thật (ViSpamReviews); nhãn tấn công theo nhóm thì không → đo trên review giả chèn có kiểm soát; ghi rõ.
- Bảng Gold đủ nhỏ để chép sang Postgres hằng ngày.

## User story

### US-4.1 Chấm rủi ro mọi review mới · P5 · Bắt buộc · design: fraud-detection, review
**Là** chủ dự án, **tôi muốn** mọi review mới được chấm điểm trước khi ảnh hưởng gợi ý, **để** gợi ý không bị thao túng.
- AC1: Cho trước review mới, Khi đo, Thì có điểm rủi ro trong p95 < 5 s.
- AC2: Cho trước review có điểm ở mức giữa hoặc cao, Khi kiểm Feast/sentiment, Thì review đó không được dùng.
- AC3: Cho trước service fraud lỗi, Khi có review mới, Thì review vẫn đăng nhưng không vào sentiment, và có cảnh báo.
- AC4: Cho trước bộ review giả chèn (nhóm tài khoản mới 5 sao, sao chép, chưa mua), Khi đánh giá, Thì báo recall theo từng kiểu và PR-AUC, ghi rõ "dữ liệu chèn".
- AC5: Cho trước tập test ViSpamReviews, Khi đánh giá bộ phân loại nội dung PhoBERT, Thì báo macro-F1 nhị phân và đa lớp, so với baseline bài báo (86,89% / 72,17%).

### US-4.2 Hàng đợi kiểm duyệt có lý do · P4 · Bắt buộc · design: ops-console, fraud-detection
**Là** Trang, **tôi muốn** thấy ca xếp theo rủi ro kèm lý do và xử lý bằng phím tắt, **để** làm nhanh.
- AC1: Cho trước hàng đợi, Khi mở một ca, Thì thấy top đặc trưng đóng góp, lịch sử tài khoản rút gọn, không thấy email/SĐT.
- AC2: Cho trước quyết định Giữ/Ẩn/Đánh dấu, Khi lưu, Thì review đổi trạng thái, phát `review.review.moderated.v1`, ghi nhật ký kèm lý do.
- AC3: Cho trước quyết định của ops ngược với mô hình, Khi lưu, Thì trở thành nhãn cho lần huấn luyện sau.

### US-4.3 Đơn bất thường · P4 · Nên có · design: fraud-detection, ops-console
**Là** Trang, **tôi muốn** thấy đơn có dấu hiệu bất thường, **để** theo dõi.
- AC1: Cho trước nhiều đơn COD giá trị lớn từ tài khoản mới, Khi mô hình chạy, Thì đơn được gắn cờ và hiện trong danh sách; đơn **không** bị chặn tự động.

### US-4.4 Đọc kết quả thí nghiệm an toàn · P4 · Bắt buộc · design: ops-console, tracking-and-experiment
**Là** Trang, **tôi muốn** trang kết quả cảnh báo SRM và guardrail trước con số chính, **để** không kết luận sai.
- AC1: Cho trước thí nghiệm có SRM, Khi mở kết quả, Thì cảnh báo hiện trên cùng và quyết định hiển thị "không dùng được".
- AC2: Cho trước thí nghiệm chưa đủ `min_duration_days`, Khi mở, Thì có cảnh báo "chưa đủ thời gian".
- AC3: Cho trước kết quả, Khi đọc, Thì có hiệu ứng, khoảng tin cậy 95%, guardrail, quyết định theo `decision_rule`, thời điểm cập nhật dữ liệu.

### US-4.5 Hỏi dữ liệu bằng tiếng Việt · P5 · Bắt buộc · design: data-agent
**Là** Bảo, **tôi muốn** hỏi "doanh thu theo danh mục tuần trước" và nhận bảng + biểu đồ, **để** không phải viết SQL.
- AC1: Cho trước câu hỏi, Khi agent xử lý, Thì đề xuất workspace + bảng để xác nhận trước khi sinh SQL.
- AC2: Cho trước kết quả, Khi hiển thị, Thì có SQL đã chạy, bảng, biểu đồ, một câu diễn giải.
- AC3: Cho trước bộ ~50 câu có SQL chuẩn, Khi đánh giá đầu-cuối, Thì ≥ 80% kết quả trùng.

### US-4.6 Data agent không thể phá dữ liệu · P5 · Bắt buộc · design: data-agent
**Là** chủ dự án, **tôi muốn** data agent chỉ đọc được bản sao Gold, **để** không có rủi ro ghi/xóa.
- AC1: Cho trước model sinh `DELETE`/`UPDATE`/nhiều câu lệnh, Khi kiểm, Thì parser từ chối trước khi chạy.
- AC2: Cho trước parser bị vượt qua (test trực tiếp với user DB của agent), Khi chạy câu ghi, Thì Postgres từ chối vì quyền chỉ đọc.
- AC3: Cho trước câu truy vấn chạy quá 10 s, Khi chạy, Thì bị hủy và agent báo lỗi thân thiện.

### US-4.7 Không có PII trong dữ liệu phân tích · P5 · Bắt buộc · design: data-agent, data-foundation
**Là** chủ dự án, **tôi muốn** Gold và bản sao không có tên thật, **để** BI và data agent không lộ dữ liệu cá nhân.
- AC1: Cho trước dbt chạy xong trên nguồn mới, Khi kiểm `dim_customer`, Thì chỉ có ID giả, không có cột tên.
- AC2: Cho trước bản sao Postgres, Khi tìm cột chứa tên/email/SĐT, Thì không có.

### US-4.8 Xử lý yêu cầu dữ liệu cá nhân · P1 · Bắt buộc · design: ops-console, identity-and-auth
**Là** Lan, **tôi muốn** xuất hoặc xóa dữ liệu của mình, **để** thực hiện quyền theo luật bảo vệ dữ liệu cá nhân.
- AC1: Cho trước yêu cầu xuất, Khi admin xử lý, Thì Lan nhận file JSON dữ liệu của mình từ các service.
- AC2: Cho trước yêu cầu xóa, Khi xử lý xong, Thì phát `identity.user.deleted.v1` và trong 30 ngày mọi service đã xóa/ẩn danh dữ liệu của Lan.

## Thiết kế tương tác
Trang ops-console mục 3; `RiskQueueRow`, `ExperimentResult` (DESIGN_SYSTEM).

## Câu hỏi còn mở
| Câu hỏi | Ai trả lời | Hạn |
|---|---|---|
| Ngưỡng hai mức của fraud theo dung lượng xử lý của ops | Chủ dự án | Sau baseline GBDT |
| Bỏ Streamlit cuối lát 4? | Chủ dự án | Cuối lát 4 |

## Không làm
GNN thời gian thực (giai đoạn 2); chặn đơn tự động; xử phạt tài khoản tự động; dashboard tự sinh.
