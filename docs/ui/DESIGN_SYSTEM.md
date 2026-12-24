# Design system

> Trạng thái: Draft · Ngày: 12/12/2026 · Gói: `frontend/packages/ui` (ADR-0010)
> Đề xuất dựa trên hiểu biết chung, **chưa research**; chốt trong design doc `frontend-foundation`.

## 1. Nền tảng
- Tailwind CSS + thư viện component dạng "copy vào repo" (shadcn/ui trên Radix) → dễ chỉnh, có sẵn khả năng truy cập (a11y) cơ bản.
- Token thiết kế là biến CSS: màu, chữ, khoảng cách, bo góc, đổ bóng; hỗ trợ sáng/tối.
- 3 app dùng chung token; mỗi app có một màu nhấn riêng để phân biệt (storefront / seller / ops).

## 2. Token (khởi đầu)
| Nhóm | Token |
|---|---|
| Màu | `--bg`, `--fg`, `--muted`, `--border`, `--primary`, `--danger`, `--warning`, `--success`, `--accent-<surface>` |
| Chữ | Phông hỗ trợ dấu tiếng Việt tốt (ví dụ Inter, Be Vietnam Pro); cỡ 12/14/16/20/24/32 |
| Khoảng cách | Bội số 4 px |
| Tiền | Định dạng `$159.00` bằng `Intl.NumberFormat('en-US', {style: 'currency', currency: 'USD'})` (ADR-0013); số VND chỉ hiện ở bước chuyển sang VNPay |

## 3. Component riêng của dự án
| Component | Dùng ở | Yêu cầu |
|---|---|---|
| `ProductCard` | storefront, agent | Ảnh, tên, giá, đánh giá; có biến thể gọn cho khung agent |
| `SearchBar` | storefront | Gợi ý khi gõ; gửi `track.search.submitted.v1` |
| `AgentPanel` | storefront, seller, ops | Stream token, hiển thị tool đang chạy, lỗi thân thiện |
| `ApprovalCard` | AgentPanel | Nêu rõ hành động, đối tượng, số tiền; nút **Duyệt** / **Từ chối**; không tự duyệt khi hết giờ. Trong code là `ActionCard`, vì còn hiện kết quả và cả giỏ của chế độ 3 |
| `DelegationSettings` | storefront | Chọn chế độ 1–4, hạn mức, thời hạn; giải thích bằng lời thường. Trong code là `ModeSettings` + `LimitForm`; chọn chế độ 4 chưa đổi gì tới khi bấm "Cho phép mua trong hạn mức" |
| `MandateCard` | AgentPanel | Hạn mức đang có hiệu lực, diễn đạt thành câu, kèm nút "Dừng quyền mua". Giỏ đóng của chế độ 3 dùng `ApprovalCard` |
| `NotificationBell` | header storefront | Số chưa đọc, danh sách; thông báo "agent đã đặt đơn" có nút Hủy đơn |
| `ExperimentResult` | ops | Hiện cảnh báo SRM/guardrail **trước** con số chính |
| `RiskQueueRow` | ops | Điểm rủi ro, lý do, nút xử lý |

## 4. Khả năng truy cập
WCAG 2.2 AA làm mục tiêu: tương phản ≥ 4,5:1, điều hướng bàn phím, focus rõ, `aria-live` cho nội dung agent đang stream.
