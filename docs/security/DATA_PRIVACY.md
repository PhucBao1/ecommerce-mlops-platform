# Quyền riêng tư và dữ liệu cá nhân (Data Privacy)

> Trạng thái: Draft · Ngày: 12/12/2026
> ⚠️ Tài liệu kỹ thuật cho dự án học tập, **không phải tư vấn pháp lý**. Dự án dùng dữ liệu công khai và mô phỏng (Amazon Reviews 2023, REES46, ViSpamReviews, user giả — ADR-0012), nhưng thiết kế như thể có người dùng thật ở Việt Nam.

## 1. Khung pháp lý tham chiếu
| Văn bản | Điểm liên quan | Mức đọc |
|---|---|---|
| [Luật Bảo vệ dữ liệu cá nhân số 91/2025/QH15](https://thuvienphapluat.vn/van-ban/Bo-may-hanh-chinh/Luat-Bao-ve-du-lieu-ca-nhan-2025-so-91-2025-QH15-625628.aspx) | Thông qua 26/6/2025, hiệu lực 01/01/2026, 5 chương 39 điều | 📘 tài liệu giới thiệu + trích đoạn |
| [Tài liệu giới thiệu của NHNN & Bộ Tư pháp](https://sbv.gov.vn/en/w/tri%E1%BB%83n-khai-thi-h%C3%A0nh-lu%E1%BA%ADt-b%E1%BA%A3o-v%E1%BB%87-d%E1%BB%AF-li%E1%BB%87u-c%C3%A1-nh%C3%A2n-1) | Quyền chủ thể dữ liệu (Điều 4); cấm mua bán dữ liệu cá nhân; kế hoạch triển khai Quyết định 2623/QĐ-TTg (29/11/2025) | 📘 |
| [Nghị định 356/2025/NĐ-CP](https://thuvienphapluat.vn/documents/law.aspx?id=Q%3DpnM05ESTTm) | Quy định chi tiết thi hành luật (ban hành 31/12/2025) | 📙 chỉ đọc tóm tắt |
| [LuatVietnam — tóm tắt luật](https://luatvietnam.vn/dan-su/tai-toan-van-luat-bao-ve-du-lieu-ca-nhan-2025-pdf-word-568-103646-article.html) | Doanh nghiệp nhỏ, khởi nghiệp được chọn miễn một số nghĩa vụ trong 5 năm | 📙 bài tin, cần đối chiếu điều khoản gốc |

**Chưa đọc:** toàn văn từng điều, nghị định xử phạt. Đối chiếu khi dự án có người dùng thật.

## 2. Quyền của người dùng → tính năng
| Quyền (Điều 4, theo tài liệu giới thiệu) | Tính năng | Service | Lát cắt |
|---|---|---|---|
| Được biết về việc xử lý | Trang "Dữ liệu của tôi" liệt kê mục đích, loại dữ liệu | identity, storefront | 1 |
| Đồng ý / rút lại đồng ý | Cài đặt đồng ý theo mục đích: `personalization`, `marketing`, `agent_memory`; mặc định **tắt** marketing | identity | 1 |
| Truy cập, xem, nhận bản sao | Xuất JSON dữ liệu của tôi | identity (gom từ các service) | 4 |
| Chỉnh sửa | Sửa hồ sơ, địa chỉ | identity | 1 |
| Yêu cầu xóa | Xóa tài khoản: xóa/ẩn danh hóa trong 30 ngày, phát event `identity.user.deleted.v1` cho mọi service | tất cả | 4 |
| Hạn chế / phản đối xử lý | Tắt "Gợi ý theo sở thích" ở trang hồ sơ → trang chủ trả hàng thịnh hành; không đọc được lựa chọn thì coi như đã tắt | identity, storefront, recommendation | 1 |

## 3. Phân loại dữ liệu
| Mức | Ví dụ | Quy tắc |
|---|---|---|
| **Nhạy cảm cao** | Mật khẩu (chỉ Keycloak giữ), token, dữ liệu thanh toán (không có — ADR-0004) | Không log; mã hóa khi lưu |
| **Cá nhân** | Tên, email, SĐT, địa chỉ, lịch sử đơn, hội thoại agent | Chỉ service sở hữu đọc; không đưa vào event tracking; che trong log |
| **Định danh giả** | `user_id`, `session_id` | Dùng trong event, kho dữ liệu, ML |
| **Công khai** | Sản phẩm, review đã đăng (tên hiển thị rút gọn) | |

## 4. Quy tắc kỹ thuật
- **Gold cũng có tên thật:** `dim_customer.customer_name` → bỏ cột ở dbt; bản sao cho data agent không bao giờ chứa PII (design doc `data-agent`).
- **Dữ liệu cũ của Tiki** (bỏ theo ADR-0012) có tên thật người mua → xóa khỏi lakehouse khi gỡ crawler. **Nguồn mới:** `user_id` Amazon băm lại với salt; nội dung review Amazon và ViSpamReviews có thể chứa SĐT/email/link → che trước khi hiển thị hay huấn luyện (design doc `data-foundation`, `review`).
- Kho dữ liệu (Iceberg/dbt) và feature store chỉ chứa định danh giả; bảng ánh xạ `user_id` ↔ thông tin cá nhân chỉ nằm ở `identity_db`.
- Log: middleware che email/SĐT (regex) trước khi ghi; trace không chứa nội dung tin nhắn agent theo mặc định.
- Hội thoại agent: giữ 30 ngày nếu có `agent_memory`, ngược lại 24 giờ; khách xóa được bất cứ lúc nào (`DELETE /v1/conversations/{id}`).
- Gửi dữ liệu cho LLM API bên ngoài: chỉ phần cần thiết; không gửi địa chỉ/SĐT; ghi rõ trong trang "Dữ liệu của tôi". Khi chạy LLM local thì không có rủi ro này.
- Prompt/response lưu ở LiteLLM: tắt lưu nội dung, chỉ lưu metadata chi phí.
- Thời hạn lưu: event tracking thô 13 tháng; log ứng dụng 14 ngày.

## 5. Agent và dữ liệu
- Agent chỉ đọc dữ liệu của chính user qua token ủy quyền, không truy vấn DB trực tiếp.
- Data agent (ops) chỉ thấy schema Gold đã ẩn danh hóa.
