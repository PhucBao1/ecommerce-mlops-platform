# Nghiên cứu sản phẩm (phần 3): Luồng nghiệp vụ của sàn · Bài báo gốc của các phương pháp

> Ngày lập: 24/12/2026 · Nối tiếp `PRODUCT_RESEARCH.md` (phần 1) và `PRODUCT_RESEARCH_2.md` (phần 2)
> **Hai câu hỏi của phần này:**
> 1. *Các công ty xử lý đơn hàng, tồn kho, thanh toán, hủy, đổi trả, trả tiền người bán và đánh giá như thế nào, còn dự án này khác ở đâu?*
> 2. *Các phương pháp đang dùng trong lát 0–1 bắt nguồn từ bài nào, và mình có dùng đúng như bài đó không?*
>
> **Mức đọc:** 📗 đọc trọn · 📘 đọc một phần · 📙 chỉ abstract, trích đoạn hoặc thông tin xuất bản. Mã `[F#]` là nguồn về luồng nghiệp vụ, `[P#]` là bài báo; bảng đầy đủ ở mục 11.

---

## Mục lục
0. [Tóm tắt](#0-tóm-tắt)
- **Phần I — Luồng nghiệp vụ**
  1. [Một đơn hàng đi qua những bước nào](#1-một-đơn-hàng-đi-qua-những-bước-nào)
  2. [Giữ hàng và tồn kho](#2-giữ-hàng-và-tồn-kho)
  3. [Thanh toán](#3-thanh-toán)
  4. [Hủy đơn](#4-hủy-đơn)
  5. [Đổi trả và trả tiền người bán](#5-đổi-trả-và-trả-tiền-người-bán)
  6. [Báo thay đổi cho service khác](#6-báo-thay-đổi-cho-service-khác)
  7. [Đánh giá sản phẩm](#7-đánh-giá-sản-phẩm)
  8. [Chỗ còn thiếu và đề xuất](#8-chỗ-còn-thiếu-và-đề-xuất)
- **Phần II — Bài báo gốc**
  9. [Phương pháp nào, bài nào, dùng có đúng không](#9-phương-pháp-nào-bài-nào-dùng-có-đúng-không)
10. [Giới hạn](#10-giới-hạn)
11. [Nguồn](#11-nguồn)

---

## 0. Tóm tắt

1. Phần "đặt hàng đến thanh toán" của dự án đi cùng hướng với các công ty: giữ hàng khi khách bấm đặt, khóa chống trùng, không gọi mạng trong transaction, chốt đơn theo thông báo từ server của cổng, có đối soát.
2. Phần **sau khi giao hàng** thì chưa có: đổi trả, giữ tiền rồi trả cho người bán, thu hồi tiền khi trả hàng. Ở Shopee đây là một phần lớn của luồng.
3. Dự án chưa có sổ cái tiền. Uber ghi mọi dòng tiền thành bút toán không sửa được và tổng bằng 0. Nên có sổ cái **trước** khi làm đổi trả và trả tiền người bán.
4. Ba chỗ mình dùng khác bài gốc, đều có lý do hoặc đã ghi là hạn chế: RRF `k = 20` thay vì 60; khoảng tin cậy Fieller thay vì delta; mô hình bấm chuột của simulator (mục 9).

---

# Phần I — Luồng nghiệp vụ

## 1. Một đơn hàng đi qua những bước nào

| Bước | Shopee và các công ty khác | Dự án (lát 1) |
|---|---|---|
| Đặt đơn, chờ trả tiền | Shopee VN: đơn trả trước tự hủy nếu quá hạn; hạn khoảng 12 giờ với thẻ tín dụng, 24 giờ với ví, 72 giờ với chuyển khoản [F1](https://help.shopee.vn/portal/4/article/79473) | `AWAITING_PAYMENT`, tự hủy sau 15 phút |
| Người bán chuẩn bị hàng | Quá hạn giao cho đơn vị vận chuyển 2 ngày thì hệ thống tự hủy và hoàn tiền [F2](https://shopee.vn/blog/cach-huy-don-tren-shopee/) | Chưa có người bán thật; job mô phỏng chuyển trạng thái |
| Đang giao, đã giao | Người mua thấy: chờ thanh toán, chờ giao, đang giao, hoàn thành, đã hủy, trả hàng/hoàn tiền [F3](https://help.shopee.sg/portal/4/article/76732) | `CONFIRMED → SHIPPED → DELIVERED` |
| Hoàn thành | Tách khỏi "đã giao": người mua bấm đã nhận, hoặc hệ thống tự ghi nhận sau vài ngày, lúc đó tiền mới về người bán [F4](https://banhang.shopee.vn/edu/article/10666) | Không có; `DELIVERED` là trạng thái cuối |
| Trả hàng/hoàn tiền | Có luồng riêng, mở cả sau khi đơn hoàn thành [F4](https://banhang.shopee.vn/edu/article/10666), [F5](https://shopee.vn/blog/cach-tra-hang-hoan-tien-tren-shopee/) | Không có |

Điểm đáng chú ý: "đã giao" và "hoàn thành" là **hai mốc khác nhau**. Khoảng giữa là lúc sàn còn giữ tiền.

## 2. Giữ hàng và tồn kho

**Shopify** [F6](https://shopify.engineering/scaling-inventory-reservations) (05/2026)
- *Vấn đề:* giữ hàng nằm ở Redis, sổ tồn kho nằm ở MySQL. Hai hệ thống nên không thể vừa chốt giữ hàng vừa trừ kho trong một bước, dẫn tới bán quá hoặc bán thiếu.
- *Luồng:* giữ hàng khi bắt đầu thanh toán, chỉ trong thời gian ngắn; thanh toán thành công thì trừ kho thật.
- *Giải pháp:* chuyển cả hai về MySQL để dùng chung transaction. Món bán chạy được tách thành nhiều dòng, mỗi dòng một đơn vị, lấy bằng `SELECT … FOR UPDATE SKIP LOCKED`; tối đa 1.000 dòng cho mỗi món ở mỗi kho, hết thì nạp thêm từ sổ tồn kho.
- *Bài học:* nút thắt thật là số kết nối tới database, không phải CPU. Khi chuyển đổi, họ ghi song song hai nơi rồi mới đổi nguồn chính, có công tắc quay lại.
- Phía người bán, tồn kho chia thành: có thể bán, đã cam kết cho đơn, không bán được (hỏng, kiểm định, dự phòng) và đang về [F7](https://help.shopify.com/en/manual/inventory-and-locations/fundamentals/inventory-states).

**Dự án:** `stock` có `on_hand` và `reserved` cùng database với đơn hàng, giữ hàng bằng một câu `UPDATE` có điều kiện trong cùng transaction. Vậy là đúng chỗ Shopify đang hướng tới. Khác biệt: mỗi món là **một dòng**, nên nhiều người mua cùng món sẽ xếp hàng chờ khóa. Load test 50 người mua 10 cái cho đúng 10 đơn; chưa đo ở mức flash sale. Chưa cần tách dòng khi chưa có số đo cho thấy khóa là nút thắt.

## 3. Thanh toán

| Quy tắc | Công ty | Dự án |
|---|---|---|
| Khóa chống trùng, dùng lại khi thử lại | Airbnb: mỗi yêu cầu một khóa, khóa lưu trước khi gọi, nội dung không được đổi giữa các lần [F8](https://medium.com/airbnb-engineering/avoiding-double-payments-in-a-distributed-payments-system-2981f6b070bb). Shopify: một khóa cho mỗi lần thử trả/hoàn, hiệu lực khoảng 24 giờ [F9](https://shopify.engineering/building-resilient-payment-systems) | Có. Khóa chiếm bằng ràng buộc UNIQUE, khác nội dung → 409, giữ 24 giờ |
| Không gọi mạng trong transaction | Airbnb chia ba pha: ghi ý định → gọi mạng → ghi kết quả. Trộn lẫn làm cạn kết nối database [F8](https://medium.com/airbnb-engineering/avoiding-double-payments-in-a-distributed-payments-system-2981f6b070bb) | Có. Checkout commit xong mới gọi `payment-sim`, rồi mở transaction mới |
| Phân loại lỗi thử lại được hay không | Airbnb: lỗi hạ tầng (5xx) thử lại được, lỗi dữ liệu (4xx) thì không; phân loại sai có thể trả tiền hai lần hoặc kẹt mãi | Có một phần: cổng bận → 503 kèm `Retry-After`, gửi lại cùng khóa là làm tiếp |
| Đọc khóa từ database chính | Airbnb: đọc từ bản sao trễ vài giây có thể gây trả tiền hai lần | Chỉ có một database, nên chưa gặp. Cần nhớ khi thêm bản sao |
| Timeout và ngắt mạch | Shopify gợi ý bắt đầu với 1 giây kết nối, 5 giây đọc; ngắt mạch theo từng cổng và quốc gia [F9](https://shopify.engineering/building-resilient-payment-systems) | Có timeout 3–5 giây. **Chưa có ngắt mạch** |
| Kết quả lấy từ đâu | VNPay: Return URL chỉ để hiển thị, đơn cập nhật ở IPN; gửi lại tối đa 10 lần, cách 5 phút, tới khi nhận mã `00` hoặc `02` [F10](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) | Có, cùng cách. IPN giả lập gửi tối đa 3 lần; mất hẳn thì job hết hạn tự hỏi trạng thái cuối |
| Đối soát | Shopify so từng giao dịch và cả số tổng với đối tác, tự sửa phần sửa được [F9](https://shopify.engineering/building-resilient-payment-systems) | Có một phần: mỗi ngày so **trạng thái** đơn với thanh toán trong 2 ngày gần nhất rồi báo lệch. Chưa so số tiền, chưa so tổng |
| Lúc nào trừ tiền | Amazon xin ngân hàng giữ tiền khi đặt, trừ khi gửi hàng [F11](https://digprjsurvey.amazon.com/csad/help/node/GCSEVDU4VHLPD4VX). Stripe hỗ trợ giữ rồi trừ sau; thẻ trực tuyến thường giữ được 5–7 ngày, trừ một phần thì phần còn lại được nhả [F12](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method) | Trừ ngay khi đặt, giống luồng của VNPay. Hủy trước khi gửi thì hoàn tiền |
| Ghi sổ tiền | Uber: mỗi lần tiền đi là một tập bút toán có tổng bằng 0, không sửa được; muốn điều chỉnh thì ghi bút toán mới [F13](https://www.uber.com/blog/ubers-payments-platform) | **Chưa có.** Chỉ có bảng thanh toán và lịch sử trạng thái đơn |

Airbnb báo độ nhất quán của thanh toán đạt 99,999% sau khi dùng thư viện này, trong lúc khối lượng thanh toán hằng năm tăng gấp đôi (số tự công bố).

## 4. Hủy đơn

- **Shopee VN** [F2](https://shopee.vn/blog/cach-huy-don-tren-shopee/): chưa giao cho đơn vị vận chuyển thì hủy được xử lý tự động, không cần người bán duyệt. Đang vận chuyển thì chỉ một số đơn được yêu cầu, một lần mỗi đơn, và Shopee cùng bên vận chuyển quyết định; trả lời trong 48 giờ.
- **Dự án:** hủy được tới trước `SHIPPED`, tự động, nhả hàng và hoàn tiền. Khớp với trường hợp đầu. Không cho hủy khi đang giao.

## 5. Đổi trả và trả tiền người bán

**Shopee VN**
1. Sàn giữ tiền của người mua. Tiền ghi vào số dư người bán khi người mua bấm đã nhận hàng, hoặc vào ngày thứ 4 sau khi giao mà không có yêu cầu trả, hoặc khi yêu cầu trả đã xử lý xong. Đơn nghi gian lận có thể bị giữ tới 15 ngày [F4](https://banhang.shopee.vn/edu/article/10666).
2. Người mua thường có 15 ngày sau khi giao để yêu cầu trả hàng; đồ tươi và đông lạnh chỉ 24 giờ [F5](https://shopee.vn/blog/cach-tra-hang-hoan-tien-tren-shopee/).
3. Hai hạn trên **chồng nhau**: tiền có thể đã về người bán khi người mua yêu cầu trả. Khi đó Shopee trừ lại từ số dư người bán [F4](https://banhang.shopee.vn/edu/article/10666).
4. Yêu cầu trả gồm: chọn món, lý do, trả hàng hay chỉ hoàn tiền, bằng chứng. Phản hồi thường trong 3–5 ngày làm việc. Tiền về nhanh hay chậm tùy phương thức: ví khoảng 24 giờ, thẻ tín dụng 7–14 ngày [F5](https://shopee.vn/blog/cach-tra-hang-hoan-tien-tren-shopee/).
5. Với gian hàng Mall tự xử lý đơn, hàng trả đi thẳng về người bán; người bán có 2 ngày để khiếu nại và phải có bằng chứng mở hàng [F14](https://banhang.shopee.vn/edu/article/22227).
6. Phí sàn được trừ theo đơn thành công; đơn hủy hoặc trả toàn bộ thì không tính phí cố định [F4](https://banhang.shopee.vn/edu/article/10666).

**Dự án:** chưa có phần nào. Hoàn tiền chỉ xảy ra khi hủy trước lúc gửi hàng, và luôn hoàn cả đơn.

## 6. Báo thay đổi cho service khác

**Zalando** [F15](https://engineering.zalando.com/posts/2022/02/transactional-outbox-with-aws-lambda-and-dynamodb.html): ghi database rồi mới gửi event là hai việc riêng, một trong hai có thể hỏng. Nếu mỗi bên sẵn sàng 99,9% thì cả hai cùng lúc chỉ còn 99,8%. Họ ghi event vào outbox trong cùng transaction; lỗi gửi thì thử lại, rồi vào hàng chờ lỗi và gửi lại định kỳ. Thứ tự event **không** được đảm bảo.

**Dự án:** cùng mẫu outbox (PostgreSQL + relay thay cho DynamoDB Streams + Lambda), consumer chống trùng, lỗi vào `<topic>.dlq`. Chưa có job tự gửi lại từ DLQ.

## 7. Đánh giá sản phẩm

- **Tính sao:** Amazon dùng mô hình thay cho trung bình cộng; đánh giá mới và đánh giá của người đã mua có trọng số cao hơn, công thức không công bố [F16](https://www.aboutamazon.com/news/retail/amazon-customer-reviews-star-ratings).
- **Kiểm trước khi đăng:** Amazon cho AI kiểm mọi đánh giá trước khi hiển thị; phần lớn đăng ngay, chắc chắn giả thì chặn, nghi ngờ thì có người điều tra [F17](https://www.aboutamazon.com/news/policy-news-views/how-ai-spots-fake-reviews-amazon).
- **Dự án:** chỉ người có đơn đã giao mới viết được, chặn agent viết. Sao là trung bình cộng, và đánh giá hiện ngay không qua kiểm. Phát hiện đánh giá giả đã nằm trong kế hoạch lát 4.

## 8. Chỗ còn thiếu và đề xuất

Mục 1, 2, 3 và 5 đã vào [PRD lát 3](docs/product/prd/slice-3.md) (US-3.12–3.15). Các mục còn lại là đề xuất.

| # | Còn thiếu | Vì sao đáng làm | Đề xuất |
|---|---|---|---|
| 1 | Sổ cái tiền (bút toán kép, không sửa) | Là nền cho mục 2 và 3; hiện không trả lời được "tiền của đơn này đang ở đâu" | Lát 3, làm trước |
| 2 | Trạng thái hoàn thành, giữ tiền, trả tiền người bán, phí sàn | Có Seller Center mà không có doanh thu thật thì thiếu phần người bán quan tâm nhất | Lát 3 |
| 3 | Đổi trả, hoàn một phần, thu hồi từ người bán | Mọi sàn đều có; cũng là nguồn dữ liệu cho phát hiện gian lận | Lát 3 phần luồng, lát 4 phần duyệt và gian lận |
| 4 | Ngắt mạch khi gọi cổng thanh toán | Cổng chậm có thể kéo cả checkout chậm theo | Việc nhỏ, trước khi nối VNPay ở lát 5 |
| 5 | Đối soát số tiền và số tổng | Hiện lệch số tiền sẽ không bị phát hiện ở bước đối soát | Việc nhỏ, cùng mục 1 |
| 6 | Sao có trọng số | Trung bình cộng dễ bị kéo bởi vài đánh giá cũ | Lát 4, cùng kiểm duyệt |
| 7 | Tách dòng tồn kho cho món bán chạy | Chỉ khi load test cho thấy khóa là nút thắt | Chưa làm |
| 8 | Giữ tiền trước, trừ khi gửi hàng; giao nhiều kiện | Cổng Việt Nam dự định dùng (VNPay PAY) là trả ngay; dự án chưa có giao nhiều kiện | Không làm |

---

# Phần II — Bài báo gốc

## 9. Phương pháp nào, bài nào, dùng có đúng không

| Phương pháp trong dự án | Bài gốc | Bài nói gì | Dự án dùng thế nào |
|---|---|---|---|
| Gộp từ khóa + vector bằng RRF | [P1](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf) | Cộng `1/(k + hạng)` của từng danh sách; `k = 60` gần tốt nhất trên thí nghiệm thử, nhưng lựa chọn này không nhạy | `k = 20`, vector có trọng số 2, chọn bằng đo trên một nửa bộ truy vấn. Trọng số theo nhánh là phần thêm, không có trong bài gốc |
| Embedding tìm kiếm | [P2](https://arxiv.org/abs/2402.05672) | Họ E5 đa ngôn ngữ, học tương phản trên khoảng 1 tỉ cặp văn bản | Dùng bản `small` có sẵn, không train lại |
| Gợi ý hai bước (lấy ứng viên rồi xếp hạng) | [P3](https://research.google/pubs/pub45530) | YouTube tách mô hình lấy ứng viên và mô hình xếp hạng | Mới có bước lấy ứng viên và lọc; chưa có mô hình xếp hạng riêng |
| Two-tower | [P4](https://research.google/pubs/sampling-bias-corrected-neural-modeling-for-large-corpus-item-recommendations/) | Lấy âm trong batch bị lệch khi độ phổ biến phân bố lũy thừa, cần sửa theo tần suất | **Không cần phần sửa lệch**: catalog 20.000 sản phẩm nên softmax trên toàn bộ. Khi catalog lớn và phải lấy mẫu âm thì phải thêm |
| Baseline thịnh hành theo cửa sổ thời gian | [P5](https://arxiv.org/abs/2005.13829) | Trên dữ liệu phim, độ phổ biến gần đây hơn độ phổ biến toàn thời gian 70–83% | Cùng ý: so với cửa sổ 30/90/365 ngày, không so với tổng mọi thời điểm. Nhờ vậy mức hơn 29% của model là so với baseline mạnh |
| Sản phẩm mua kèm | [P6](https://ieeexplore.ieee.org/document/1167344) | Lọc cộng tác theo cặp sản phẩm của Amazon | Đếm mua chung, tối thiểu 5 người. Cùng hướng; chưa đọc được bài nên chưa so công thức |
| Dữ liệu | [P7](https://arxiv.org/abs/2403.03952) | Bộ Amazon Reviews 2023 | Nguồn catalog, đánh giá và tương tác |
| Phương sai của metric tỉ lệ | [P8](https://arxiv.org/abs/1803.06336) | Khi đơn vị chia nhóm khác đơn vị tính metric, dùng phương pháp delta | Đúng như bài: tính theo `anonymous_id` |
| Khoảng tin cậy của % thay đổi | [P8](https://arxiv.org/abs/1803.06336), [P9](https://www.jstor.org/stable/2984043) | P8 khuyên dùng delta có sửa lệch vì đơn giản; Fieller có thể đúng hơn khi mẫu nhỏ, mẫu lớn thì gần như nhau | **Chọn Fieller**, khác khuyến nghị của P8. Lý do: thí nghiệm ở đây có thể ít mẫu, và khoảng delta từng mâu thuẫn với p-value |
| Kiểm lệch tỉ lệ mẫu (SRM) | [P10](https://doi.org/10.1145/3292500.3330722) | Kiểm bằng chi-square; khoảng 6% thí nghiệm ở Microsoft bị lệch | Đúng như bài. Ngưỡng `p < 0,0005` lấy từ [bài viết của Microsoft](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/), là mức họ tự dùng chứ không phải khuyến nghị chung |
| Interleaving (chưa làm) | [P11](https://www.microsoft.com/en-us/research/?p=162219) | Trộn hai bảng xếp hạng cho cùng một người; khớp với đánh giá thủ công | Để dành cho so sánh ranker khi ít traffic |
| Hành vi bấm của simulator | [P12](https://www.microsoft.com/en-us/research/?p=156688) | Mô hình tầng (xem từ trên xuống, dừng ở kết quả đầu tiên đáng bấm) khớp nhất ở các vị trí đầu; mô hình chỉ giảm chú ý theo vị trí thì khớp kém | **Trộn cả hai**: xem từ trên xuống và dừng ở lần bấm đầu, cộng thêm giảm chú ý `1/(1 + 0,35·i)`. Hệ số chọn tay, chưa khớp với dữ liệu nào |
| Saga khi đặt hàng | [P13](https://www.cs.princeton.edu/research/techreps/598) | Chia giao dịch dài thành nhiều giao dịch nhỏ, hỏng giữa chừng thì chạy bước bù | Đúng ý. Bước bù là nhả hàng và hoàn tiền. Bài gốc nói về một database, phần nhiều service theo [microservices.io](https://microservices.io/patterns/data/saga.html) |

**Phần không có bài gốc, do dự án tự chọn:** cách khớp truy vấn tiếng Việt với catalog tiếng Anh, thời gian giữ hàng 15 phút, trọng số RRF, các hệ số của simulator, ngưỡng guardrail.

---

## 10. Giới hạn

- Phần Shopee lấy từ trang hướng dẫn và blog của chính họ, không phải văn bản điều khoản. Trang trạng thái đơn [F3] là của Shopee Singapore. Chính sách đổi thường xuyên; các con số đúng theo trang tại ngày lập file.
- Trang Shopee Mall [F14] cập nhật 22/09/2025 và chỉ áp dụng cho gian hàng Mall. Bảng hạn thanh toán [F1] dễ đọc nhầm hàng: thẻ tín dụng 12 giờ, ví 24 giờ và chuyển khoản 72 giờ là rõ, các loại thẻ khác thì không chắc.
- Trang trợ giúp chính của Amazon không mở được, nên [F11] đọc ở một địa chỉ khác của Amazon.
- Không tìm được mô tả của công ty nào về việc cộng lại tồn kho khi hủy hoặc trả hàng. Bài của Shopify cũng không nói giữ hàng bao lâu hay làm gì khi thanh toán thất bại.
- Chưa tìm hiểu Tiki, Lazada và TikTok Shop.
- Số liệu hiệu quả đều do công ty tự công bố.
- Phần lớn nguồn 📗 đọc qua công cụ đọc web có tóm tắt; bài Airbnb và hai trang người bán Shopee đọc trực tiếp trên trình duyệt. Với P1, P5, P8, P10 đã mở PDF và kiểm đúng đoạn được dẫn, chưa đọc trọn.

---

## 11. Nguồn

### Luồng nghiệp vụ
| Mã | Nguồn | Ngày | Mức đọc |
|---|---|---|---|
| F1 | [Shopee VN — hạn thanh toán đơn trả trước](https://help.shopee.vn/portal/4/article/79473) | không ghi | 📗 |
| F2 | [Shopee VN — cách hủy đơn](https://shopee.vn/blog/cach-huy-don-tren-shopee/) | 19/03/2026 | 📗 |
| F3 | [Shopee SG — trạng thái đơn](https://help.shopee.sg/portal/4/article/76732) | không ghi | 📗 |
| F4 | [Shopee VN — câu hỏi về thanh toán cho người bán](https://banhang.shopee.vn/edu/article/10666) | 23/12/2026 | 📘 |
| F5 | [Shopee VN — trả hàng, hoàn tiền](https://shopee.vn/blog/cach-tra-hang-hoan-tien-tren-shopee/) | 15/09/2026 | 📗 |
| F6 | [Shopify — Scaling inventory reservations](https://shopify.engineering/scaling-inventory-reservations) | 12/05/2026 | 📗 |
| F7 | [Shopify — Inventory states](https://help.shopify.com/en/manual/inventory-and-locations/fundamentals/inventory-states) | không ghi | 📗 |
| F8 | [Airbnb — Avoiding double payments (Chew, Khisti)](https://medium.com/airbnb-engineering/avoiding-double-payments-in-a-distributed-payments-system-2981f6b070bb) | 16/04/2019 | 📗 |
| F9 | [Shopify — 10 tips for building resilient payment systems (de Water)](https://shopify.engineering/building-resilient-payment-systems) | 28/07/2022 | 📗 |
| F10 | [VNPay sandbox — Thanh toán PAY](https://sandbox.vnpayment.vn/apis/docs/thanh-toan-pay/pay.html) | không ghi | 📘 |
| F11 | [Amazon — khi nào trừ tiền](https://digprjsurvey.amazon.com/csad/help/node/GCSEVDU4VHLPD4VX) | không ghi | 📗 |
| F12 | [Stripe — Place a hold on a payment method](https://docs.stripe.com/payments/place-a-hold-on-a-payment-method) | không ghi | 📗 |
| F13 | [Uber — 10 years of Uber's payments platform](https://www.uber.com/blog/ubers-payments-platform) | 06/08/2026 | 📗 |
| F14 | [Shopee VN — trả hàng cho Shopee Mall](https://banhang.shopee.vn/edu/article/22227) | 22/09/2025 | 📘 |
| F15 | [Zalando — Transactional outbox](https://engineering.zalando.com/posts/2022/02/transactional-outbox-with-aws-lambda-and-dynamodb.html) | 02/2022 | 📗 |
| F16 | [Amazon — cách tính điểm sao](https://www.aboutamazon.com/news/retail/amazon-customer-reviews-star-ratings) | không ghi | 📗 |
| F17 | [Amazon — AI phát hiện đánh giá giả](https://www.aboutamazon.com/news/policy-news-views/how-ai-spots-fake-reviews-amazon) | không ghi | 📗 |

### Bài báo
| Mã | Bài | Mức đọc |
|---|---|---|
| P1 | Cormack, Clarke, Büttcher — [*Reciprocal Rank Fusion outperforms Condorcet and individual Rank Learning Methods*](https://plg.uwaterloo.ca/~gvcormac/cormacksigir09-rrf.pdf), SIGIR 2009 | 📘 |
| P2 | Wang và cộng sự — [*Multilingual E5 Text Embeddings*](https://arxiv.org/abs/2402.05672), 2024 | 📙 |
| P3 | Covington, Adams, Sargin — [*Deep Neural Networks for YouTube Recommendations*](https://research.google/pubs/pub45530), RecSys 2016 | 📙 |
| P4 | Yi và cộng sự — [*Sampling-Bias-Corrected Neural Modeling for Large Corpus Item Recommendations*](https://research.google/pubs/sampling-bias-corrected-neural-modeling-for-large-corpus-item-recommendations/), RecSys 2019 | 📙 |
| P5 | Ji, Sun, Zhang, Li — [*A Re-visit of the Popularity Baseline in Recommender Systems*](https://arxiv.org/abs/2005.13829), SIGIR 2020 | 📘 |
| P6 | Linden, Smith, York — [*Amazon.com Recommendations: Item-to-Item Collaborative Filtering*](https://ieeexplore.ieee.org/document/1167344), IEEE Internet Computing 7(1), 2003 | 📙 (chỉ thông tin xuất bản) |
| P7 | Hou và cộng sự — [bài giới thiệu Amazon Reviews 2023](https://arxiv.org/abs/2403.03952), 2024 | 📙 |
| P8 | Deng, Knoblich, Lu — [*Applying the Delta Method in Metric Analytics*](https://arxiv.org/abs/1803.06336), KDD 2018 | 📘 |
| P9 | Fieller — [*Some Problems in Interval Estimation*](https://www.jstor.org/stable/2984043), JRSS B 16(2), 1954 | 📙 (dẫn qua P8) |
| P10 | Fabijan và cộng sự — [*Diagnosing Sample Ratio Mismatch in Online Controlled Experiments*](https://doi.org/10.1145/3292500.3330722), KDD 2019 | 📘 |
| P11 | Chapelle, Joachims, Radlinski, Yue — [*Large-Scale Validation and Analysis of Interleaved Search Evaluation*](https://www.microsoft.com/en-us/research/?p=162219), ACM TOIS 30, 2012 | 📙 |
| P12 | Craswell, Zoeter, Taylor, Ramsey — [*An Experimental Comparison of Click Position-Bias Models*](https://www.microsoft.com/en-us/research/?p=156688), WSDM 2008 | 📙 |
| P13 | Garcia-Molina, Salem — [*Sagas*](https://www.cs.princeton.edu/research/techreps/598), SIGMOD 1987 | 📙 |
