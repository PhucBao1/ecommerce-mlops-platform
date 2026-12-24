# Nghiên cứu sản phẩm (phần 4): Cold start, các vấn đề quanh mô hình và thuật toán nên thử

> Ngày lập: 24/12/2026 · Nối tiếp [phần 3](PRODUCT_RESEARCH_3.md)
> **Hai câu hỏi của phần này:**
> 1. *Các công ty xử lý hàng mới, người mới và những vấn đề tương tự như thế nào?*
> 2. *Thuật toán nào đáng thay vào tìm kiếm, gợi ý, A/B và dự báo của dự án?*
>
> **Mức đọc:** 📗 đọc trọn · 📘 đọc một phần · 📙 chỉ abstract, trích đoạn hoặc tóm tắt của người khác. Mã `[A#]` xem mục 8. Số liệu hiệu quả đều do công ty hoặc tác giả tự công bố.

## Mục lục
0. [Tóm tắt](#0-tóm-tắt)
1. [Hàng mới](#1-hàng-mới)
2. [Người mới](#2-người-mới)
3. [Những vấn đề khác cùng loại](#3-những-vấn-đề-khác-cùng-loại)
4. [Dự án đang xử lý tới đâu](#4-dự-án-đang-xử-lý-tới-đâu)
5. [Đã thử trên dữ liệu của dự án](#5-đã-thử-trên-dữ-liệu-của-dự-án)
6. [Đề xuất](#6-đề-xuất)
7. [Giới hạn](#7-giới-hạn)
8. [Nguồn](#8-nguồn)

---

## 0. Tóm tắt

1. Cold start chỉ là một trong nhóm vấn đề mà mô hình học từ hành vi nào cũng gặp. Các vấn đề đó và cách các công ty xử lý nằm ở mục 1–3.
2. **Người mới:** cách hiện tại đang tốt. Có một sản phẩm trong lịch sử là đã hơn hàng thịnh hành 14%.
3. **Hàng mới:** đang thiếu. Hàng thêm sau lúc train không bao giờ được gợi ý. Thử nghiệm cho thấy đoán đúng người mua hàng mới tốt gấp khoảng 6 lần chọn ngẫu nhiên, nhưng phải **dành chỗ** thì hàng mới mới lên được 20 món đầu, và việc đó làm Recall chung giảm khoảng 4%.
4. **Thuật toán mới:** EASE kém hơn bản đang dùng; attention và cách gộp điểm mới trong tìm kiếm chưa đủ khác biệt để thay. Giữ nguyên bản đang chạy.
5. Việc đáng làm nhất là sửa luồng quanh mô hình (hàng mới, hàng thịnh hành theo lượt mua thật), không phải đổi mô hình.

---

## 1. Hàng mới

Mô hình học từ hành vi nên hàng chưa ai xem bị xếp thấp, bị xếp thấp nên không ai xem. Ở Alibaba, 41,1% hàng mới không đạt nổi 10 lượt hiện mỗi ngày sau 30 ngày [A3]. Có bốn cách xử lý, thường dùng chồng lên nhau:

| Cách | Làm thế nào | Ai làm, kết quả |
|---|---|---|
| **Đoán số liệu còn thiếu từ hàng giống nó** | Lấy trung bình hành vi của các sản phẩm tương tự, điền vào chỗ trống của hàng mới | Airbnb: trung bình các nhà gần đó, cùng sức chứa; đặt phòng của nhà mới +14%, toàn sàn +0,38% [A1]. Amazon: trung bình tốc độ bán của hàng thay thế, lấy số lớn hơn giữa số đó và số thật; doanh số hàng mới +0,35% [A4] |
| **Đoán trước rồi sửa dần theo dữ liệu thật** (empirical Bayes) | Đặc điểm sản phẩm cho ra phân phối ban đầu của tỉ lệ bấm; có lượt hiện thì cập nhật | Amazon Search: lượt mua hàng mới +11,14%, tổng lượt mua +0,08% [A2]. Apple thêm lấy mẫu Thompson: tương tác với hàng mới +10,60% [A5] |
| **Cấp lượt hiện theo từng vòng** | Hàng mới được một lượng hiện nhỏ; tỉ lệ bấm đạt so với danh mục thì lên vòng sau với lượng lớn hơn, không đạt thì dừng | Alibaba (AliBoost): hàng mới sau 180 ngày có lượt bấm +76%, doanh số +72% [A3] |
| **Mô hình tự chịu được thiếu dữ liệu** | Lúc train, ngẫu nhiên bỏ phần học từ hành vi để phần nội dung phải tự đoán được | DropoutNet [A6] |

**Bài học của Airbnb:** lúc đầu họ cộng điểm thẳng cho nhà mới. Cách này kéo chất lượng xuống ngay, còn lợi ích dài hạn khó đo, nên không ai thống nhất được cộng bao nhiêu. Họ bỏ, chuyển sang đoán số liệu còn thiếu [A1].

## 2. Người mới

- **Dùng ngay hành vi trong phiên.** Booking.com chỉ ra người cũ cũng có thể thành "mới", vì lâu lâu mới quay lại và mỗi lần một nhu cầu khác [A7]. Vì vậy mô hình dựa vào vài lượt xem gần nhất hợp hơn mô hình nhớ từng người.
- **Dựa vào nhóm.** Walmart học theo nhóm khách bằng Thompson, rồi cộng với điểm của mô hình cá nhân. Nội dung mới đi qua bước "làm ấm" trước khi vào bandit [A8]. Deezer xếp người mới vào nhóm giống họ từ thông tin lúc đăng ký [A9].
- **Chưa biết gì thì dùng hàng thịnh hành**, tốt nhất là theo ngữ cảnh: danh mục đang xem, thời điểm, nguồn vào.

## 3. Những vấn đề khác cùng loại

| Vấn đề | Chuyện gì xảy ra | Các công ty làm gì |
|---|---|---|
| **Vòng lặp tự củng cố** | Mô hình chỉ học từ thứ chính nó đã hiện | Dành một phần nhỏ chỗ hiện để khám phá. Google thấy A/B thường **không đo được** lợi ích này vì hai nhóm dùng chung kho nội dung; họ chia cả người lẫn nội dung thành hai nửa [A10] |
| **Lệch vị trí** | Ở trên thì được bấm nhiều, chưa chắc vì tốt | Airbnb đưa vị trí vào lúc train, bỏ ngẫu nhiên 15%, lúc phục vụ đặt về 0: đặt phòng +0,7% [A1]. eBay ước lượng độ lệch từ log có sẵn, không phải xáo kết quả [A11] |
| **Lệch giữa lúc train và lúc phục vụ** | Cùng một đặc trưng nhưng hai nơi tính khác nhau | Uber ghi lại đúng giá trị mô hình đã dùng lúc trả lời rồi train từ đó; đặc trưng chính sai lệch từ hơn 10% về 0% [A12] |
| **Tráo mô hình an toàn** | Mô hình tốt offline nhưng hỏng khi chạy thật | Uber: chấm trên dữ liệu cũ → chạy bóng (nhận request thật, không trả kết quả) → mở ít traffic → vượt ngưỡng lỗi hoặc độ trễ thì tự quay về bản trước [A13] |
| **Kết quả na ná nhau** | Cả trang là một loại hàng | Pinterest: lấy dư ứng viên rồi xếp xen kẽ hoặc DPP [A14] |
| **Nhiều mục tiêu** | Tối ưu lượt bấm có thể giảm doanh số | Taobao xếp cả danh sách theo lượt bấm, lượt mua và doanh số [A15] |
| **Truy vấn hiếm** | Ít dữ liệu, hay ra 0 kết quả | Instacart: truy vấn phổ biến thì LLM lớn xử lý trước rồi lưu cache; phần hiếm (khoảng 2%) mới gọi mô hình nhỏ; có bước loại kết quả vô lý [A16] |

## 4. Dự án đang xử lý tới đâu

Đối chiếu với code ngày 24/12/2026, trước khi sửa. Hàng mới (trừ phần dành chỗ) và hàng thịnh hành **đã làm** cùng ngày: [recsys-v2](docs/design/recsys-v2.md) mục 5.4.

| Vấn đề | Hiện tại | Đánh giá |
|---|---|---|
| Người mới | Một lượt xem trong phiên là cá nhân hóa được; chưa có gì thì hiện hàng thịnh hành | Đúng hướng [A7]; số đo ở mục 5.3 |
| **Hàng mới** | Danh sách sản phẩm của mô hình cố định lúc train. Hàng thêm sau đó **không bao giờ** được gợi ý ở cả ba khối, và trang của nó không có khối "tương tự" (`engine.known` bỏ qua ID lạ) | **Thiếu.** Lát 3 cho người bán đăng hàng nên phải xong trước đó |
| **Hàng thịnh hành** | Tính một lần từ dữ liệu Amazon lúc train, không theo lượt mua thật trên sàn | **Thiếu** |
| Hàng mới trong tìm kiếm | Vào chỉ mục theo event nên tìm ra được ngay; chỉ mất phần điểm nhỏ theo số đánh giá | Ổn |
| Khám phá | Không có | Thiếu, nhưng cần có traffic mới có ích |
| Lệch vị trí | Event đã ghi thứ tự hiện và vị trí bấm; mô hình chưa học từ lượt bấm | Đủ dữ liệu để làm sau |
| Lệch train/phục vụ | Cùng công thức, có test so điểm hai bên; đầu vào chỉ là danh sách sản phẩm | Ổn |
| Tráo mô hình | Đổi thư mục rồi khởi động lại service; A/B có kiểm SRM và guardrail; chưa có chạy bóng, chưa tự quay về | Thiếu một phần |
| Kết quả na ná | Giới hạn số món mỗi danh mục, đang A/B | Ổn |
| Truy vấn hiếm | Từ điển Việt–Anh cộng vector; không có kết quả thì gợi ý truy vấn gần nhất | Ổn |

## 5. Đã thử trên dữ liệu của dự án

Cách chung: chọn tham số trên một phần dữ liệu, chấm trên phần khác. Mỗi mô hình chỉ train một lần (một seed). **Chưa thay gì trong bản đang chạy.**

### 5.1 Tìm kiếm: cách gộp hai nhánh
Bruch và cộng sự cho rằng cộng điểm đã chuẩn hóa tốt hơn RRF và chỉ cần ít nhãn để chỉnh [A17]. Thử trên 87 ý định, chỉnh bằng một nửa, chấm nửa còn lại (43 ý định), nhãn máy chưa duyệt:

| Cách gộp | NDCG@10 | Chênh so với RRF (KTC 95%) |
|---|---|---|
| RRF (đang dùng) | 0,886 | — |
| Chỉ vector | 0,886 | ≈ 0 |
| Cộng điểm đã chuẩn hóa | 0,895 | +0,009 (−0,005 đến +0,031) |

**Chưa kết luận được**, vì khoảng tin cậy chứa 0. Thử lại khi bộ nhãn được duyệt và có thêm truy vấn.

### 5.2 Gợi ý: EASE và attention
EASE là mô hình tuyến tính giải thẳng bằng một phép nghịch đảo ma trận, không cần train lặp [A18]. "Attention" thay trung bình có trọng số trong tháp user bằng một lớp attention kiểu SASRec, học với softmax trên toàn bộ sản phẩm [A19].

Validation 07–12/2022, 30.000 người:

| Mô hình | Recall@20 | NDCG@20 | Chênh Recall so với two-tower (KTC 95%) |
|---|---|---|---|
| Two-tower (đang dùng) | 0,0397 | 0,0170 | — |
| Attention | 0,0402 | 0,0170 | +1,4% (−2,1% đến +5,0%) |
| EASE | 0,0367 | 0,0150 | −7,4% (−12,2% đến −2,7%) |
| Two-tower + 3 × EASE | 0,0399 | 0,0172 | +0,5% (−1,3% đến +2,3%) |

**Không cái nào đáng thay.** EASE kém hơn rõ; hai cái còn lại không khác biệt đủ để kết luận, và attention còn gợi ý ít loại sản phẩm hơn (phủ 5,3% so với 14,0%). Lý do có thể là phần lớn người chỉ có một, hai tương tác, nên không có chuỗi hành vi để attention học. Kết quả này hợp với nhận xét của Ferrari Dacrema: mô hình phức tạp hơn thường không thắng nếu mốc so sánh được chỉnh kỹ [A20].

Vì không ứng viên nào qua validation nên **không chấm test**. Hệ số trộn EASE được chọn trên 10.000 người nằm trong chính tập validation này, nên con số +0,5% còn hơi lạc quan.

### 5.3 Người mới
Mô hình đang chạy, test 2023, 30.000 người, chia theo số sản phẩm đã tương tác:

| Lịch sử | Số người | Two-tower | Thịnh hành 90 ngày | Chênh (KTC 95%) |
|---|---|---|---|---|
| 1 sản phẩm | 13.772 | 0,0477 | 0,0419 | +14% (+7% đến +22%) |
| 2 | 6.248 | 0,0443 | 0,0334 | +33% (+18% đến +50%) |
| 3–5 | 6.756 | 0,0447 | 0,0305 | +47% (+30% đến +65%) |
| 6–20 | 3.224 | 0,0483 | 0,0268 | +81% (+50% đến +120%) |

**Chỉ một sản phẩm đã đủ để hơn hàng thịnh hành**, và càng nhiều lịch sử thì càng hơn xa. Người chưa có gì vẫn phải dùng hàng thịnh hành, nên danh sách đó cần theo kịp lượt mua thật (mục 4).

### 5.4 Hàng mới
Giấu ngẫu nhiên 2.000 trên 20.000 sản phẩm khỏi dữ liệu train, train lại, rồi xem mô hình có đưa chúng tới đúng người không. Validation, 60.000 người, trong đó 7.428 người có mua ít nhất một món bị giấu.

**Đoán đúng người tới đâu**, khi chỉ xếp hạng trong 2.000 món bị giấu:

| Cách biểu diễn hàng mới | Recall@20 | Thêm bỏ ID ngẫu nhiên lúc train (kiểu DropoutNet) |
|---|---|---|
| Ngẫu nhiên | 0,0106 | |
| Tiêu đề + danh mục | 0,0515 | 0,0507 |
| Tiêu đề + danh mục, độ phổ biến lấy trung bình 20 món giống nhất | **0,0644** | 0,0608 |
| Vector lấy trung bình 20 món giống nhất | 0,0542 | 0,0511 |
| Cả vector và độ phổ biến lấy từ 20 món giống nhất | 0,0645 | 0,0603 |

**Có lên được 20 món đầu không**, khi xếp chung với mọi sản phẩm (mô hình thường, dòng in đậm ở trên):

| Cách hiện | Recall@20 chung | Recall@20 của hàng mới |
|---|---|---|
| Bỏ qua hàng mới (hiện tại) | 0,0368 | 0 |
| Xếp chung theo điểm | 0,0366 | 0,0007 |
| Dành 2 trong 20 chỗ | 0,0352 | 0,0091 |

- **Mượn độ phổ biến của hàng giống nó là đủ**, đúng hướng Airbnb và Amazon [A1][A4]: hơn chỉ dùng nội dung 25%, không phải train lại.
- **Bỏ ID ngẫu nhiên không giúp gì** ở đây. Mô hình vốn đã có tiêu đề và danh mục.
- **Chỉ đoán điểm thì chưa đủ.** Hàng mới vẫn gần như không lên nổi 20 món đầu, nên phải dành chỗ.
- **Dành chỗ có giá:** Recall chung giảm khoảng 4%. Vì vậy cần giới hạn số chỗ, có điều kiện dừng như Alibaba [A3], và đo bằng A/B.

Chưa tính khoảng tin cậy cho hai bảng này; các mức chênh nhỏ giữa những cách biểu diễn không nên coi là khác biệt thật.

## 6. Đề xuất

| # | Việc | Vì sao | Khi nào |
|---|---|---|---|
| 1 | **Hàng mới vào được gợi ý:** service tính vector từ tiêu đề + danh mục khi nhận `catalog.product.upserted.v1`, mượn độ phổ biến của 20 món giống nhất; khối "tương tự" dùng cùng vector | Mục 4 và 5.4 | **Đã làm** |
| 2 | **Hàng thịnh hành theo lượt mua thật** trên sàn, trộn với số nền từ Amazon khi còn ít đơn | Mục 4 | **Đã làm** |
| 3 | **Dành 1–2 chỗ cho hàng mới**, lên vòng hoặc dừng theo tỉ lệ bấm so với danh mục | Mục 5.4, [A3] | Sau việc 1, qua A/B |
| 4 | **Chạy bóng** mô hình mới trước khi A/B: nhận cùng request, chỉ ghi kết quả | [A13] | Lần đổi mô hình tới |
| 5 | **Dự báo nhu cầu:** thêm baseline Croston/TSB cho hàng bán thưa; chọn mô hình theo cả tỉ lệ đáp ứng đủ hàng, vì hạng theo sai số và hạng theo mức phục vụ có thể ngược nhau [A25]; thử hàm mất mát Tweedie cho p90 [A26] | US-3.5 | Lát 3 |
| 6 | **Điểm sao có tính số lượt đánh giá** (trung bình Bayes) khi sắp theo điểm: một đánh giá 5 sao không nên đứng trên 4,8 sao của 500 đánh giá [A27] | Nhỏ, dễ làm | Khi sửa catalog hoặc search |
| 7 | **A/B:** kiểm định xem kết quả lúc nào cũng đúng [A24]. CUPED giảm nhiễu nhờ dữ liệu trước thí nghiệm, nhưng ít tác dụng với khách ẩn danh mới [A21] | Hiện chỉ được kết luận khi đủ ngày | Khi có người dùng thật |
| 8 | Học xếp hạng từ lượt bấm, có sửa lệch vị trí [A1][A11] | Đã ghi đủ vị trí | Khi có lượt bấm thật |

**Chưa nên làm:**
- **Sinh ID sản phẩm bằng mô hình sinh** (TIGER [A22]): hợp với kho rất lớn; ở đây 20.000 sản phẩm chấm điểm hết trong vài mili giây.
- **Mô hình xếp lại đọc cả truy vấn lẫn tiêu đề** (cross-encoder): có thể tăng chất lượng tìm kiếm, nhưng tìm kiếm đang vượt ngưỡng độ trễ. Một bản công khai tự báo khoảng 45 ms cho 50 ứng viên trên CPU và chỉ hỗ trợ tiếng Anh [A23]. Xem lại sau khi giảm độ trễ.
- **Bandit theo ngữ cảnh** (LinUCB, Thompson): simulator bấm theo luật do mình viết, nên bandit chỉ học lại luật đó. Để tới khi có người dùng thật.

## 7. Giới hạn

- Phần lớn nguồn chỉ đọc một phần hoặc qua công cụ tóm tắt; con số chưa đối chiếu lại với PDF, trừ [A2] và bài Walmart [A8].
- Không tìm được bài nào của Shopee, Lazada hay Tiki về hàng mới.
- Số liệu Instacart lấy từ bản tóm tắt của bên thứ ba.
- Lượt "thích" của Amazon suy ra từ đánh giá, nên thử nghiệm ở mục 5 không phản ánh lượt xem hay lượt bấm.
- Hàng mới ở mục 5.4 là hàng cũ được giấu đi, nên có độ phổ biến như hàng thường. Hàng mới thật có thể khó hơn.

## 8. Nguồn

| Mã | Nguồn | Mức đọc |
|---|---|---|
| A1 | Haldar và cộng sự (Airbnb) — [*Improving Deep Learning for Airbnb Search*](https://arxiv.org/abs/2002.05515), KDD 2020 | 📘 |
| A2 | Han và cộng sự (Amazon) — [*Addressing Cold Start in Product Search via Empirical Bayes*](https://www.amazon.science/publications/addressing-cold-start-in-product-search-via-empirical-bayes), CIKM 2022 | 📘 |
| A3 | Alibaba — [*AliBoost*](https://arxiv.org/abs/2506.00954), KDD 2025 | 📘 |
| A4 | Amazon — [*Behavioral Feature Boosting via Substitute Relationships*](https://arxiv.org/abs/2602.14502), 2026 | 📘 |
| A5 | Apple — [*BayesCNS*](https://arxiv.org/abs/2410.02126), 2024 | 📘 |
| A6 | Volkovs, Yu, Poutanen — [*DropoutNet*](https://proceedings.neurips.cc/paper/2017/file/dbd22ba3bd0df8f385bdac3e9f8be207-Paper.pdf), NIPS 2017 | 📙 |
| A7 | Bernardi và cộng sự (Booking.com) — [*The Continuous Cold Start Problem in e-Commerce Recommender Systems*](https://arxiv.org/abs/1508.01177), 2015 | 📙 |
| A8 | Walmart (Mitra, Ali) — [*Lessons from Adopting Explore-Exploit Modeling*](https://medium.com/walmartglobaltech/lessons-from-adopting-explore-exploit-modeling-in-industrial-scale-recommender-systems-5be25dbda8d0), 21/08/2023 | 📘 |
| A9 | Deezer — [*A Semi-Personalized System for User Cold Start*](https://arxiv.org/abs/2106.03819), 2021 | 📙 |
| A10 | Su và cộng sự (Google) — [*Long-Term Value of Exploration*](https://arxiv.org/abs/2305.07764), WSDM 2024 | 📘 |
| A11 | Aslanyan, Porwal (eBay) — [*Position Bias Estimation for Unbiased Learning-to-Rank in eCommerce Search*](https://arxiv.org/abs/1812.09338), SPIRE 2019 | 📙 |
| A12 | Uber — [*Taming the ML Firehose*](https://www.uber.com/blog/taming-ml-firehose/), 22/09/2026 | 📘 |
| A13 | Uber — [*Raising the Bar on ML Model Deployment Safety*](https://www.uber.com/en-IN/blog/raising-the-bar-on-ml-model-deployment-safety/), 30/10/2025 | 📘 |
| A14 | Pinterest — [*Representation Online Matters*](https://arxiv.org/abs/2305.15534), FAccT 2023 | 📘 |
| A15 | Taobao — [*A Generative Re-ranking Model for List-level Multi-objective Optimization*](https://arxiv.org/abs/2505.07197), 2025 | 📙 |
| A16 | Instacart — *Building The Intent Engine*, 21/11/2025, qua [bản tóm tắt của ZenML](https://www.zenml.io/llmops-database/revamping-query-understanding-with-llms-in-e-commerce-search.md) | 📙 |
| A17 | Bruch, Gai, Ingber — [*An Analysis of Fusion Functions for Hybrid Retrieval*](https://arxiv.org/abs/2210.11934), TOIS 2023 | 📘 |
| A18 | Steck — [*Embarrassingly Shallow Autoencoders for Sparse Data*](https://arxiv.org/abs/1905.03375) (EASE), WWW 2019 | 📘 |
| A19 | Klenitskiy, Vasilev — [*Turning Dross Into Gold Loss: is BERT4Rec really better than SASRec?*](https://arxiv.org/abs/2309.07602), RecSys 2023 | 📗 |
| A20 | Ferrari Dacrema và cộng sự — [*Are We Really Making Much Progress?*](https://arxiv.org/abs/1907.06902), RecSys 2019 | 📙 |
| A21 | Datadog — [CUPED](https://docs.datadoghq.com/experiments/statistics/cuped/) | 📗 |
| A22 | Rajput và cộng sự — [*Recommender Systems with Generative Retrieval*](https://arxiv.org/abs/2305.05065) (TIGER), NeurIPS 2023 | 📙 |
| A23 | [Model card cross-encoder tìm sản phẩm](https://huggingface.co/albertobarnabo/ecommerce-product-search-reranker) | 📗 |
| A24 | Johari, Pekelis, Walsh — [*Always Valid Inference*](https://arxiv.org/abs/1512.04922) | 📙 |
| A25 | Chin và cộng sự — [*Accuracy Is Not Service*](https://arxiv.org/abs/2609.13840), 2026 | 📙 |
| A26 | Damato và cộng sự — [*Intermittent time series forecasting: local vs global models*](https://arxiv.org/abs/2601.14031), 2026 | 📙 |
| A27 | Evan Miller — [*How Not To Sort By Average Rating*](https://www.evanmiller.org/how-not-to-sort-by-average-rating.html) | 📗 |
