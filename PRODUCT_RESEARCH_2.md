# Nghiên cứu sản phẩm (phần 2): Đo lường & thử nghiệm · Người dùng của agent mua sắm

> Ngày lập: 12/12/2026 · Nối tiếp `PRODUCT_RESEARCH.md` (phần 1)
> **Hai câu hỏi sản phẩm của phần này:**
> 1. *Làm sao biết một tính năng (ranking mới, agent mới, khuyến mãi mới) thật sự tốt cho sàn?* → đo lường & thử nghiệm trong marketplace.
> 2. *Người dùng có thật sự dùng và tin agent mua sắm không, và agent mua theo cách nào?* → phía người dùng của agent.
>
> **Cách làm:** giống phần 1 — đọc trọn bài gốc, ghi theo khung *vấn đề → phương án đã thử → giải pháp → con số → bài học*. Mức đọc ghi ở bảng nguồn: 📗 đọc trọn · 📘 đọc một phần · 📙 chỉ trích đoạn · 📰 báo cáo/khảo sát do công ty tự công bố (số liệu là tuyên bố của họ).
> Mã `[N#]` bấm được, dẫn thẳng tới nguồn.

---

## Mục lục
0. [Tóm tắt](#0-tóm-tắt)
- **Phần I — Đo lường & thử nghiệm trong marketplace**
  1. [Vấn đề sản phẩm](#1-vấn-đề-sản-phẩm)
  2. [Hệ thống metric: đo cái gì](#2-hệ-thống-metric-đo-cái-gì)
  3. [Quy tắc ra quyết định: khi nào được ship](#3-quy-tắc-ra-quyết-định-khi-nào-được-ship)
  4. [Kiểm tra độ tin cậy của thí nghiệm](#4-kiểm-tra-độ-tin-cậy-của-thí-nghiệm)
  5. [Chợ hai phía làm A/B test sai như thế nào](#5-chợ-hai-phía-làm-ab-test-sai-như-thế-nào)
  6. [Áp dụng cho dự án](#6-áp-dụng-cho-dự-án)
- **Phần II — Người dùng của agent mua sắm**
  7. [Vấn đề sản phẩm](#7-vấn-đề-sản-phẩm)
  8. [Người dùng đang dùng AI để mua sắm tới đâu](#8-người-dùng-đang-dùng-ai-để-mua-sắm-tới-đâu)
  9. [Người dùng giao việc gì cho agent, giữ lại việc gì](#9-người-dùng-giao-việc-gì-cho-agent-giữ-lại-việc-gì)
  10. [Agent thực sự mua theo cách nào](#10-agent-thực-sự-mua-theo-cách-nào)
  11. [Áp dụng cho dự án](#11-áp-dụng-cho-dự-án)
12. [Giới hạn](#12-giới-hạn)
13. [Nguồn](#13-nguồn)

---

## 0. Tóm tắt

**Đo lường & thử nghiệm**
1. Một thí nghiệm cần **nhiều loại metric với vai trò khác nhau**: kiểm tra chất lượng dữ liệu, metric thành công (OEC), metric bảo vệ (guardrail), metric chẩn đoán [N1](https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf).
2. Viết **quy tắc ship trước khi chạy** và điều chỉnh thống kê theo đúng quy tắc đó: metric thành công cần sửa lỗi dương tính giả, guardrail cần sửa **lỗi âm tính giả (power)** [N3](https://engineering.atspotify.com/2024/03/risk-aware-product-decisions-in-a-b-tests-with-multiple-metrics).
3. Luôn kiểm tra **lệch tỉ lệ mẫu (SRM)** trước khi đọc kết quả; Microsoft gặp ở khoảng 6% thí nghiệm [N4](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/).
4. Trong chợ hai phía, A/B test chia theo người dùng có thể **sai lệch lớn ngang chính hiệu ứng** cần đo [N5](https://arxiv.org/pdf/2002.05670). Cách khắc phục phụ thuộc bài toán: switchback [N6](https://careersatdoordash.com/blog/switchback-tests-and-randomized-experimentation-under-network-effects-at-doordash/), chia ngân sách [N7](https://careersatdoordash.com/blog/doordash-ads-uses-budget-a-b-experimentation/), interleaving cho ranking [N8](https://careersatdoordash.com/blog/doordash-experimentation-with-interleaving-designs/).

**Người dùng của agent**
5. Lưu lượng từ AI tới các trang bán lẻ tăng mạnh và **đã chuyển đổi tốt hơn** nguồn khác trong mùa lễ 2025 [N9](https://business.adobe.com/assets/pdfs/resources/reports/ai-traffic-report/ai-sourced-traffic-insights-2025.pdf), dù đầu năm 2025 còn thua [N10](https://blog.adobe.com/en/publish/2025/03/17/adobe-analytics-traffic-to-us-retail-websites-from-generative-ai-sources-jumps-1200-percent).
6. Người dùng **dùng AI để khám phá và so sánh**, nhưng **rất ít người để AI tự trả tiền**: 9% chấp nhận mua tự động hoàn toàn [N12](https://www.accenture.com/us-en/insights/consulting/talk-my-ai-agent).
7. Điều kiện người dùng muốn: **giới hạn chi tiêu, duyệt trước, hủy được sau** [N11](https://www.bcg.com/publications/2026/how-consumers-use-ai-to-shop-and-buy), dữ liệu được bảo vệ, quyền có thể chỉnh, có đường khiếu nại [N12](https://www.accenture.com/us-en/insights/consulting/talk-my-ai-agent).
8. Agent mua hàng có **thiên lệch vị trí mạnh**, dồn cầu vào vài sản phẩm, và **đổi hành vi sau mỗi lần cập nhật model** [N15](https://arxiv.org/html/2508.02630v3). Người bán có thể tăng thị phần chỉ bằng cách sửa mô tả cho hợp "khẩu vị" agent [N15](https://arxiv.org/html/2508.02630v3).

---

# Phần I — Đo lường & thử nghiệm trong marketplace

## 1. Vấn đề sản phẩm

Mọi tính năng trong dự án (ranking mới, reranker mới, agent, khuyến mãi) đều cần trả lời: *nó có làm sàn tốt hơn không, và có làm hỏng thứ gì khác không?* Repo đã có `ab_significance.py`, bảng `gold_ab_test_results` và nhóm A/B trong `recsys_api`, nhưng chưa có:
- hệ metric rõ vai trò (cái nào để thắng, cái nào chỉ cần không xấu đi);
- quy tắc ship viết sẵn;
- kiểm tra độ tin cậy (SRM, power);
- cách xử lý nhiễu đặc thù của chợ hai phía.

## 2. Hệ thống metric: đo cái gì

### Phân loại của Microsoft (KDD 2017) [N1](https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf)
| Loại | Vai trò | Ví dụ |
|---|---|---|
| **Data quality** | Kiểm tra thí nghiệm chạy đúng | Tỉ lệ user treatment/control (SRM) |
| **OEC** (Overall Evaluation Criterion) | Trả lời "có thành công không"; lý tưởng là một metric (có thể ghép) phản ánh giá trị dài hạn | — |
| **Guardrail** | Không phải dấu hiệu thành công nhưng **không được xấu đi đáng kể** | Thời gian tải trang |
| **Local feature** | Đo mức dùng từng tính năng | CTR của một thành phần, chuyển bước funnel |
| **Diagnostic** | Giải thích OEC thay đổi vì đâu | Thắng cục bộ có thể che thua ở chỗ khác |

### Guardrail ở Airbnb (2021) [N2](https://medium.com/airbnb-engineering/designing-experimentation-guardrails-ed6a976ec669)
- Vấn đề: hàng nghìn thí nghiệm mỗi tuần; đội này thắng metric của mình nhưng làm hỏng metric của đội khác (ẩn nội quy nhà ở bước thanh toán có thể tăng đặt phòng nhưng giảm điểm đánh giá).
- 3 nhóm guardrail toàn công ty: tài chính (doanh thu), trải nghiệm (bounce rate, tốc độ trang), ưu tiên chiến lược (thay đổi theo thời gian).
- **Không phải càng nhiều guardrail càng tốt:** với 50 metric ở mức ý nghĩa 0,05, một thí nghiệm A/A có xác suất ~92% báo động sai ít nhất một lần.

## 3. Quy tắc ra quyết định: khi nào được ship

### Spotify (2024) [N3](https://engineering.atspotify.com/2024/03/risk-aware-product-decisions-in-a-b-tests-with-multiple-metrics)
**Ship khi và chỉ khi:**
1. Treatment tốt hơn có ý nghĩa ở **ít nhất một** metric thành công;
2. **Không kém hơn** có ý nghĩa ở **mọi** guardrail (kiểm định non-inferiority);
3. Không metric nào có dấu hiệu xấu đi;
4. Không kiểm tra chất lượng nào (SRM, lệch trước khi tiếp xúc) làm thí nghiệm mất hiệu lực.

**Điều chỉnh thống kê theo đúng quy tắc:**
- Metric thành công cho nhiều "cơ hội thắng" → chia α cho số metric thành công.
- Guardrail phải **cùng** qua → không sửa α, nhưng **power chung giảm mạnh**: 80% mỗi kiểm định, guardrail độc lập → dưới 40% khi có 5 guardrail, ~11% khi có 10. Cách sửa: tính cỡ mẫu cho từng kiểm định với β chia cho (số guardrail + 1).
- Khuyến nghị: **viết quy tắc trước khi chạy**, đo mọi metric kinh doanh quan trọng dưới dạng "metric xấu đi" trong mọi thí nghiệm.

### Airbnb — 3 guardrail tự động (2021) [N2](https://medium.com/airbnb-engineering/designing-experimentation-guardrails-ed6a976ec669)
| Guardrail | Khi nào báo |
|---|---|
| **Impact** | Thay đổi % xấu hơn ngưỡng t (ví dụ t = 0,5% thì −0,6% bị báo), **bất kể** có ý nghĩa thống kê hay không |
| **Power** | Sai số chuẩn phải đủ nhỏ (khoảng < 0,8 × t) để guardrail Impact đáng tin; chưa đủ thì chạy tiếp |
| **Stat sig negative** | Mọi kết quả âm có ý nghĩa (p ≤ 0,05) ở vài metric tối quan trọng như doanh thu |

- Ngưỡng điều chỉnh theo độ phủ của thí nghiệm. Kết quả vận hành: ~25 thí nghiệm/tháng bị báo; ~80% vẫn ship sau thảo luận, ~20% (khoảng 5/tháng) bị dừng.
- Chọn ngưỡng "vừa là khoa học vừa là nghệ thuật"; nên **backtest** trên thí nghiệm 6 tháng trước để ước lượng tỉ lệ báo.

## 4. Kiểm tra độ tin cậy của thí nghiệm

### Lệch tỉ lệ mẫu — SRM (Microsoft, 2020) [N4](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/)
- SRM = số user thực tế ở A/B lệch có ý nghĩa so với tỉ lệ cấu hình (ví dụ 50/50). Microsoft bắt mọi thí nghiệm qua kiểm tra SRM **trước** khi phân tích.
- Tần suất: ~6% thí nghiệm ở Microsoft; ~10% ở một nhóm thí nghiệm của LinkedIn.
- Ví dụ MSN: tăng số thẻ carousel từ 12 lên 16, kết quả ban đầu **giảm** tương tác kèm cảnh báo SRM. Nguyên nhân: bộ lọc bot loại nhầm chính những người dùng tương tác nhiều nhất ở nhánh B. Sửa xong thì kết quả **đảo chiều thành tăng**.
- Phát hiện bằng chi-square, ngưỡng p < 0,0005. Nguyên nhân thường gặp: chia nhóm sai, ID lỗi, chuyển hướng ở một nhánh, join dữ liệu sai, lọc phân tích lệch.

### 12 bẫy diễn giải metric (Microsoft, KDD 2017) [N1](https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf) — chọn các bẫy sát dự án
| Bẫy | Ví dụ trong bài | Cách tránh |
|---|---|---|
| Diễn giải sai **metric tỉ lệ** | Đưa module lên cao: CTR/user giảm 40% nhưng click tăng 200%, hiển thị tăng 74%, doanh thu tăng | Luôn báo cáo cả tử số và mẫu số |
| Coi metric **thiếu power** là "không đổi" | Page view +0,5% không ý nghĩa, nhưng thí nghiệm chỉ phát hiện được thay đổi ≥7,8% | Tính power trước; không ý nghĩa ≠ không ảnh hưởng |
| Tin **p-value sát ngưỡng** | p = 0,029 nhưng chạy lại gấp đôi traffic thì mất | Chạy lặp lại để xác nhận |
| **Nhìn trộm và dừng sớm** | Dừng sau 1 tuần / kéo dài quá kế hoạch | Quyết định đúng thời điểm định trước hoặc điều chỉnh cho việc nhìn nhiều lần |
| **Hiệu ứng mới lạ** | Tăng click 2,07% nhưng chỉ ở lần ghé đầu tiên | Tách kết quả theo ngày/lượt ghé |
| **Funnel không đủ** | Khuyến mãi tăng click nhưng không tăng doanh thu | Đo đủ mọi bước funnel |
| Bỏ qua **luật Twyman** | Click +28% nhưng giữ chân không đổi, người dùng bị rối | Kết quả bất ngờ (kể cả tốt) → nghi lỗi trước |

## 5. Chợ hai phía làm A/B test sai như thế nào

### Lý thuyết: Johari et al. (Management Science 2022) [N5](https://arxiv.org/pdf/2002.05670)
- Trong chợ hai phía, can thiệp lên một người tham gia ảnh hưởng người khác → **ước lượng bị lệch**, có khi lệch **ngang chính hiệu ứng điều trị**. Bài dẫn các nghiên cứu: sai số gấp đôi trong một thí nghiệm đấu giá, ước lượng cao hơn khoảng 50% trong mô phỏng.
- Chia theo **người mua** (CR) không lệch khi cầu khan hiếm nhưng lệch khi cung khan hiếm; chia theo **sản phẩm/người bán** (LR) thì ngược lại. Ở chợ cân bằng, cả hai đều lệch.
- Đề xuất **chia ngẫu nhiên hai phía** (TSR): can thiệp chỉ áp dụng khi người mua treatment gặp sản phẩm treatment; ít lệch hơn nhưng phương sai cao hơn.

### Thực tế 1 — Switchback (DoorDash, 2018) [N6](https://careersatdoordash.com/blog/switchback-tests-and-randomized-experimentation-under-network-effects-at-doordash/)
- Vấn đề: khách hàng dùng chung đội tài xế, nên chia 50/50 thì nhóm control vẫn hưởng một phần hiệu ứng (ví dụ giá cao điểm). So sánh trước/sau thì bị thời tiết, khuyến mãi làm nhiễu.
- Giải pháp: **xen kẽ treatment/control theo khu vực × khung thời gian** (thường 30 phút, cỡ thành phố), chọn ngẫu nhiên cho từng khung; phân tích trên trung bình mỗi đơn vị khu vực-thời gian, dùng ước lượng phương sai "sandwich".
- Đánh đổi: đơn vị quá nhỏ gây lệch (thuật toán né đơn xa có thể "ăn gian"), đơn vị quá lớn giảm số mẫu.

### Thực tế 2 — Chia ngân sách cho quảng cáo (DoorDash Ads, 9/2025) [N7](https://careersatdoordash.com/blog/doordash-ads-uses-budget-a-b-experimentation/)
- Vấn đề: thử chiến lược đặt giá thầu mới thì nhánh treatment có thể "ăn" ngân sách chung của nhánh control và trông như tốt hơn chỉ vì tiêu nhiều hơn; thuật toán xếp hạng mới đổi luật đấu giá cho cả nhà quảng cáo khác.
- Đã cân nhắc và **loại**: switchback (hiệu ứng mang sang, khung không thể nhỏ hơn 1 ngày, power thấp), so sánh thị trường con (lệch trước thí nghiệm), chia cụm (khó tránh nhiễu giữa cụm), hiệu chỉnh bằng mô hình (giả định không kiểm chứng được).
- Giải pháp (học từ LinkedIn): **chia ngân sách mỗi chiến dịch thành các "vũ trụ" riêng** cho từng nhánh, người dùng vẫn chia ngẫu nhiên → không ăn ngân sách của nhau. Theo DoorDash, mức hiệu ứng nhỏ nhất phát hiện được (MDE) **tốt hơn 6–7 lần** so với switchback.
- Bài viết nói thẳng ý tưởng này áp dụng được cho **khuyến mãi** và mọi tính năng mà chi tiêu là kênh gây nhiễu.

### Thực tế 3 — Interleaving cho search/ranking (DoorDash, 8/2024) [N8](https://careersatdoordash.com/blog/doordash-experimentation-with-interleaving-designs/)
- Vấn đề: A/B cho ranking cần nhiều tuần trên toàn bộ traffic.
- Interleaving: trộn kết quả hai ranker vào **cùng một danh sách** cho cùng một người dùng (kiểu "đội trưởng chọn cầu thủ"), chỉ tính các vị trí hai ranker khác nhau, bỏ lượt người dùng không tương tác.
- Độ nhạy theo bảng tổng hợp trong bài: Netflix ~100 lần, Airbnb ~50–100, Amazon ~60, Etsy ~10–50; DoorDash ~67 lần (sau khi bỏ pha loãng ~384 lần), chỉ dùng dưới 5% traffic.
- Giới hạn: không thấy được chi phí latency của ranker chậm, người dùng bình thường chỉ thấy một ranker, chỉ đo được sở thích tức thời. Khuyên chạy song song với A/B cho khoảng chục thí nghiệm để kiểm tra độ khớp, và gộp nhiều thắng nhỏ trước khi đưa lên A/B.

## 6. Áp dụng cho dự án

**Lưu ý trung thực:** dự án không có người dùng thật nên không chạy được A/B thật. Việc làm được là **xây đúng nền đo lường** và kiểm thử nó bằng dữ liệu replay (REES46) hoặc người dùng giả lập, ghi rõ là mô phỏng.

### 6.1 Cây metric đề xuất cho sàn
| Vai trò | Metric | Nguồn ý tưởng |
|---|---|---|
| OEC | Doanh thu / người truy cập (hoặc đơn hàng / người truy cập) | [N1](https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf) |
| Thành công cục bộ (search) | Tỉ lệ tìm kiếm có kết quả, NDCG online, tỉ lệ thêm giỏ từ search | phần 1, mục 3 |
| Thành công cục bộ (agent) | Tỉ lệ giải quyết, pass^k, tỉ lệ người dùng duyệt đề xuất | phần 1, mục 8 |
| Guardrail | p95 latency, tỉ lệ trả hàng/hủy đơn, khiếu nại, tỉ lệ zero-result | [N2](https://medium.com/airbnb-engineering/designing-experimentation-guardrails-ed6a976ec669), [N3](https://engineering.atspotify.com/2024/03/risk-aware-product-decisions-in-a-b-tests-with-multiple-metrics) |
| Data quality | SRM (chi-square, p < 0,0005), tỉ lệ mất log | [N4](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/) |
| Diagnostic | Tử số/mẫu số của mọi metric tỉ lệ, kết quả theo ngày | [N1](https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf) |

### 6.2 Việc cần xây
| Việc | Chi tiết |
|---|---|
| Đăng ký thí nghiệm | File YAML khai báo giả thuyết, metric theo vai trò, ngưỡng guardrail, **quy tắc ship**, thời gian chạy — viết trước khi chạy [N3](https://engineering.atspotify.com/2024/03/risk-aware-product-decisions-in-a-b-tests-with-multiple-metrics) |
| Kiểm tra SRM tự động | Chạy trước mọi phân tích trong `ab_significance.py`; có SRM thì chặn kết luận [N4](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/) |
| Tính cỡ mẫu/power | Theo quy tắc điều chỉnh của Spotify cho guardrail [N3](https://engineering.atspotify.com/2024/03/risk-aware-product-decisions-in-a-b-tests-with-multiple-metrics) |
| Báo cáo | Luôn kèm tử số, mẫu số; tách theo ngày để thấy hiệu ứng mới lạ [N1](https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf) |
| Interleaving offline | Mô phỏng trên REES46: hai phiên bản ranker, người dùng giả lập click theo mô hình click; so độ nhạy với A/B mô phỏng [N8](https://careersatdoordash.com/blog/doordash-experimentation-with-interleaving-designs/) |
| Thí nghiệm khuyến mãi | Nếu làm uplift (phần 1, mục 6): chia ngân sách theo nhánh để tránh ăn ngân sách [N7](https://careersatdoordash.com/blog/doordash-ads-uses-budget-a-b-experimentation/) |
| Ghi rõ đơn vị chia | Người dùng / phiên / sản phẩm / khu vực-thời gian, kèm lý do theo [N5](https://arxiv.org/pdf/2002.05670) |

---

# Phần II — Người dùng của agent mua sắm

## 7. Vấn đề sản phẩm

Phần 1 nói cách **xây** agent. Phần này trả lời phía **cầu**: người dùng có dùng không, muốn agent làm đến đâu, cần gì để tin, và khi agent (của người dùng hoặc bên thứ ba) đi mua hàng thì nó chọn sản phẩm theo cách nào. Trả lời sai thì có thể xây một agent mua tự động mà không ai dám bật.

## 8. Người dùng đang dùng AI để mua sắm tới đâu

### Dữ liệu hành vi: Adobe (báo cáo 1/2026) [N9](https://business.adobe.com/assets/pdfs/resources/reports/ai-traffic-report/ai-sourced-traffic-insights-2025.pdf) (📰)
- Phạm vi: hơn 1.000 tỷ lượt truy cập trang bán lẻ Mỹ, hơn 100 triệu SKU; mùa lễ 1/11–31/12/2025.
- Lưu lượng từ công cụ AI tạo sinh tới trang bán lẻ **tăng 693%** so với cùng kỳ.
- So với nguồn khác: **chuyển đổi cao hơn 31%**, bounce thấp hơn 33%, thời gian mỗi lượt dài hơn 45%, **doanh thu mỗi lượt cao hơn 32%**. Mùa lễ 2024 thì ngược lại: lượt không đến từ AI có giá trị cao hơn 51%.
- Đầu năm 2025, Adobe còn ghi nhận lưu lượng từ AI **kém chuyển đổi 9%** so với nguồn khác [N10](https://blog.adobe.com/en/publish/2025/03/17/adobe-analytics-traffic-to-us-retail-websites-from-generative-ai-sources-jumps-1200-percent) (📙). → Hành vi thay đổi rất nhanh trong 1 năm.
- Lưu ý từ chính báo cáo: con số tăng trưởng là thay đổi **tỉ trọng** lượt truy cập từ AI, không phải lượng tuyệt đối; báo cáo không giải thích cách nhận diện lượt từ AI.

### Khảo sát: BCG (12/2026, mới nhất) [N11](https://www.bcg.com/publications/2026/how-consumers-use-ai-to-shop-and-buy)
- Hơn 13.000 người ở 12 thị trường (gồm Brazil, Trung Quốc, Ấn Độ, Thổ Nhĩ Kỳ và 8 thị trường phát triển).
- Tỉ lệ dùng AI khi mua sắm: **10% (2025) → 31% (2026)**; Gen Z và Millennials 42%, Baby Boomers 17%.
- Thị trường đang phát triển: **50%** đã dùng AI trong hành trình mua, 26% đã mua theo gợi ý; thị trường phát triển chỉ 26% và 9%.
- AI chủ yếu dùng ở **giai đoạn quyết định**: khám phá, so sánh, chọn thương hiệu; 6/10 người cân nhắc **nhiều** thương hiệu hơn ban đầu.
- 52% người dùng AI tin gợi ý của AI; **39% sẵn sàng để AI mua hộ**, chủ yếu đồ nhỏ, lặp lại, rẻ (tạp hóa, đồ vệ sinh, thức ăn thú cưng).
- Điều kiện họ muốn: **hạn mức khoảng 20–100 USD, xem lại đơn trước khi đặt, hủy được sau**.

## 9. Người dùng giao việc gì cho agent, giữ lại việc gì

### Accenture Consumer Pulse 2026 [N12](https://www.accenture.com/us-en/insights/consulting/talk-my-ai-agent) (📰)
- 25.590 người, 16 quốc gia, khảo sát tháng 1/2026, cộng 50 phỏng vấn định tính.
- **"Núm vặn ủy quyền"** — tỉ lệ chấp nhận theo mức tự chủ:

| Mức | Agent làm gì | Tỉ lệ chấp nhận |
|---|---|---|
| Cộng tác | Cùng người dùng tìm phương án tốt nhất | 85% |
| Thực hiện tác vụ | Làm việc cụ thể theo chỉ dẫn (thương lượng, khiếu nại, đặt lại) | 74% |
| Ủy quyền quyết định | Agent chọn món, **người dùng tự trả tiền** | 32% |
| Mua tự động | Agent tự mua trong giới hạn đặt trước | 9% |

- Giao cho agent: việc lặp lại (đặt lại, gia hạn, khiếu nại, bổ sung tạp hóa). Giữ lại: lựa chọn gắn với bản sắc, quan hệ, sở thích cá nhân (ví dụ chọn phòng khách sạn); có người còn thấy việc tự tìm là niềm vui.
- Điều kiện tin: duyệt trước khi thanh toán, đặt ranh giới ngân sách/sở thích, bảo vệ dữ liệu, quyền chỉnh được, **ghi đè tức thì**, có đường khiếu nại; độ tin phụ thuộc uy tín nền tảng, **tính trung lập** và **lý giải rõ ràng**.
- Người dùng **tin agent của thương hiệu/nhà bán lẻ hơn gấp đôi** so với agent của nền tảng AI thuần.
- 56% muốn chỉ định thương hiệu cho agent cân nhắc; 37% người vốn trung thành vẫn cho agent đổi thương hiệu nếu hợp hơn.

### Harris Poll cho Quad (Mỹ, 2/2026) [N13](https://www.quad.com/wp-content/uploads/2026/04/quad-the-harris-poll-the-new-rules-of-retail-trust-in-the-age-of-ai.pdf) (📰)
- 2.180 người lớn Mỹ. **36%** đã thử hoặc đang dùng công cụ mua sắm AI (17% dùng thường xuyên).
- Thu hút nhất: phát hiện giá chênh lệch (66%), giao diện đơn giản (63%), giúp giữ ngân sách (60%).
- Lo ngại: **73%** bất an về cách AI dùng dữ liệu mua sắm cá nhân; **75%** sẽ tin thương hiệu ít đi nếu thương hiệu trả tiền để chi phối gợi ý của AI.
- Tin agent mua đồ hằng ngày: 39%; đồ giá trị lớn: 34%.

### Các khảo sát khác (📙, chỉ đọc trích đoạn)
- Forrester (3/2025): chỉ **24%** người dùng trực tuyến Mỹ tin agent mua hàng định kỳ thay mình [N14](https://www.forrester.com/report/many-us-consumers-believe-in-agentic-commerce-but-few-trust-it-to-make-purchases/RES188737).

**Bài học khi đọc khảo sát:** con số "tin agent mua hộ" dao động từ **9% đến 39%** tùy nguồn [N11](https://www.bcg.com/publications/2026/how-consumers-use-ai-to-shop-and-buy), [N12](https://www.accenture.com/us-en/insights/consulting/talk-my-ai-agent), [N13](https://www.quad.com/wp-content/uploads/2026/04/quad-the-harris-poll-the-new-rules-of-retail-trust-in-the-age-of-ai.pdf), [N14](https://www.forrester.com/report/many-us-consumers-believe-in-agentic-commerce-but-few-trust-it-to-make-purchases/RES188737) vì khác câu hỏi (mua tự động hoàn toàn hay có duyệt), khác tập người (mọi người hay chỉ người đã dùng AI), khác quốc gia và thời điểm. Không nên trích một con số mà bỏ điều kiện đi kèm. Không khảo sát nào ở trên có mẫu riêng cho Việt Nam.

## 10. Agent thực sự mua theo cách nào

### "What Is Your AI Agent Buying?" — Columbia, Yale (bản 12/2025) [N15](https://arxiv.org/html/2508.02630v3) (📘)
- **Thiết lập (ACES):** agent đa phương thức xem một trang kết quả 8 sản phẩm (lưới 2×4) ở 8 nhóm hàng; xáo ngẫu nhiên vị trí, giá, điểm đánh giá, số review, nhãn "Sponsored", nhãn "Overall Pick", nhãn khan hiếm; khoảng 500 kịch bản mỗi nhóm; thử các model của Anthropic, OpenAI, Google ở 8/2025 và 12/2025.
- **Phát hiện:**
  - Model mới gần như hết lỗi cơ bản (chọn sai khi một món tốt hơn rõ ràng): từ 15–29% lỗi xuống dưới 1,7%.
  - **Dồn cầu:** trong một model, nhu cầu thường dồn vào vài sản phẩm; có thương hiệu không bao giờ được chọn.
  - **Bất ổn qua các lần cập nhật:** cùng một đồng hồ thể thao có thị phần 45% với một model, 77% với bản kế tiếp, 6% với model của hãng khác.
  - **Thiên lệch vị trí mạnh** và khác nhau giữa các hãng/phiên bản; với một model, đưa sản phẩm từ góc dưới phải lên hàng đầu làm tỉ lệ được chọn tăng khoảng 5 lần. Bảo agent "bỏ qua vị trí" không hết; giao diện chỉ JSON cũng vẫn lệch.
  - Nhãn **"Sponsored" làm giảm** khả năng được chọn ở mọi model; nhãn đề cử của nền tảng làm tăng mạnh; nhãn khan hiếm gần như không tác dụng.
  - Nhạy với giá, điểm và số review theo hướng giống người, nhưng **mức độ khác nhau nhiều** giữa các model.
  - **Người bán phản ứng được:** một agent phía người bán sửa mô tả sản phẩm dựa trên dữ liệu bán của đối thủ làm thị phần tăng tới khoảng 15 điểm phần trăm với vài model; khoảng 33% thí nghiệm có mức tăng có ý nghĩa.
- **Hàm ý tác giả nêu:** vị trí và quảng cáo có thể không còn tác dụng như với người; người bán cần **kiểm tra liên tục** cách agent nhìn sản phẩm của mình; cơ quan quản lý cần kiểm toán thường xuyên để bảo đảm trung lập.

**Liên hệ với phần 1:** khảo sát cho thấy người dùng trừng phạt quảng cáo trá hình [N13](https://www.quad.com/wp-content/uploads/2026/04/quad-the-harris-poll-the-new-rules-of-retail-trust-in-the-age-of-ai.pdf), và agent cũng phạt nhãn "Sponsored" [N15](https://arxiv.org/html/2508.02630v3). Một sàn muốn được agent chọn cần **dữ liệu sản phẩm có cấu trúc, chính xác** (phần 1, mục 4) hơn là mua vị trí.

## 11. Áp dụng cho dự án

### 11.1 Thiết kế agent mua sắm theo "núm vặn ủy quyền"
Xây agent theo **các chế độ tăng dần**, người dùng tự chọn, khớp với mức chấp nhận ở [N12](https://www.accenture.com/us-en/insights/consulting/talk-my-ai-agent):

| Chế độ | Agent làm gì | Bảo vệ bắt buộc |
|---|---|---|
| 1. Tư vấn | So sánh, giải thích, gợi ý | Ghi rõ món nào là quảng cáo; lý giải vì sao gợi ý [N12](https://www.accenture.com/us-en/insights/consulting/talk-my-ai-agent), [N13](https://www.quad.com/wp-content/uploads/2026/04/quad-the-harris-poll-the-new-rules-of-retail-trust-in-the-age-of-ai.pdf) |
| 2. Thực hiện | Theo dõi giá, đặt lại, khiếu nại, đổi trả | Người dùng xác nhận từng hành động ghi (như τ-bench, phần 1) |
| 3. Chọn hộ | Agent tạo giỏ hàng, **người dùng bấm thanh toán** | Tóm tắt đúng món, đúng giá trước khi trả tiền |
| 4. Mua trong giới hạn | Mua khi thỏa điều kiện đặt trước | Hạn mức tiền, danh mục cho phép, hủy được sau [N11](https://www.bcg.com/publications/2026/how-consumers-use-ai-to-shop-and-buy); log kiểm toán |

Mặc định ở chế độ 1–2, chế độ 4 chỉ cho **đồ rẻ, lặp lại** theo dữ liệu [N11](https://www.bcg.com/publications/2026/how-consumers-use-ai-to-shop-and-buy), [N12](https://www.accenture.com/us-en/insights/consulting/talk-my-ai-agent). Trí nhớ cá nhân phải xem và sửa được (phần 1, mục 8.1).

### 11.2 Metric sản phẩm cho agent (bổ sung cho mục 6)
| Metric | Ý nghĩa |
|---|---|
| Tỉ lệ duyệt đề xuất | Người dùng có đồng ý với giỏ/hành động agent đề xuất không |
| Tỉ lệ người dùng tự sửa / ghi đè | Agent sai hoặc không hợp ý |
| Tỉ lệ hủy, trả hàng sau khi agent mua | Guardrail quan trọng nhất của chế độ 3–4 |
| Tỉ lệ chuyển sang người thật | Agent không xử lý được |
| Phân bố chế độ người dùng chọn | Đo trực tiếp "núm vặn ủy quyền" trên sàn của bạn |
| pass^k trên bộ tác vụ | Độ ổn định (phần 1, mục 8.1) |

### 11.3 Phía "được agent chọn": kiểm toán sàn của chính mình
Theo cách làm của [N15](https://arxiv.org/html/2508.02630v3):
- Dựng sandbox nhỏ: trang kết quả từ catalog của bạn, xáo vị trí/giá/nhãn, cho vài model qua API đóng vai người mua → đo model nào chọn gì và vì sao.
- Đo **thiên lệch vị trí** của agent trong chính dự án (agent mua sắm của bạn có ưu tiên món đầu danh sách không?) → nếu có, xáo thứ tự ứng viên trước khi đưa vào agent, hoặc chấm điểm trước rồi mới cho LLM chọn.
- **Chạy lại sau mỗi lần đổi model**, vì hành vi có thể đổi mạnh [N15](https://arxiv.org/html/2508.02630v3). Việc này khớp với ý chuyển sang model local ở phần 1, mục 9.
- Không dựa vào nhãn quảng cáo để đẩy doanh thu qua agent; ưu tiên dữ liệu sản phẩm đầy đủ và chính xác.

### 11.4 Bối cảnh Việt Nam (chưa có nguồn trực tiếp)
Không khảo sát nào ở trên có mẫu Việt Nam. BCG cho thấy thị trường đang phát triển dùng AI khi mua sắm **cao gần gấp đôi** thị trường phát triển [N11](https://www.bcg.com/publications/2026/how-consumers-use-ai-to-shop-and-buy), nhưng không nên suy thẳng sang Việt Nam. Nếu cần, đây là chủ đề cho hướng research 1 (thị trường Việt Nam) đã đề xuất trước đó.

---

## 12. Giới hạn

- Paper ACES dài; công cụ đọc web chỉ đọc được khoảng 1/4 đầu (đánh dấu 📘), phần phụ lục chưa đọc.
- Paper Johari et al. đọc được phần lớn nhưng không trọn (📘).
- Bài DoorDash Ads không mở được bằng công cụ đọc web; tôi đã mở bằng trình duyệt và đọc trọn.
- Báo cáo Adobe, Accenture, Harris/Quad là tài liệu do công ty tự công bố (📰); BCG là công ty tư vấn tự khảo sát. Con số chưa có kiểm chứng độc lập.
- Forrester và bài so sánh của Adobe đầu 2025 chỉ đọc được trích đoạn (📙). Vài khảo sát khác chỉ thấy qua trích đoạn báo chí (ví dụ WWD/NMI, Retail Dive) không được đưa vào file.

---

## 13. Nguồn

| Mã | Nguồn | Ngày | Mức đọc |
|---|---|---|---|
| [N1](https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf) | Dmitriev, Gupta, Kim, Vaz (Microsoft) — *A Dirty Dozen: Twelve Common Metric Interpretation Pitfalls in Online Controlled Experiments*, KDD 2017. <https://www.microsoft.com/en-us/research/uploads/prod/2020/08/2017-08-KDDMetricInterpretationPitfalls.pdf> | 2017 | 📗 |
| [N2](https://medium.com/airbnb-engineering/designing-experimentation-guardrails-ed6a976ec669) | Airbnb Tech Blog — *Designing Experimentation Guardrails* (Xifara et al.). <https://medium.com/airbnb-engineering/designing-experimentation-guardrails-ed6a976ec669> | 27/01/2021 | 📗 |
| [N3](https://engineering.atspotify.com/2024/03/risk-aware-product-decisions-in-a-b-tests-with-multiple-metrics) | Spotify Engineering — *Risk-Aware Product Decisions in A/B Tests with Multiple Metrics* (Schultzberg et al.; paper arXiv:2402.11609). <https://engineering.atspotify.com/2024/03/risk-aware-product-decisions-in-a-b-tests-with-multiple-metrics> | 05/03/2024 | 📗 |
| [N4](https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/) | Microsoft Research ExP — *Diagnosing Sample Ratio Mismatch in A/B Testing* (Fabijan et al.). <https://www.microsoft.com/en-us/research/articles/diagnosing-sample-ratio-mismatch-in-a-b-testing/> | 14/09/2020 | 📗 |
| [N5](https://arxiv.org/pdf/2002.05670) | Johari, Li, Liskovich, Weintraub — *Experimental Design in Two-Sided Platforms: An Analysis of Bias*, Management Science 68(10), 2022. <https://arxiv.org/pdf/2002.05670> | 2020–2022 | 📘 |
| [N6](https://careersatdoordash.com/blog/switchback-tests-and-randomized-experimentation-under-network-effects-at-doordash/) | DoorDash — *Switchback Tests and Randomized Experimentation Under Network Effects at DoorDash* (Kastelman, Ramesh). <https://careersatdoordash.com/blog/switchback-tests-and-randomized-experimentation-under-network-effects-at-doordash/> | 13/02/2018 | 📗 |
| [N7](https://careersatdoordash.com/blog/doordash-ads-uses-budget-a-b-experimentation/) | DoorDash — *How DoorDash Ads keep consumers first with budget A/B experimentation* (Joy). <https://careersatdoordash.com/blog/doordash-ads-uses-budget-a-b-experimentation/> | 23/09/2025 | 📗 (đọc bằng trình duyệt) |
| [N8](https://careersatdoordash.com/blog/doordash-experimentation-with-interleaving-designs/) | DoorDash — *How DoorDash is pushing experimentation boundaries with interleaving designs* (Knapik, Sajin). <https://careersatdoordash.com/blog/doordash-experimentation-with-interleaving-designs/> | 27/08/2024 | 📗 |
| [N9](https://business.adobe.com/assets/pdfs/resources/reports/ai-traffic-report/ai-sourced-traffic-insights-2025.pdf) | Adobe Digital Insights — *Quarterly AI Traffic Report*. <https://business.adobe.com/assets/pdfs/resources/reports/ai-traffic-report/ai-sourced-traffic-insights-2025.pdf> | 01/2026 | 📗📰 |
| [N10](https://blog.adobe.com/en/publish/2025/03/17/adobe-analytics-traffic-to-us-retail-websites-from-generative-ai-sources-jumps-1200-percent) | Adobe — *Adobe Analytics: Traffic to U.S. retail websites from Generative AI sources jumps 1,200 percent*. <https://blog.adobe.com/en/publish/2025/03/17/adobe-analytics-traffic-to-us-retail-websites-from-generative-ai-sources-jumps-1200-percent> | 17/03/2025 | 📙📰 |
| [N11](https://www.bcg.com/publications/2026/how-consumers-use-ai-to-shop-and-buy) | BCG — *How AI Is Reshaping the Consumer Purchase Journey*. <https://www.bcg.com/publications/2026/how-consumers-use-ai-to-shop-and-buy> | 12/2026 | 📗 |
| [N12](https://www.accenture.com/us-en/insights/consulting/talk-my-ai-agent) | Accenture — *Talk to my AI agent: The new rules of brand value* (Consumer Pulse Research 2026). <https://www.accenture.com/us-en/insights/consulting/talk-my-ai-agent> | 2026 (khảo sát 01/2026) | 📗📰 |
| [N13](https://www.quad.com/wp-content/uploads/2026/04/quad-the-harris-poll-the-new-rules-of-retail-trust-in-the-age-of-ai.pdf) | Quad & The Harris Poll — *The New Rules of Retail Trust in the Age of AI*. <https://www.quad.com/wp-content/uploads/2026/04/quad-the-harris-poll-the-new-rules-of-retail-trust-in-the-age-of-ai.pdf> | 2026 (khảo sát 02/2026) | 📗📰 |
| [N14](https://www.forrester.com/report/many-us-consumers-believe-in-agentic-commerce-but-few-trust-it-to-make-purchases/RES188737) | Forrester — *Many US Consumers Believe In Agentic Commerce, But Few Trust It To Make Purchases* (cần tài khoản). <https://www.forrester.com/report/many-us-consumers-believe-in-agentic-commerce-but-few-trust-it-to-make-purchases/RES188737> | 10/11/2025 | 📙 |
| [N15](https://arxiv.org/html/2508.02630v3) | Allouah, Besbes, Figueroa, Kanoria, Kumar — *What Is Your AI Agent Buying?* (ACES), arXiv:2508.02630v3. <https://arxiv.org/html/2508.02630v3> | bản 12/2025 | 📘 |
